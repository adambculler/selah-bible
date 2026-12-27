"""Local desktop integration: no background polling or shell evaluation."""

import os, json, re, socket, subprocess, tomllib
from pathlib import Path
from ui import Gtk, GLib, Gio, Pango, COLORS
from art import readable, palettes, spectrum, contrast, ink_on, mix, theme_path, default_theme

DEFAULT_INK = COLORS.copy()


def semantics(path=None, data=None):
    try:
        if data is None:
            data = tomllib.loads((path or theme_path()).read_text())
        out = {
            k: v.lstrip("#")
            for k, v in data.items()
            if isinstance(v, str) and re.fullmatch("#?[a-fA-F0-9]{6}", v)
        }
        if data.get("mode") in ("dark", "light"):
            out["mode"] = data["mode"]
        return out
    except (ValueError, OSError):
        return {}


def legible(color, p, ratio=4.5):
    return ink_on(color, _levels(p), ratio)


def adapt(d):
    if not {"background", "foreground"} <= d.keys():
        return palettes["Vespers"]
    bg, fg = d["background"], d["foreground"]
    accent = d.get("accent", fg)
    raised = d.get("lighter_background", d.get("selection", bg))
    p = readable(
        (
            bg,
            fg,
            d.get("light_foreground", fg),
            accent,
            raised,
            d.get("blue", raised),
            d.get("orange", accent),
            d.get("yellow", fg),
        )
    )
    return p + tuple(
        legible(d.get(k, d.get("bright_" + k, fallback)), p, 3)
        for k, fallback in zip(
            "red orange yellow green cyan blue magenta".split(), spectrum(p)
        )
    )


def _levels(palette):
    bg, fg, _, accent, raised = palette[:5]
    dark = contrast(bg, "ffffff") > contrast(bg, "000000")
    panel = mix(bg, fg, 0.045 if dark else 0.035)
    card = mix(bg, fg, 0.095 if dark else 0.07)
    active = mix(card, accent, 0.12 if dark else 0.10)
    if active in (card, panel, bg):
        active = mix(card, fg, 0.12)
    return bg, panel, card, active, raised


def surfaces(palette, washes=()):
    levels = _levels(palette)
    bg, panel, card, active, _ = levels
    fg, quiet, accent = palette[1:4]
    dark = contrast(bg, "ffffff") > contrast(bg, "000000")
    papers = levels + washes
    return dict(
        canvas=bg,
        panel=panel,
        card=card,
        active=active,
        hairline=mix(panel, fg, 0.11 if dark else 0.13),
        glow_border=ink_on(mix(card, accent, 0.55 if dark else 0.60), levels, 3),
        ink=ink_on(fg, papers),
        quiet=ink_on(quiet, levels),
        accent=ink_on(accent, papers),
    )


def omarchy():
    return adapt(semantics())


def rounding():
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        try:
            return max(
                0,
                min(
                    64,
                    int(
                        json.loads(
                            subprocess.check_output(
                                ["hyprctl", "getoption", "decoration:rounding", "-j"],
                                timeout=0.18,
                                stderr=subprocess.DEVNULL,
                            )
                        )["int"]
                    ),
                ),
            )
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            pass
    return 0 if default_theme() == "Omarchy" else 8


class Theme:
    def resolve_style(self):
        theme = self.get("theme", default_theme())
        self.native = semantics() if theme == "Omarchy" else {}
        self.palette = (
            adapt(self.native)
            if theme == "Omarchy"
            else palettes.get(theme, palettes["Vespers"])
        )
        self.colors = DEFAULT_INK.copy()
        if self.native:
            for name, first, second in [
                ("Gold", "yellow", "orange"),
                ("Rose", "red", "magenta"),
                ("Sage", "green", "bright_green"),
                ("Sky", "cyan", "blue"),
            ]:
                self.colors[name] = legible(
                    self.native.get(first, self.native.get(second, self.colors[name])),
                    self.palette,
                    3,
                )
        # Ink's strongest brush edge also bounds the lighter paragraph wash.
        bg = self.palette[0]
        # Reader spans use the default inks; cover both those and themed chips.
        tones = set(self.colors.values()) | set(DEFAULT_INK.values())
        washes = tuple(mix(bg, c, 0.33) for c in tones)
        self.surfaces = surfaces(self.palette, washes)
        selection = mix(bg, self.surfaces["accent"], 6500 / 65535)
        self.red = ink_on(self.native.get("red", "c64042"), _levels(self.palette) + washes + (selection,))
        if not hasattr(self, "radius"):
            self.radius = rounding()
        self.chrome = ""
        try:
            size = tomllib.loads(
                (Path.home() / ".config/omarchy/shell.toml").read_text()
            )["font"]["base-size"]
            if 9 <= size <= 22:
                self.chrome = f"font-size:{float(size)}px;"
        except (KeyError, ValueError, OSError, TypeError):
            pass

    def detach(self):
        if getattr(self, "listener", 0):
            GLib.source_remove(self.listener)
            self.listener = 0
        if getattr(self, "ipc", None):
            self.ipc.close()
            self.ipc = None

    def attach(self):
        sig = os.getenv("HYPRLAND_INSTANCE_SIGNATURE")
        run = os.getenv("XDG_RUNTIME_DIR")
        if not sig or not run:
            return
        self.ipc = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.ipc.setblocking(False)
        try:
            self.ipc.connect(str(Path(run) / "hypr" / sig / ".socket2.sock"))
        except OSError:
            self.detach()
            return
        self.pending = b""

        def receive(fd, condition):
            try:
                chunk = self.ipc.recv(65536)
            except BlockingIOError:
                return True
            except OSError:
                chunk = b""
            if not chunk:
                self.listener = 0
                self.detach()
                return False
            *events, self.pending = (self.pending + chunk).split(b"\n")
            if any(e.startswith(b"configreloaded>>") for e in events):
                self.radius = rounding()
                self.apply_style()
            return True

        self.listener = GLib.io_add_watch(
            self.ipc.fileno(),
            GLib.PRIORITY_DEFAULT,
            GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
            receive,
        )

    def stop_watching(self, *_):
        self.detach()
        for watch in self.theme_watches:
            watch.cancel()
        self.theme_watches.clear()
        if self.theme_timer:
            GLib.source_remove(self.theme_timer)
            self.theme_timer = 0

    def watch_theme(self):
        self.stop_watching()
        self.attach()
        current = Path.home() / ".local/state/omarchy/current"

        def dirty(watch, file, other, event):
            if not any(
                f and f.get_basename() in ("current", "theme", "colors.toml")
                for f in (file, other)
            ):
                return
            if self.theme_timer:
                GLib.source_remove(self.theme_timer)
            self.theme_timer = GLib.timeout_add(90, self.reload_theme)

        for folder in (current.parent, current, current / "theme"):
            if not folder.is_dir():
                continue
            try:
                watch = Gio.File.new_for_path(str(folder)).monitor_directory(
                    Gio.FileMonitorFlags.WATCH_MOVES, None
                )
            except GLib.Error:
                continue
            watch.connect("changed", dirty)
            self.theme_watches.append(watch)

    def reload_theme(self):
        self.theme_timer = 0
        self.watch_theme()
        self.apply_style()
        self.window.queue_draw()
        self.banner.queue_draw()
        self.progress.queue_draw()
        self.cursor.queue_draw()

        def refresh(widget):
            if isinstance(widget, Gtk.DrawingArea):
                widget.queue_draw()
            for child in widget:
                refresh(child)

        if self.side.get_visible():
            refresh(self.side)
        if self.canvas.get_visible():
            refresh(self.canvas)
        if self.flowing:
            from reading import style_flow

            for row in set(self.rows.values()):
                style_flow(self, row)
        for ink in self.ink.values():
            ink.queue_draw()
            if hasattr(ink, "speech"):
                self.red_ink(ink, ink.speech)
        return False

    def red_ink(self, ink, ranges):
        ink.speech = ranges
        text = ink.prose.get_text()
        attrs = Pango.AttrList()
        color = self.red
        for start, stop in ranges:
            attr = Pango.attr_foreground_new(
                *(int(color[i : i + 2], 16) * 257 for i in (0, 2, 4))
            )
            attr.start_index = len(text[:start].encode())
            attr.end_index = len(text[:stop].encode())
            attrs.insert(attr)
        ink.prose.set_attributes(attrs)

    def apply_style(self):
        self.resolve_style()
        bg, fg, quiet, gold, raised, card, active, line, glow = (
            "#" + self.surfaces[k]
            for k in "canvas ink quiet accent panel card active hairline glow_border".split()
        )
        self.motion = self.get(
            "motion", True
        ) and Gtk.Settings.get_default().get_property("gtk-enable-animations")
        size = self.get("size", 21)
        font = self.get("font", "")
        book = (
            f"'{font}'"
            if font
            else "'Literata','EB Garamond','Source Serif 4','Crimson Pro','Noto Serif',serif"
        )
        self.css.load_from_string(
            f"""
        .selah, .selah .drawer {{background:{bg};color:{fg};font-family:'Adwaita Sans', sans-serif;{self.chrome}}}
        .selah .bar {{background:{bg};padding:7px 10px;color:{quiet};}}
        .selah button {{background:none;box-shadow:none;border:0;color:{fg};padding:7px 10px;border-radius:{self.radius}px;min-height:22px;}}
        .selah button:hover, .selah button:focus-visible, .selah .tile, .selah entry, .selah textview, .selah text {{background:{raised};color:{fg};}}
        .selah button:focus-visible {{outline:2px solid {gold};}}
        .selah .chapter {{font-family:'Noto Serif';font-size:38px;font-weight:400;letter-spacing:-1px;}}
        .selah .source-text {{font-family:'Noto Serif', 'Noto Serif Hebrew', serif;font-size:21px;line-height:1.65;}}
        .selah .source-text:dir(rtl) {{font-family:'Noto Serif Hebrew',serif;font-size:23px;}}
        .selah .token {{font-size:18px;}}
        .selah .comment, .selah .echo {{font-family:'Noto Serif',serif;line-height:1.55;}}
        .selah .echo {{background:{active};padding:9px;}}
        .selah .title {{font-family:'Noto Serif';font-size:23px;}}
        .selah .small {{font-size:12px;color:{quiet};}}
        .selah .accent, .selah .number {{color:{gold};}}
        .selah .eyebrow {{font-size:11px;font-weight:600;letter-spacing:3px;color:{gold};}}
        .selah .settings .eyebrow, .selah .settings .settings-head {{font-family:'Noto Serif',serif;font-size:13px;font-weight:600;letter-spacing:2px;}}
        .selah .settings .tile {{padding:11px 13px;min-height:32px;border:1px solid {line};border-radius:{self.radius}px;}}
        .selah .settings flowboxchild {{background:transparent;}}
        .selah .prose {{font-family:{book};font-size:{size}px;line-height:{self.get("spacing", 1.58)};}}
        .selah .verse {{padding:4px 10px;transition:background-color {180 if self.motion else 0}ms ease-out;}}
        .selah .number {{font-size:12px;margin-top:7px;}}
        .selah .selected {{box-shadow:none;}}
        .selah stack > scrolledwindow {{background:{bg};}}
        .selah .verse {{border-radius:0;}}
        .selah .shield {{background:rgba(0,0,0,.35);}}
        .selah .drawer {{background:{raised};border:1px solid {line};padding:17px;box-shadow:0 0 26px rgba(0,0,0,.19);}}
        .selah .tile {{padding:13px;}}
        .selah selection {{background:{gold};color:{bg};}}
        .selah .paper {{padding:0 18px 50px;}}
        .selah .number, .selah .hud, .selah .eyebrow {{font-family:monospace;font-feature-settings:'tnum';}}
        .selah .hud {{font-size:12px;}}
        .selah .shortcuts {{background:alpha({raised},.96);}}
        .selah .compact {{padding:3px 5px;min-width:18px;min-height:18px;border-radius:{min(4, self.radius)}px;}}
        .selah .tile:hover,.selah .compact:hover,.selah .current {{background:{active};color:{gold};}}
        .selah .nib {{border-radius:100%;padding:0;min-width:24px;min-height:24px;}}
        .selah .quick button {{padding:3px 4px;}}
        .selah .quick .nib {{border-radius:100%;box-shadow:0 0 5px alpha({gold},.25);}}
        .selah box.card {{padding:16px;}}
        .selah .head {{margin:10px 28px 22px;}}
        .selah .folio {{font-family:monospace;font-size:52px;font-weight:200;letter-spacing:-3px;color:{gold};}}
        .selah .section-title,.selah .section {{font-family:{book};font-size:19px;color:{gold};}}
        .selah .section {{margin:14px 10px 9px;}}
        .selah .head separator {{background:{line};min-height:1px;}}
        .selah .end-bar,.selah .scope {{background:{raised};padding:5px 9px;}}
        .selah .end-bar label, .selah .scope .hud {{font-family:monospace;font-size:11px;}}
        .selah .end-bar button {{min-height:22px;min-width:0;padding:2px 4px;}}
        .selah .bar, .selah .drawer, .selah .panel {{background:{raised};border-color:{line};}}
        .selah .card, .selah .tile, .selah .badge {{background:{card};color:{fg};border:none;box-shadow:none;border-radius:{self.radius}px;}}
        .selah .compact {{background:transparent;border:none;box-shadow:none;}}
        .selah button:hover, .selah button:focus-visible, .selah button.current {{background:{active};color:{gold};box-shadow:inset 0 -2px {glow};}}
        .selah .rail,.selah .rail label,.selah .omnibar {{font-family:'JetBrains Mono','CommitMono',monospace;font-size:11px;font-feature-settings:'tnum';}}
        .selah .rail {{background:{raised};color:{quiet};padding:0 7px;box-shadow:inset 0 -1px {line};}}
        .selah .rail button {{padding:0 4px;min-height:0;min-width:0;margin:3px 0;color:{fg};}}
        .selah .rail button.current {{background:{gold};color:{bg};box-shadow:none;}}
        .selah .rail button.search-hint {{padding:0 10px;margin:4px 2px;color:{quiet};background:{card};border:1px solid {line};border-radius:{min(4, self.radius)}px;box-shadow:none;}}
        .selah .rail button.search-hint:hover,.selah .rail button.search-hint:focus-visible {{background:{active};color:{fg};border-color:{glow};}}
        .selah entry,.selah textview {{padding:10px 12px;background:{card};color:{fg};border:1px solid {line};box-shadow:none;border-radius:{self.radius}px;}}
        .selah entry text,.selah textview text {{background:transparent;}}
        .selah entry:focus-within,.selah textview:focus-within {{outline:1px solid {gold};outline-offset:-1px;}}
        .selah popover > contents {{color:{fg};background:{raised};border:1px solid {line};border-radius:{self.radius}px;box-shadow:0 8px 24px rgba(0,0,0,.20);}}
        .selah scrollbar,.selah scrollbar trough {{background:transparent;border:none;}}
        .selah scrollbar slider {{background:{glow};min-width:4px;min-height:4px;border:none;margin:2px;}}
        .selah scrollbar slider:hover {{background:{gold};}}
        .selah paned > separator {{min-width:1px;padding:0;margin:0;background:{line};border:none;}}
        .selah .comment,.selah .echo {{font-family:{book};line-height:1.58;}}
        .selah .number,.selah .hud,.selah .eyebrow,.selah .badge {{font-family:'JetBrains Mono','CommitMono','CaskaydiaMono',monospace;font-feature-settings:'tnum';}}
        .selah .edition-preview {{background:{card};color:{fg};border:1px solid {line};border-radius:{self.radius}px;padding:12px 14px;}}
        .selah .edition-row {{background:{card};color:{fg};border:1px solid {line};border-radius:{self.radius}px;padding:10px 12px;}}
        .selah .edition-row button.tile:hover,.selah .edition-row button.tile:focus-visible {{background:{active};color:{fg};box-shadow:inset 0 -1px {glow};}}
        .selah .edition-row button.tile.active {{background:{active};color:{gold};box-shadow:inset 0 -2px {glow};}}
        .selah .edition-badge {{background:{raised};color:{gold};border-radius:{min(4, self.radius)}px;padding:4px 8px;min-width:52px;}}
        .selah .edition-badge.parallel {{background:{active};}}
        .selah .edition-gauge {{font-family:'JetBrains Mono','CommitMono','CaskaydiaMono',monospace;font-feature-settings:'tnum';font-size:12px;color:{quiet};}}
        .selah .parallel-pill {{background:{raised};color:{fg};border:1px solid {line};border-radius:{min(4, self.radius)}px;padding:3px 8px;min-width:24px;min-height:24px;}}
        .selah .parallel-pill.current {{background:{active};color:{gold};border-color:{glow};}}
        .selah .floater {{background:{raised};opacity:1;border:1px solid {line};padding:14px;border-radius:{self.radius}px;box-shadow:0 8px 24px rgba(0,0,0,.20);}}
        .selah .search-shade {{background:rgba(0,0,0,.58);}}
        .selah .omnibar button {{padding:8px 10px;box-shadow:none;}}
        .selah .omnibar button:not(.current):not(:hover):not(:focus-visible) {{background:transparent;}}
        .selah .omnibar button.current {{background:{active};box-shadow:inset 2px 0 {gold};}}
        .selah .omnibar .badge {{background:transparent;color:{quiet};padding:2px;}}
        .selah .passage {{font-family:{book};font-size:16px;line-height:1.32;}}
        .selah .rack button {{padding:3px 1px;min-width:0;}}
        .selah .rack label {{font:10px monospace;}}
        .selah button.lexeme {{padding:6px;background:{card};}}
        .selah button.lexeme:hover, .selah button.lexeme.current {{background:{active};box-shadow:0 0 5px {glow};}}
        .selah .map-hud {{padding:10px;}}
        .selah .readout {{background:{raised};padding:7px 14px;}}
        .selah .map-hud button label,.selah .readout button label {{font-family:monospace;font-size:12px;}}
        """
            + "".join(
                f".selah .chip{k} {{background:#{mix(self.palette[0], v, .27)};}} .selah .nib.chip{k} {{background:#{v};}}"
                for k, v in self.colors.items()
            )
        )
