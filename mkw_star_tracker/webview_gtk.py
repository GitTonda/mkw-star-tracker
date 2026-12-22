"""A native app window for the stats page (GTK 4 + WebKitGTK 6), run as its own
process by app.py when WebKitGTK is installed: python -m mkw_star_tracker.webview_gtk URL"""
from __future__ import annotations

import sys


def available() -> bool:
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("WebKit", "6.0")
        from gi.repository import Gtk, WebKit  # noqa: F401
        return True
    except (ImportError, ValueError):
        return False


def main(url: str) -> int:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    gi.require_version("WebKit", "6.0")
    from gi.repository import Gdk, Gtk, WebKit

    app = Gtk.Application(application_id="app.startracker.Window")

    def activate(application):
        win = Gtk.ApplicationWindow(application=application, title="Star Tracker")
        win.set_default_size(1120, 900)
        win.set_icon_name("mkw-star-tracker")
        view = WebKit.WebView()
        view.get_settings().set_enable_webgl(True)   # the 3D course map
        bg = Gdk.RGBA()
        bg.parse("#11140F")
        view.set_background_color(bg)
        view.load_uri(url)
        win.set_child(view)
        win.present()

        # Close with the app: if its server stops answering for ~6 s, quit.
        import urllib.request
        from gi.repository import GLib
        misses = [0]

        def check():
            try:
                with urllib.request.urlopen(url + "api/state", timeout=1):
                    misses[0] = 0
            except OSError:
                misses[0] += 1
                if misses[0] >= 3:
                    application.quit()
                    return False
            return True
        GLib.timeout_add_seconds(2, check)

    app.connect("activate", activate)
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
