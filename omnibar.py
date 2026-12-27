"""Indexed local destinations and transient command surface."""

import re, sqlite3, json, unicodedata
from functools import lru_cache
from ui import Gtk, GLib, Gdk, Pango, box, label, button, scroll, describe

ACTIONS = {
    "promise": "Open Living Promise",
    "cosmos": "Open Cosmos Star Chart",
    "arcs": "Open Rainbow Harp",
    "atlas": "Open Atlas Plotter",
    "lens": "Toggle Lexicon Lens",
    "diff": "Compare Translations",
    "read": "Return to Reading",
    "focus": "Toggle Focus",
    "parallel": "Read in Parallel",
    "card": "Create a Verse Card",
    "practice": "Start Recall Practice",
    "theme": "Reading Preferences",
    "shortcuts": "Keyboard Shortcuts",
    "books": "Browse Books",
    "canon": "Browse Books",
    "study": "Toggle Study",
    "ref": "Open Reference",
    "dict": "Open Dictionary",
    "red": "Toggle Red Letters",
    "echoes": "Toggle OT Echo Peeks",
    "threads": "Open a Biblical Thread",
    "back": "Previous Passage",
    "map": "Open Atlas",
    "constellation": "Open Cosmos",
}


def normalize(s):
    return "".join(x for x in unicodedata.normalize("NFD", s.casefold()) if x.isalnum())


@lru_cache(maxsize=1)
def headwords():
    import words

    index = {}
    for code, entry in words.connection().execute("select code,entry from lex"):
        data = json.loads(entry)
        for field in ["lemma", "translit", "xlit"]:
            key = normalize(data.get(field) or "")
            if key:
                index.setdefault(key, []).append(code)
    return index


def word(r, code):
    import words

    for ref in [f"{r.place[0]} {r.place[1]}:{r.place[2]}", *words.uses(code)]:
        place = r.bible.resolve(r.ed, ref)
        if not place:
            continue
        for i, row in enumerate(words.rows(*place)):
            if row["code"] == code:
                if r.go(*place):
                    r.studio(0, lambda: words.show(r, i))
                return
    info = words.definition(code)
    r.panel(code).append(
        label(
            info.get("strongs_def")
            or info.get("kjv_def")
            or "No aligned occurrence here."
        )
    )


def threads_picker(r):
    """Quiet picker for the eight curated Biblical Threads."""
    import threads as thread_data

    thread_data.picker(r)


def commands(r):
    import delights, lens

    return dict(
        promise=r.ambient,
        lens=r.toggle_lens,
        diff=lambda: lens.prism(r),
        read=lambda: r.switch(1),
        atlas=lambda: r.switch(2),
        arcs=lambda: r.switch(3),
        cosmos=lambda: r.switch(4),
        focus=r.focus,
        parallel=r.comparison,
        card=lambda: delights.export(r),
        practice=lambda: delights.practice(r),
        theme=lambda: r.configure("Reading comfort"),
        shortcuts=r.shortcuts,
        books=r.browse,
        canon=r.browse,
        notes=lambda: r.studio(4),
        study=r.toggle_studio,
        words=lambda: r.studio(0),
        links=lambda: r.studio(1),
        ref=lambda: r.studio(3),
        dict=lambda: r.studio(3),
        library=r.library,
        translations=r.versions,
        red=r.toggle_red,
        echoes=r.toggle_echoes,
        threads=lambda: threads_picker(r),
        back=r.back,
        map=lambda: r.switch(2),
        constellation=lambda: r.switch(4),
    )


def group(kind):
    """Section header for a result kind, in display priority order."""
    return {
        "Command": "Commands",
        "Trail": "Maps",
        "Place": "Maps",
        "Word": "Reference",
        "Easton": "Reference",
        "Collection": "Saved",
        "Note": "Saved",
        "Text": "Scripture",
        "Search": "Scripture",
    }.get(kind, "Results")


def results(r, q):
    import words, atlas, reference

    q = q.strip()
    s = q.casefold()
    out = []
    if not q or s.startswith(":"):
        return [
            ("Command", ":" + name, "", fn)
            for name, fn in commands(r).items()
            if name.startswith(s[1:])
        ]
    if len(q) > 200:
        return []
    hit = r.bible.passage(r.ed, q)
    if hit:
        b, c, v, end = hit
        preview = " ".join(
            body for n, body in r.bible.chapter(r.ed, b, c) if v <= n <= end
        )
        return [
            (
                "Passage",
                f"{b} {c}:{v}" + (f"–{end}" if end > v else ""),
                preview,
                lambda: r.go(b, c, v, end=end),
            )
        ]
    if len(q) > 1 and not s.startswith(("#", '"')):
        try:
            codes = []
            if re.fullmatch("[hg]0*[1-9][0-9]{0,4}", s):
                codes = [s[0].upper() + str(int(s[1:]))]
            elif words.DB.is_file():
                codes = headwords().get(normalize(s), [])
            if s in ("agape", "chesed", "logos"):
                codes = [{"agape": "G26", "chesed": "H2617", "logos": "G3056"}[s]]
            for code in codes[:4]:
                info = words.definition(code)
                if info:
                    out.append(
                        (
                            "Word",
                            code + "  " + info.get("lemma", ""),
                            info.get("strongs_def") or info.get("kjv_def", ""),
                            lambda k=code: word(r, k),
                        )
                    )
        except (sqlite3.Error, ValueError):
            pass
        for trail in {**atlas.stories, **atlas.journeys, **atlas.voyages}:
            if s in trail.casefold():
                out.append(("Trail", trail, "", lambda t=trail: r.switch(2, route=t)))
        for p in sorted(atlas.sites(), key=lambda p: p["name"].casefold() != s):
            name = p["name"]
            if s in name.casefold():
                out.append(
                    (
                        "Place",
                        re.sub(r" \d+$", "", name),
                        p["modern"],
                        lambda n=name: r.switch(2, active=n),
                    )
                )
            if len(out) >= 8:
                break
        if r.mode == 2:
            out.sort(key=lambda item: not (item[0] == "Place" and item[1].casefold() == s))
        try:
            if reference.DB.is_file():
                for (term,) in reference.conn().execute(
                    "select term from dictionary where term>=? and term<? order by term limit 3",
                    (q.upper(), q.upper() + "\uffff"),
                ):
                    out.append(
                        (
                            "Easton",
                            term.title(),
                            "",
                            lambda t=term: r.studio(3, lambda: reference.article(r, t)),
                        )
                    )
        except sqlite3.Error:
            pass
    if len(q) > 1:
        for name, refs in r.lib.collections().items():
            if s.lstrip("#") in name.casefold():
                for ref in refs[:4]:
                    out.append(("Collection", name, ref, lambda x=ref: r.jump_ref(x)))
        for item in r.lib.entries():
            if s in item["note"].casefold():
                out.append(
                    (
                        "Note",
                        item["ref"],
                        item["note"],
                        lambda x=item["ref"]: r.jump_ref(x),
                    )
                )
    if not s.startswith("#"):
        for b, c, v, text in r.bible.search(r.ed, q, 8):
            out.append(
                ("Text", f"{b} {c}:{v}", text, lambda b=b, c=c, v=v: r.go(b, c, v))
            )
        if any(x[0] == "Text" for x in out):
            out.append(("Search", "All matches", "", lambda: r.find(q)))
    # Rare assets first (maps/places, reference), Scripture last; stable
    # within a group so exact-name matches keep their earlier position.
    priority = {"Maps": 0, "Reference": 1, "Saved": 2, "Scripture": 3, "Results": 4}
    return sorted(out, key=lambda item: priority.get(group(item[0]), 4))


def show(r):
    if r.close_panel() or getattr(r, "omni", None):
        return
    r.skip_intro()
    root = r.window.get_child()
    shade = Gtk.Box()
    shade.add_css_class("search-shade")
    root.add_overlay(shade)
    card = box(gap=9, style="floater")
    card.add_css_class("omnibar")
    card.set_halign(Gtk.Align.CENTER)
    card.set_valign(Gtk.Align.START)
    card.set_margin_top(int(0.18 * r.window.get_height()))
    card.set_size_request(min(530, r.window.get_width() - 70), -1)
    root.add_overlay(card)
    entry = r.omni = Gtk.Entry(
        placeholder_text="Passage, phrase, place, word, #tag or :command",
        max_length=200,
    )
    describe(entry, "Search Selah")
    prompt = box(False, 6, "hud")
    prompt.append(label(">", "accent"))
    entry.set_hexpand(True)
    prompt.append(entry)
    card.append(prompt)
    rows = box(gap=2)
    view = scroll(rows)
    view.set_size_request(-1, min(342, int(r.window.get_height() * 0.47)))
    card.append(view)
    buttons = []
    selected = 0
    pending = 0
    reveal_tick = 0

    def cancel_reveal():
        nonlocal reveal_tick
        if reveal_tick:
            view.remove_tick_callback(reveal_tick)
            reveal_tick = 0

    def close():
        nonlocal pending
        if not r.omni:
            return
        if pending:
            GLib.source_remove(pending)
            pending = 0
        cancel_reveal()
        entry.disconnect_by_func(changed)
        card.remove_controller(keys)
        shade.remove_controller(tap)
        buttons.clear()
        while rows.get_first_child():
            rows.remove(rows.get_first_child())
        r.omni = None
        r.close_omni = None
        root.remove_overlay(shade)
        root.remove_overlay(card)
        r.location.grab_focus()

    r.close_omni = close
    tap = Gtk.GestureClick()
    tap.connect("pressed", lambda *_: close())
    shade.add_controller(tap)

    def run(fn):
        close()
        r.switch(1)
        fn()

    def choose(i):
        nonlocal selected, reveal_tick
        cancel_reveal()
        if not buttons:
            return
        buttons[selected].remove_css_class("current")
        selected = i % len(buttons)
        target = buttons[selected]
        target.add_css_class("current")
        def reveal(*_):
            nonlocal reveal_tick
            if not buttons or buttons[selected] is not target:
                reveal_tick = 0
                return False
            if not target.get_height():
                return True  # Up/Down can arrive before the first allocation.
            reveal_tick = 0
            ok, rect = target.compute_bounds(rows)
            if ok:
                view.get_vadjustment().clamp_page(
                    rect.get_y() if selected else 0, rect.get_y() + rect.get_height()
                )
            return False

        if reveal():
            reveal_tick = view.add_tick_callback(reveal)

    def result_label(value, pattern, lines):
        value = " ".join(value.split())
        match = pattern.search(value) if pattern else None
        if lines == 2 and match and match.start() > 45:
            value = "…" + value[match.start() - 20 :]
        item = label("", "small" if lines == 2 else None)
        item.set_max_width_chars(45)
        item.set_lines(lines)
        item.set_ellipsize(Pango.EllipsizeMode.END)
        if not match:
            item.set_text(value[:360])
            return item
        accent = r.surfaces["accent"]
        parts = map(GLib.markup_escape_text, pattern.split(value[:360]))
        item.set_markup("".join(
            f'<b><span foreground="#{accent}">{part}</span></b>' if i % 2 else part
            for i, part in enumerate(parts)
        ))
        return item

    def refresh():
        nonlocal selected, pending
        pending = 0
        selected = 0
        buttons.clear()
        while rows.get_first_child():
            rows.remove(rows.get_first_child())
        q = entry.get_text()
        tokens = sorted(re.findall(r"\w+", q)[:16], key=len, reverse=True)
        pattern = re.compile("(" + "|".join(tokens) + ")", re.I) if tokens else None
        shown_group = None
        for kind, title, detail, fn in results(r, q):
            section = group(kind)
            if section != shown_group and section != "Results":
                shown_group = section
                heading = label(section.upper(), "eyebrow")
                heading.set_margin_top(6 if buttons else 0)
                rows.append(heading)
            btn = button("", lambda f=fn: run(f), style="compact")
            btn.set_focusable(False)
            bar = box(False, 8)
            btn.set_child(bar)
            desc = box(gap=2)
            desc.set_hexpand(True)
            bar.append(desc)
            desc.append(result_label(title, pattern, 1))
            if detail:
                desc.append(result_label(detail, None if kind == "Passage" else pattern, 2))
            hint = {
                ":read": "1",
                ":atlas": "2",
                ":arcs": "3",
                ":cosmos": "4",
                ":focus": "F",
                ":promise": "O",
                ":lens": "X",
                ":shortcuts": "?",
                ":study": "S",
            }.get(title, "↵")
            if kind == "Command":
                bar.append(
                    label(ACTIONS.get(title[1:], "Open " + title[1:].title()), "small")
                )
            keycap = label(f"[{hint}]", "badge")
            keycap.set_wrap(False)
            keycap.set_valign(Gtk.Align.CENTER)
            bar.append(keycap)
            rows.append(btn)
            buttons.append(btn)
        if not buttons:
            rows.append(label("NO MATCHES", "eyebrow"))
            rows.append(label("Try John 3:16, a shorter phrase or :shortcuts.", "small"))
        view.get_vadjustment().set_value(0)
        choose(0)

    def changed(*_):
        nonlocal pending
        if pending:
            GLib.source_remove(pending)
        pending = GLib.timeout_add(60, refresh)

    def navigate(_, key, code, state):
        if key == Gdk.KEY_Escape:
            close()
            return True
        if key not in (
            Gdk.KEY_Up,
            Gdk.KEY_Down,
            Gdk.KEY_Return,
            Gdk.KEY_KP_Enter,
            Gdk.KEY_Tab,
        ):
            return False
        if pending:
            GLib.source_remove(pending)
            refresh()
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if buttons:
                buttons[selected].emit("clicked")
        else:
            choose(selected + (-1 if key == Gdk.KEY_Up else 1))
        return True

    keys = Gtk.EventControllerKey()
    keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed", navigate)
    card.add_controller(keys)
    entry.connect("changed", changed)
    refresh()
    entry.grab_focus()
