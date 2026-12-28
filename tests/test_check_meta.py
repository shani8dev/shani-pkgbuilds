"""tools/check-meta.py's reading of makepkg --printsrcinfo, the part that runs
without pacman: a split package inherits the base's arrays unless it sets its
own, an architecture-specific array counts, and an optdepend's description is
not part of its name.

    python3 -m pytest tests/test_check_meta.py
"""
import importlib.util
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent / "tools" / "check-meta.py"
spec = importlib.util.spec_from_file_location("check_meta", TOOL)
check_meta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_meta)

SRCINFO = """\
pkgbase = demo
\tpkgver = 1.2
\tpkgrel = 3
\tepoch = 1
\tdepends = python
\tdepends_x86_64 = libfoo>=2
\toptdepends = sox: pitch and tempo
\tmakedepends = cmake

pkgname = demo-engine

pkgname = demo-gtk
\tdepends = gtk4
\tdepends = demo-engine=1:1.2-3
\toptdepends = gtk4-demos
"""


def test_split_packages_inherit_unless_they_set_their_own():
    pkgs = {p["name"]: p for p in check_meta.parse_srcinfo(SRCINFO)}
    assert pkgs["demo-engine"]["depends"] == ["python", "libfoo>=2"]
    assert pkgs["demo-gtk"]["depends"] == ["gtk4", "demo-engine=1:1.2-3"]
    assert pkgs["demo-gtk"]["makedepends"] == ["cmake"]      # not overridden: inherited


def test_optdepend_descriptions_are_not_names():
    pkgs = {p["name"]: p for p in check_meta.parse_srcinfo(SRCINFO)}
    assert pkgs["demo-engine"]["optdepends"] == ["sox"]
    assert pkgs["demo-gtk"]["optdepends"] == ["gtk4-demos"]


def test_version_carries_epoch_and_pkgrel():
    assert {p["version"] for p in check_meta.parse_srcinfo(SRCINFO)} == {"1:1.2-3"}


def test_bare_strips_version_constraints():
    assert check_meta.bare("libfoo>=2") == "libfoo"
    assert check_meta.bare("demo-engine=1:1.2-3") == "demo-engine"
    assert check_meta.bare("python") == "python"


def test_profile_lists_skip_comments(tmp_path):
    (tmp_path / "Packages-Base").write_text("# a note\nshani-core  # the base\n\nlinux\n")
    (tmp_path / "packages.x86_64").write_text("os-installer\n")
    assert check_meta.profile_targets(tmp_path) == ["shani-core", "linux", "os-installer"]
