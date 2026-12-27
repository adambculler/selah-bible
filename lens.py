"""Match English glosses only within one verse. Preserve original Pango text and ink."""

import re, difflib, textwrap
from functools import lru_cache
from ui import Gtk, Gdk, Pango, GLib, box, label, button
from art import rgb
import words

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
STOP = set(
    "the and who that his she you him for with this from shall not one only but are has have had their her was were into which".split()
)


@lru_cache(maxsize=32)
def match(place, text, offset):
    by_word = {}
    for i, row in enumerate(words.rows(*place)):
        if not row["code"] or row["grammar"].startswith(
            ("Article", "Conjunction", "Preposition -", "Personal /")
        ):
            continue
        for s in WORD.findall(re.sub(r"\[[^]]*\]", "", row["english"]).casefold()):
            if len(s) > 2 and s not in STOP:
                by_word.setdefault(s, []).append((i, row))
    out = []
    for word in WORD.finditer(text):
        pool = by_word.get(word.group().casefold(), [])
        if not pool or len({row["code"] for _, row in pool}) != 1:
            continue
        a = offset + len(text[: word.start()].encode())
        out.append((a, a + len(word.group().encode()), *pool.pop(0)))
    return out


def targets(r):
    v = r.place[2]
    if not r.lens or r.focused or v not in r.rows:
        return None, []
    if r.flowing:
        widget = r.rows[v]
        _, start, _, s = widget.spans[v]
    else:
        widget = r.ink[v].prose
        s = widget.get_text()
        start = 0
    return widget, match(r.place, s, start)


def toggle(r):
    if r.mode != 1:
        r.switch(1)
    if r.focused:
        r.focus()
    r.dismiss_pop()
    r.lens = not r.lens
    r.cursor.queue_draw()
    if r.lens and not targets(r)[1]:
        r.lens = False
        r.studio(0)


def rect(widget, a, b):
    layout = widget.get_layout()
    dx, dy = widget.get_layout_offsets()
    loc = layout.index_to_pos(a)
    last = layout.index_to_pos(b - 1)
    s = Pango.SCALE
    return (
        dx + loc.x / s,
        dy + loc.y / s,
        max(2, (last.x + last.width - loc.x) / s),
        loc.height / s,
    )


def paint(r, layer, ctx):
    widget, spans = targets(r)
    if not spans or not widget.get_mapped():
        return
    ok, bounds = widget.compute_bounds(layer)
    if not ok:
        return
    ctx.save()
    ctx.translate(bounds.get_x(), bounds.get_y())
    ctx.set_source_rgba(*rgb(r.surfaces["accent"]), 0.78)
    ctx.set_dash([1, 2])
    ctx.set_line_width(1)
    for a, b, _, _ in spans:
        x, y, w, h = rect(widget, a, b)
        ctx.move_to(x, y + h * 0.89)
        ctx.line_to(x + w, y + h * 0.89)
    ctx.stroke()
    ctx.restore()


def inspect(r, widget, i):
    target, spans = targets(r)
    if target is widget:
        for hit in spans:
            if hit[0] <= i < hit[1]:
                show(r, widget, hit)
                return True
    return False


def hover(r, widget, x, y):
    if not r.lens or r.focused:
        return
    dx, dy = widget.get_layout_offsets()
    ok, i, _ = widget.get_layout().xy_to_index(
        int((x - dx) * Pango.SCALE), int((y - dy) * Pango.SCALE)
    )
    if ok:
        inspect(r, widget, i)


def show(r, widget, hit):
    a, b, i, row = hit
    code = row["code"]
    if r.pop and getattr(r.pop, "hit", None) == (r.place, a):
        return
    r.dismiss_pop()
    pop = r.pop = Gtk.Popover(autohide=False, position=Gtk.PositionType.TOP)
    pop.hit = (r.place, a)
    pop.set_parent(widget)
    x, y, w, h = rect(widget, a, b)
    pos = Gdk.Rectangle()
    pos.x = int(x)
    pos.y = int(y)
    pos.width = int(w)
    pos.height = int(h)
    pop.set_pointing_to(pos)
    data = words.definition(code)
    body = box(gap=7, style="scope")
    body.set_size_request(290, -1)
    pop.set_child(body)

    def line(s, style="small"):
        body.append(words.caption(s, style))

    line("┌─ LEXEME", "eyebrow")
    body.append(words.lexeme(row))
    guide = words.pronunciation(code, data)
    if guide:
        line("Headword  ·  " + guide, "hud")
    line(words.grammar(row["grammar"]), "small")
    line(
        textwrap.shorten(
            data.get("strongs_def") or row["english"], 126, placeholder="…"
        )
    )
    if r.ed != "BSB":
        line("Berean gloss match · not a direct alignment")
    line(words.spark(code), "hud")

    def deep():
        r.dismiss_pop()
        r.studio(0, lambda: words.show(r, i))

    def project():
        import roots

        r.dismiss_pop()
        r.switch(4, projection=roots.projection(code), projection_code=code)

    pop.deep = deep
    body.append(button("[W] Open concordance", deep, style="accent"))
    body.append(button("[P] Project on Sky", project))
    body.append(button("Close", r.dismiss_pop, style="compact"))
    words.navigate(body, r.dismiss_pop, autofocus=False)
    pop.popup()


def differences(base, other):
    a = WORD.findall(base.casefold())
    matches = list(WORD.finditer(other))
    b = [m.group().casefold() for m in matches]
    return [
        matches[k].span()
        for op, _, _, i, j in difflib.SequenceMatcher(
            None, a, b, autojunk=False
        ).get_opcodes()
        if op != "equal"
        for k in range(i, j)
    ]


def comparison(r, text):
    row = label("")
    parts = []
    last = 0
    escape = GLib.markup_escape_text
    for a, b in differences(r.lines[r.place[2]], text):
        parts.extend(
            [
                escape(text[last:a]),
                f'<span weight="bold" foreground="#{r.surfaces["accent"]}">{escape(text[a:b])}</span>',
            ]
        )
        last = b
    row.set_markup("".join(parts) + escape(text[last:]))
    return row


def prism(r):
    body = r.panel("Translation Prism")
    b, c, v = r.place
    body.append(label(f"{b} {c}:{v}   ·   Changes from {r.ed}", "hud"))
    for ed in dict.fromkeys([r.ed, "BSB", "KJV", "WEB", "YLT", "ASV"]):
        if ed not in r.bible.editions:
            continue
        text = dict(r.bible.chapter(ed, b, c)).get(v)
        card = box(style="card")
        body.append(card)
        edition = Gtk.Expander(expanded=True)
        header = words.caption(ed, "eyebrow")
        header.set_wrap(False)
        header.set_hexpand(True)
        edition.set_label_widget(header)
        verse = comparison(r, text) if text else label("Not numbered here")
        verse.set_max_width_chars(32)
        verse.set_margin_top(8)
        edition.set_child(verse)
        card.append(edition)
    words.navigate(body, r.close_panel)
