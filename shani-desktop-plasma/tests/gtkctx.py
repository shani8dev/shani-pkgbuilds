#!/usr/bin/env python3
"""A text view to right-click: GTK 3 or GTK 4, app id gtkctx3/gtkctx4.

plasma-session.sh places the window with kwin scripting and right-clicks
inside it, to capture GTK's context menu under the applied look."""
import sys
import gi

v = sys.argv[1] if len(sys.argv) > 1 else "3"
gi.require_version("Gtk", v + ".0")
from gi.repository import GLib, Gtk  # noqa: E402

GLib.set_prgname("gtkctx" + v)
text = "Right-click this text to open GTK's context menu.\n" * 20
tv = Gtk.TextView()
tv.get_buffer().set_text(text)
if v == "3":
    w = Gtk.Window(title="GTK 3 context menu")
    w.set_wmclass("gtkctx3", "gtkctx3")
    w.add(tv)
    w.set_default_size(1000, 600)
    w.connect("destroy", Gtk.main_quit)
    w.show_all()
    Gtk.main()
else:
    loop = GLib.MainLoop()
    w = Gtk.Window(title="GTK 4 context menu")
    w.set_child(tv)
    w.set_default_size(1000, 600)
    w.connect("close-request", lambda *_: loop.quit())
    w.present()
    loop.run()
