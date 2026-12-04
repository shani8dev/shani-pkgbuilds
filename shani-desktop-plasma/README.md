# shani-desktop-plasma

The Shani OS look for KDE Plasma: three Global Themes (**Saturn Dark**, **Saturn**
and **Saturn Twilight**), the Saturn colour schemes, Kvantum themes, window
decorations, Plasma style, splash, Konsole and Yakuake skins, the Shani panel and
dock layouts, and the skel a new account starts from.

## Screenshots

Rendered in a real Plasma 6.8 session (KWin on Wayland, plasmashell, real apps),
each look on a fresh account's first login, by `tests/plasma-session.sh`.

| | Saturn Dark | Saturn | Saturn Twilight |
|---|---|---|---|
| **Desktop**: the Shani panel and dock | <img src="docs/screenshots/saturn-dark-desktop.webp" alt="Saturn Dark desktop with the panel and dock"> | <img src="docs/screenshots/saturn-desktop.webp" alt="Saturn desktop with the panel and dock"> | <img src="docs/screenshots/saturn-twilight-desktop.webp" alt="Saturn Twilight desktop with the panel and dock"> |
| **A window and its menu**: title bar, toolbar and body one frosted surface | <img src="docs/screenshots/saturn-dark-ctx-dolphin.webp" alt="Dolphin with its right-click menu in Saturn Dark"> | <img src="docs/screenshots/saturn-ctx-dolphin.webp" alt="Dolphin with its right-click menu in Saturn"> | <img src="docs/screenshots/saturn-twilight-ctx-dolphin.webp" alt="Dolphin with its right-click menu in Saturn Twilight"> |
| **GTK apps** follow the look | <img src="docs/screenshots/saturn-dark-gtk4.webp" alt="GTK 4 widget factory in Saturn Dark"> | <img src="docs/screenshots/saturn-gtk4.webp" alt="GTK 4 widget factory in Saturn"> | <img src="docs/screenshots/saturn-twilight-gtk4.webp" alt="GTK 4 widget factory in Saturn Twilight"> |
| **Konsole**: 16 legible ANSI colours | <img src="docs/screenshots/saturn-dark-konsole.webp" alt="Konsole in Saturn Dark"> | <img src="docs/screenshots/saturn-konsole.webp" alt="Konsole in Saturn"> | <img src="docs/screenshots/saturn-twilight-konsole.webp" alt="Konsole in Saturn Twilight"> |

## What makes it consistent

- **One surface per window.** The title bar (Aurorae, `build-aurorae.py`), the
  Kvantum window body and Konsole share one colour and one opacity: 80 % on dark,
  90 % on light, with KWin's blur behind. Menus and tooltips are one even surface
  too, with no rim of a different opacity. `check-package.py` keeps these in step.
- **Twilight is light apps on a dark Plasma style**, like Breeze Twilight. The
  window decorations carry their own colours, so a light window always gets a
  light title bar.
- **GTK and Flatpak apps.** `shani-theme-sync.sh` keeps GTK's settings and GSettings
  (what GTK reads on Wayland) in step with the look, and puts GTK's window buttons
  where KWin's are.
- **Readable everywhere.** `check-contrast.py` audits the colour schemes and every
  Konsole ANSI colour against its background.

## Checking a change

```sh
python3 check-package.py      # theme references, frosted-window invariants, assets
python3 check-contrast.py     # colour-scheme and Konsole contrast
```

`tests/plasma-session.sh <look> <out-dir>` renders a look in a real Plasma
session (inside an Arch container with the package at `/pkg`; see the script's
header) and checks every surface: the desktop, panel and dock menus, Dolphin,
Konsole, Yakuake, the lock screen, GTK 3 and 4 with their right-click menus, and
a Flatpak Qt app when one is installed. The generated themes come from the
`build-*.py` scripts: edit those, not their output.
