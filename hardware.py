"""Two narrow rails; no independent navigation state."""

from ui import Gtk, button, label, box
from studio import animate

MODES = ("TEXT", "PLOT", "HARP", "SKY")


def mono(text):
    w = label(text)
    w.set_wrap(False)
    return w


def key(text, fn, hint):
    b = button(text, fn)
    b.set_tooltip_text(hint)
    b.get_child().set_wrap(False)
    return b


def wire():
    l = Gtk.Separator(
        orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, valign=Gtk.Align.CENTER
    )
    l.set_opacity(0.45)
    return l


def top(r, main):
    rail = r.top = box(False, 2, "rail")
    rail.set_size_request(-1, 28)
    main.append(rail)
    r.brand = mono("┌─ SELAH ─")
    rail.append(r.brand)
    r.location = key("John 1 ▾", r.browse, "Contents — choose a book or chapter · G")
    rail.append(r.location)
    rail.append(wire())
    r.modes = []
    for n, title in enumerate(MODES, 1):
        b = key(str(n), lambda n=n: r.switch(n), f"{n} · {title}")
        rail.append(b)
        r.modes.append(b)
    r.modes[0].add_css_class("current")
    rail.append(wire())
    r.version = key(f"{r.ed} ▾", r.versions, "Translation · T")
    r.study_button = key("Study S", r.toggle_studio, "Study · S")
    r.library_button = key("Library", r.library, "Library")
    # Sunken search hint: looks like a field to type in, teaches "/" on sight.
    r.search_hint = button("Type / to search", r.palette_search)
    r.search_hint.add_css_class("search-hint")
    r.search_hint.set_tooltip_text("Search · /")
    for b in (r.version, r.study_button, r.search_hint, r.library_button):
        rail.append(b)
    from art import gear
    from ui import describe
    icon = Gtk.DrawingArea(content_width=14, content_height=14,
                           halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    icon.set_draw_func(gear)
    r.settings_button = button("Settings", r.configure)
    r.settings_button.set_child(icon)
    describe(r.settings_button, "Settings")
    r.settings_button.set_tooltip_text("Settings")
    rail.append(r.settings_button)


def bottom(r, main):
    rail = r.footer = box(False, 3, "rail")
    rail.set_size_request(-1, 24)
    main.append(rail)
    r.hints = key("? KEYS", r.shortcuts, "Keyboard shortcuts")
    rail.append(r.hints)
    rail.append(wire())
    r.progress = mono("░" * 10)
    r.progress.add_css_class("accent")
    rail.append(r.progress)
    r.status = mono("")
    rail.append(r.status)
    rail.append(mono("─┘"))
    r.level = 0
    r.gauge_target = None


def adapt(r, w):
    r.brand.set_visible(w >= 550)
    r.library_button.set_visible(w >= 770)
    r.search_hint.set_visible(w >= 700)
    r.version.set_visible(w >= 420)
    for i, b in enumerate(r.modes, 1):
        b.get_child().set_text(f"{i}:{MODES[i - 1]}" if w >= 580 else str(i))
    hints = (
        "H/L CH · J/K VERSE · X LENS · ? KEYS",
        "± ZOOM · DRAG PAN · / SITE",
        "MOVE PREVIEW · ↵ JUMP",
        "HOVER PREVIEW · CLICK OPEN",
    )
    r.hints.get_child().set_text("└─ " + (hints[r.mode - 1] if w >= 570 else "? KEYS"))


def gauge(r):
    target = round(10 * r.progress_fraction)
    if target == r.gauge_target:
        return
    r.gauge_target = target
    start = r.level

    def draw(t):
        if target != r.gauge_target:
            return
        n = r.level = round(start + (target - start) * t)
        r.progress.set_text("▓" * n + "░" * (10 - n))

    if r.progress.get_mapped():
        animate(r, r.progress, 145, draw)
    else:
        draw(1)


def dissolve(r):
    hide = r.focused
    for bar in (r.top, r.footer):
        if not hide:
            bar.set_visible(True)

    def frame(t):
        if r.focused != hide:
            return
        for bar in (r.top, r.footer):
            bar.set_opacity(1 - t if hide else t)
            if hide and t == 1:
                bar.hide()

    animate(r, r.window, 185, frame)
