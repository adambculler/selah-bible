import time
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Pango, Gdk as Gdk, GLib as GLib, Gio as Gio
from packs import NAMES as PACK_NAMES

NAMES = {
    "BSB": "Berean Standard Bible",
    "KJV": "King James Version",
    "WEB": "World English Bible",
    "BBE": "Bible in Basic English",
}
MOODS = {
    "BSB": "Balanced, modern English",
    "KJV": "Traditional, rhythmic English",
    "WEB": "Contemporary, close reading",
    "BBE": "A smaller, simpler vocabulary",
}
COLORS = {"Gold": "f5bf49", "Rose": "fa8493", "Sage": "78c792", "Sky": "65b9f9"}
# code -> (year, style tag, spectrum label, filled blocks of 10)
EDITION_META = {
    "BSB": (2023, "Balanced", "BALANCED", 5),
    "BBE": (1949, "Simple", "SIMPLE", 3),
    "WEB": (2020, "Contemporary", "CONTEMPORARY", 4),
    "KJV": (1611, "Classic", "CLASSIC", 6),
    "DBY": (1833, "Classic", "LITERAL", 8),
    "GNV": (1599, "Reformation", "REFORMATION", 7),
    "WBS": (1890, "Literal", "LITERAL", 9),
    "YLT": (1898, "Literal", "LITERAL", 9),
    "ASV": (1901, "Literal", "LITERAL", 9),
    "MSB": (2023, "Majority", "MAJORITY", 5),
}
NAMES.update(PACK_NAMES)
V = Gtk.Orientation.VERTICAL


def box(vertical=True, gap=6, style=None):
    b = Gtk.Box(orientation=V if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap)
    if style:
        b.add_css_class(style)
    return b


def label(text, style=None, center=False):
    l = Gtk.Label(label=text, xalign=0.5 if center else 0, wrap=True)
    l.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    l.set_justify(Gtk.Justification.CENTER if center else Gtk.Justification.LEFT)
    if style:
        l.add_css_class(style)
    return l


class Ink(Gtk.Box):
    """Draw on the primary text's actual line extents, never its neighbour."""

    def __init__(self, text):
        super().__init__(orientation=V, hexpand=True, valign=Gtk.Align.START)
        self.prose = label(text, "prose")
        self.append(self.prose)
        self.tone = ""
        self.amount = 0
        self.timer = 0

    def bands(self):
        x, y = self.prose.get_layout_offsets()
        it = self.prose.get_layout().get_iter()
        while True:
            ink, logical = it.get_line_extents()
            a = ink.x / Pango.SCALE + x
            top = ink.y / Pango.SCALE + y
            h = ink.height / Pango.SCALE
            if ink.width and h:
                left = max(0, a - 2)
                right = min(self.get_width(), a + ink.width / Pango.SCALE + 2)
                if right > left:
                    yield left, top + h * 0.27, right - left, h * 0.8
            if not it.next_line():
                break

    def paint(self, tone, motion):
        if tone not in COLORS:
            tone = ""
        if tone == self.tone and not self.timer:
            return
        if self.timer:
            self.remove_tick_callback(self.timer)
            self.timer = 0
        if not motion or not self.get_mapped():
            self.tone = tone
            self.amount = int(bool(tone))
            self.queue_draw()
            return
        if tone:
            self.tone = tone
        start = time.monotonic()
        origin = self.amount if not tone else 0
        goal = int(bool(tone))
        duration = min(0.32, 0.205 + 0.035 * len(list(self.bands()))) if tone else 0.145

        def step(widget, clock):
            t = min(1, (time.monotonic() - start) / duration)
            self.amount = origin + (goal - origin) * t * (0.55 + 1.35 * t - 0.9 * t * t)
            self.queue_draw()
            if t < 1:
                return True
            self.tone = tone
            self.timer = 0
            return False

        self.timer = self.add_tick_callback(step)

    def stroke(self):
        bands = list(self.bands())
        remaining = self.amount * sum(line[2] for line in bands)
        for x, y, w, h in bands:
            if remaining <= 0:
                break
            yield x, y, min(w, remaining), h
            remaining -= w

    def do_snapshot(self, snapshot):
        if self.amount and self.tone:
            import cairo
            from gi.repository import Graphene
            from art import rgb

            bounds = Graphene.Rect()
            bounds.init(0, 0, self.get_width(), self.get_height())
            ctx = snapshot.append_cairo(bounds)
            color = rgb(COLORS[self.tone])
            for x, y, w, h in self.stroke():
                nib = min(h * 0.19, w * 0.33)
                wash = cairo.LinearGradient(0, y, 0, y + h)
                for t, a in (
                    (0, 0.32),
                    (0.1, 0.27),
                    (0.61, 0.24),
                    (0.92, 0.29),
                    (1, 0.33),
                ):
                    wash.add_color_stop_rgba(t, *color, a)
                ctx.set_source(wash)
                ctx.move_to(x + nib, y)
                ctx.line_to(x + w, y + 0.35)
                ctx.line_to(x + w - nib, y + h)
                ctx.line_to(x, y + h - 0.35)
                ctx.close_path()
                ctx.fill()
        Gtk.Box.do_snapshot(self, snapshot)


def describe(widget, text):
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def button(text, callback, icon=None, style=None):
    b = Gtk.Button()
    if icon:
        describe(b, text)
    if icon:
        b.set_icon_name(icon)
        b.set_tooltip_text(text)
    else:
        b.set_child(label(text, center=True))
    b.connect("clicked", lambda *_: callback())
    if style:
        b.add_css_class(style)
        if style in ("tile", "compact"):
            b.add_css_class("card")
    return b


def disclosure(text):
    expander = Gtk.Expander(label=text)
    caption = expander.get_label_widget()
    caption.set_wrap(True)
    caption.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    caption.set_xalign(0)
    return expander


def scroll(child):
    s = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
    s.set_child(child)
    return s


def gap():
    return Gtk.Box(hexpand=True)


def tile(body, title, detail, action):
    b = button("", action, style="tile")
    cell = box()
    cell.append(label(title, "accent"))
    if detail:
        cell.append(label(detail))
    b.set_child(cell)
    body.append(b)
