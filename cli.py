"""Terminal lookup uses only the selected installed translation. No library or display."""

import sys


def arguments(argv):
    import argparse

    parser = argparse.ArgumentParser(
        prog="selah", description="Open Scripture, or print an offline passage."
    )
    parser.add_argument(
        "--edition",
        "-e",
        type=str.upper,
        help="Installed edition (lookup default: BSB)",
    )
    parser.add_argument("--lookup", action="store_true", help="Print text and exit")
    parser.add_argument(
        "--json", action="store_true", help="Print structured verses and exit"
    )
    parser.add_argument("reference", nargs="*")
    args = parser.parse_args(argv)
    args.reference = " ".join(args.reference)
    if (args.lookup or args.json or args.edition) and not args.reference:
        parser.error("Specify a reference, e.g. Romans 8:28")
    return args


def lookup(args):
    import json
    from engine import Bible

    bible = Bible()
    ed = args.edition or "BSB"
    try:
        if ed not in bible.editions:
            raise ValueError("Edition not installed")
        dest = bible.passage(ed, args.reference)
        if not dest:
            raise ValueError("Passage not available in " + ed)
        book, ch, lo, hi = dest
        rows = bible.chapter(ed, book, ch)
        if ":" not in args.reference and "." not in args.reference:
            hi = rows[-1][0]
        verses = [dict(verse=v, text=text) for v, text in rows if lo <= v <= hi]
        if len(verses) != hi - lo + 1:
            raise ValueError("Range has missing verse numbers in " + ed)
        if args.json:
            print(
                json.dumps(
                    dict(edition=ed, book=book, chapter=ch, verses=verses),
                    ensure_ascii=False,
                )
            )
        else:
            for rec in verses:
                print(f"{book} {ch}:{rec['verse']} ({ed})  {rec['text']}")
        return 0
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        bible.db.close()


def present(app, Gtk, path=None):
    """Paint the first plate in the actual window before typesetting Scripture."""
    from gi.repository import GLib

    # Keep the initial frame free of font and typesetting work.
    from library import Library
    from art import opening, palettes, default_theme

    from pathlib import Path

    # A new library requires durable SQLite writes. No settings exist yet,
    # so defer that work until the window has shown its first frame.
    location = Path(path).expanduser() if path is not None else Library.default_path()
    lib = Library(path) if location.exists() else None
    kind = lib.get("scene", "Promise") if lib else "Promise"
    theme = lib.get("theme", default_theme()) if lib else default_theme()
    if theme == "Omarchy":
        from theme import adapt, semantics

        palette = adapt(semantics())
    else:
        palette = palettes.get(theme, palettes["Vespers"])
    window = Gtk.ApplicationWindow(
        application=app, title="SELAH", default_width=930, default_height=830
    )

    def finish():
        if not hasattr(app, "reader"):
            if not window.get_application():
                if lib:
                    lib.close()
                return False
            from selah import Reader

            app.reader = Reader(app, path, window=window, library=lib)
            if hasattr(app, "finish_opening"):
                del app.finish_opening
        return False

    if (
        kind == "Off"
        or (lib and not lib.get("motion", True))
        or not Gtk.Settings.get_default().get_property("gtk-enable-animations")
    ):
        finish()
        window.present()
        return window
    plate = Gtk.DrawingArea()
    plate.set_draw_func(lambda _, c, w, h: opening(c, w, h, palette, 0, kind))
    window.set_child(plate)
    window.present()
    app.finish_opening = finish

    def painted(clock):
        clock.disconnect(handle)
        GLib.idle_add(finish)

    handle = window.get_frame_clock().connect("after-paint", painted)
    return window


def launch(Gtk, Gio):
    app = Gtk.Application(
        application_id="org.selah.Reader",
        flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
    )

    def command(app, cmd):
        if not hasattr(app, "reader") and hasattr(app, "finish_opening"):
            app.finish_opening()
        if not hasattr(app, "reader") and len(cmd.get_arguments()) == 1:
            present(app, Gtk)
            return 0
        args = arguments(cmd.get_arguments()[1:])
        first = not hasattr(app, "reader")
        if first:
            from selah import Reader as ReaderClass

            app.reader = ReaderClass(app)
        r = app.reader
        rc = 0
        if args.reference:
            ed = args.edition or r.ed
            dest = (
                r.bible.passage(ed, args.reference) if ed in r.bible.editions else None
            )
            if dest and r.flush_note():
                r.ed = ed
                r.go(*dest[:3], end=dest[3], opening=first)
            else:
                from ui import label

                r.panel("Unavailable").append(
                    label(
                        "Check the reference and translation. No passage was substituted."
                    )
                )
                rc = 2
        r.window.present()
        return rc

    app.connect("command-line", command)
    return app.run(sys.argv)


if __name__ == "__main__":
    if sys.argv[1:]:
        args = arguments(sys.argv[1:])
        if args.lookup or args.json:
            sys.exit(lookup(args))
    import os

    # This reader is rendered in Cairo. Avoid loading a GPU pipeline for its
    # first frame; retain explicit renderer choices from the desktop.
    os.environ.setdefault("GSK_RENDERER", "cairo")
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk, Gio, GLib

    GLib.set_prgname("org.selah.Reader")
    GLib.set_application_name("SELAH")
    sys.exit(launch(Gtk, Gio))
