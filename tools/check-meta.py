#!/usr/bin/env python3
"""check-meta - every package here, and every image's package list, against the real repositories.

    ./run_in_container.sh python3 tools/check-meta.py [--profiles DIR] [--only NAME...]

Runs inside the builder container (it needs pacman, makepkg and vercmp). It
syncs core, extra, multilib and the published [shani] repository into a
throwaway database (the host's pacman is never touched), then checks:

  missing    a depends or optdepends name that no repository package and no
             package in this repo provides (an optdepend is a warning; a
             depends is a failure)
  profile    each image profile's Packages-Base + Packages-Desktop +
             Packages-Extras, and each live ISO's packages.x86_64, resolved
             together with pacman as the build resolves them: a missing
             package, an unresolvable dependency or a conflict fails it
  drift      a package whose PKGBUILD version differs from the published one
             (ahead = built here but not published yet; behind = published
             from somewhere else) - reported, not a failure
  orphan     a package in this repo that no image list and no other package
             here pulls in - reported, not a failure

Names come from `makepkg --printsrcinfo`, so split packages and their own
depends are read as pacman reads them. Exit 1 on any failure.

--profiles defaults to ../shani-install-media/image_profiles and iso_profiles
beside this repo.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKGBUILDS = HERE.parent
MIRROR = os.environ.get("CHECK_META_MIRROR", "https://geo.mirror.pkgbuild.com/$repo/os/$arch")
SHANI = os.environ.get("CHECK_META_SHANI", "https://repo.shani.dev/$arch")
LISTS = ("Packages-Base", "Packages-Desktop", "Packages-Extras", "packages.x86_64")


def srcinfo(directory: Path) -> str:
    """makepkg --printsrcinfo, as an unprivileged user (makepkg refuses root)."""
    cmd = ["makepkg", "--printsrcinfo"]
    if os.geteuid() == 0:
        cmd = ["setpriv", "--reuid=nobody", "--regid=nobody", "--clear-groups", "--"] + cmd
    r = subprocess.run(cmd, cwd=directory, capture_output=True, text=True,
                       env={**os.environ, "HOME": "/tmp", "BUILDDIR": "/tmp/check-meta-build",
                            # nothing is built, but makepkg checks these are writable
                            "PKGDEST": "/tmp", "SRCDEST": "/tmp", "SRCPKGDEST": "/tmp", "LOGDEST": "/tmp"})
    if r.returncode != 0:
        raise RuntimeError(f"{directory.name}: makepkg --printsrcinfo failed: {r.stderr.strip()[-300:]}")
    return r.stdout


def parse_srcinfo(text: str) -> list[dict]:
    """[{name, version, depends, optdepends, provides}] - one per pkgname, base fields inherited."""
    base: dict = {"depends": [], "optdepends": [], "provides": [], "conflicts": [],
                  "makedepends": [], "checkdepends": []}
    pkgs: list[dict] = []
    cur = base
    for line in text.splitlines():
        line = line.strip()
        if not line or " = " not in line:
            continue
        key, value = line.split(" = ", 1)
        key = re.sub(r"_(x86_64|aarch64|any)$", "", key)
        if key == "pkgbase":
            cur = base
        elif key == "pkgname":
            cur = {"name": value, "own": set()}
            pkgs.append(cur)
        elif key in ("pkgver", "pkgrel", "epoch"):
            base[key] = value
        elif key in ("depends", "optdepends", "provides", "conflicts", "makedepends", "checkdepends"):
            if cur is not base and key not in cur["own"]:
                cur["own"].add(key)
                cur[key] = []
            cur.setdefault(key, []).append(value)
    version = base.get("pkgver", "0") + "-" + base.get("pkgrel", "0")
    if base.get("epoch"):
        version = base["epoch"] + ":" + version
    for p in pkgs:
        for key in ("depends", "optdepends", "provides", "conflicts", "makedepends", "checkdepends"):
            if key not in p["own"]:
                p[key] = list(base[key])
        p["version"] = version
        p["optdepends"] = [o.split(":", 1)[0].strip() for o in p["optdepends"]]
        del p["own"]
    return pkgs


def bare(dep: str) -> str:
    return re.split(r"[<>=]", dep, maxsplit=1)[0].strip()


class Repos:
    """A throwaway pacman database synced from the real repositories."""

    def __init__(self, tmp: Path):
        self.db = tmp / "db"
        self.db.mkdir()
        self.conf = tmp / "pacman.conf"
        self.conf.write_text(
            "[options]\nArchitecture = x86_64\nSigLevel = Never\n"
            f"[shani]\nServer = {SHANI}\n"
            + "".join(f"[{r}]\nServer = {MIRROR}\n" for r in ("core", "extra", "multilib"))
        )
        r = self.pacman("-Sy")
        if r.returncode != 0:
            raise RuntimeError("could not sync the repositories: " + r.stderr.strip()[-300:])
        self.published = {}
        for line in self.pacman("-Sl", "shani").stdout.splitlines():
            parts = line.split()
            if len(parts) >= 3:
                self.published[parts[1]] = parts[2]

    def pacman(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["pacman", "--config", str(self.conf), "--dbpath", str(self.db),
                               "--noconfirm", *args], capture_output=True, text=True)

    def not_found(self, targets: list[str]) -> set[str]:
        """The targets no repository package or provider satisfies (versions honoured)."""
        if not targets:
            return set()
        # -dd: the targets alone, not their dependencies; pacman names every missing one
        r = self.pacman("-Sddp", "--print-format", "%n", *sorted(set(targets)))
        return {m.group(1) for m in re.finditer(r"target not found: (\S+)", r.stderr)}

    def resolve(self, targets: list[str]) -> tuple[bool, str]:
        r = self.pacman("-Sp", "--print-format", "%n", *targets)
        if r.returncode == 0:
            return True, f"{len(r.stdout.split())} packages"
        errors = [l for l in r.stderr.splitlines() if l.startswith(("error", ":: "))]
        return False, "; ".join(errors[:8])


def profile_targets(directory: Path) -> list[str]:
    names = []
    for name in LISTS:
        f = directory / name
        if f.is_file():
            for line in f.read_text().splitlines():
                line = line.split("#", 1)[0].strip()
                names.extend(line.split())
    return names


def vercmp(a: str, b: str) -> int:
    return int(subprocess.run(["vercmp", a, b], capture_output=True, text=True).stdout.strip() or 0)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    media = PKGBUILDS.parent / "shani-install-media"
    ap.add_argument("--profiles", type=Path, nargs="*",
                    default=[media / "image_profiles", media / "iso_profiles"])
    ap.add_argument("--only", nargs="*", help="only these package directories")
    args = ap.parse_args(argv)
    if not shutil.which("pacman") or not shutil.which("makepkg"):
        print("check-meta needs pacman and makepkg: ./run_in_container.sh python3 tools/check-meta.py", file=sys.stderr)
        return 2

    failures = 0
    local: dict[str, dict] = {}          # pkgname -> its srcinfo, for every package here
    for d in sorted(p.parent for p in PKGBUILDS.glob("*/PKGBUILD")):
        if args.only and d.name not in args.only:
            continue
        try:
            for pkg in parse_srcinfo(srcinfo(d)):
                pkg["dir"] = d.name
                local[pkg["name"]] = pkg
        except RuntimeError as e:
            print(f"RESULT srcinfo-{d.name} FAIL {e}")
            failures += 1
    provided_here = set(local)
    for pkg in local.values():
        provided_here.update(bare(p) for p in pkg["provides"])

    with tempfile.TemporaryDirectory(prefix="check-meta-") as t:
        repos = Repos(Path(t))

        # missing: depends/optdepends no repository and no package here provides
        for name, pkg in sorted(local.items()):
            for kind in ("depends", "optdepends"):
                wanted = [d for d in pkg[kind] if bare(d) not in provided_here]
                gone = repos.not_found(wanted)
                if gone:
                    level = "FAIL" if kind == "depends" else "WARN"
                    print(f"RESULT missing-{name} {level} {kind}: {' '.join(sorted(gone))}")
                    failures += level == "FAIL"

        # profile: each image's lists resolved together, as the build does
        pulled: set[str] = set()
        for root in args.profiles:
            if not root.is_dir():
                print(f"(no profiles at {root}: skipped)")
                continue
            kind = "iso" if root.name.startswith("iso") else "profile"
            for prof in sorted(p for p in root.iterdir() if p.is_dir()):
                targets = profile_targets(prof)
                if not targets:
                    continue
                pulled.update(targets)
                ok, detail = repos.resolve(targets)
                print(f"RESULT {kind}-{prof.name} {'PASS' if ok else 'FAIL'} {detail}")
                failures += not ok

        # drift: the PKGBUILD's version against the published one
        for name, pkg in sorted(local.items()):
            pub = repos.published.get(name)
            if pub is None:
                if name.startswith("shani-"):
                    print(f"INFO drift-{name} not published (PKGBUILD {pkg['version']})")
                continue
            c = vercmp(pkg["version"], pub)
            if c:
                print(f"INFO drift-{name} {'ahead' if c > 0 else 'behind'}: PKGBUILD {pkg['version']}, published {pub}")

        # orphan: nothing here or in an image pulls it in
        for pkg in local.values():
            # a build dependency of another package here counts as a use
            pulled.update(bare(d) for d in pkg["depends"] + pkg["optdepends"] + pkg["makedepends"] + pkg["checkdepends"])
        for name, pkg in sorted(local.items()):
            if name not in pulled and not (set(bare(p) for p in pkg["provides"]) & pulled):
                print(f"INFO orphan-{name} nothing pulls it in")

    print(f"check-meta: {len(local)} packages, {failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
