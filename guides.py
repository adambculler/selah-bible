"""Local reading preferences, comparison and flexible plans. No user profiling."""

examples = ["Psalm 23:1–3", "John 3:16–17", "Genesis 1:1–3", "Romans 8:1–4"]
profiles = {
    "Simple": ["BBE", "BSB", "WEB"],
    "Balanced": ["BSB", "WEB", "KJV"],
    "Traditional": ["KJV", "WEB", "BSB"],
}


def choices(available, mood):
    return list(
        dict.fromkeys(ed for ed in profiles[mood] + list(available) if ed in available)
    )[:3]


themes = {
    "Psalms of Ascent": [f"Psalms {c}" for c in range(120, 135)],
    "Sermon on the Mount": [
        "Matthew 5:1–16",
        "Matthew 5:17–48",
        "Matthew 6:1–18",
        "Matthew 6:19–34",
        "Matthew 7:1–14",
        "Matthew 7:15–29",
    ],
    "Parables of Jesus": [
        "Luke 10:25–37",
        "Matthew 13:1–9",
        "Matthew 13:31–33",
        "Luke 15:1–10",
        "Luke 15:11–32",
        "Luke 18:9–14",
    ],
    "Songs of Scripture": [
        "Exodus 15:1–18",
        "1 Samuel 2:1–10",
        "Psalms 96",
        "Luke 1:46–55",
        "Revelation 5:9–14",
    ],
    "7-Day Creation to New Creation": [
        "Genesis 1",
        "Genesis 3",
        "Genesis 12:1–9",
        "Isaiah 65:17–25",
        "John 1:1–18",
        "2 Corinthians 5:14–21",
        "Revelation 21:1–7",
    ],
}


def plan(bible, ed, name):
    if name in themes:
        return themes[name]
    books = bible.books(ed)
    if name == "New Testament":
        books = books[books.index("Matthew") :]
    elif name == "Psalms and Proverbs":
        books = ["Psalms", "Proverbs"]
    return [f"{b} {c}" for b in books for c in range(1, bible.chapters(ed, b) + 1)]


import re
from xml.sax.saxutils import escape as _escape


def _norm(word):
    return re.sub(r"[^\w]", "", word.lower())


def _gauge(ed):
    from ui import EDITION_META

    _year, _tag, label, filled = EDITION_META.get(ed, (0, "", "BALANCED", 5))
    return f"{label:<12} {'▓' * filled}{'░' * (10 - filled)}"


def _verse_text(bible, ed, b, c, v):
    try:
        return dict(bible.chapter(ed, b, c)).get(v)
    except Exception:
        return None


def _preview_markup(r, text, base_text):
    if not base_text or _norm(text) == _norm(base_text):
        return _escape(text)
    base_words = {_norm(w) for w in base_text.split()}
    accent = getattr(r, "surfaces", {}).get("accent") or r.palette[3]
    out = []
    for word in text.split(" "):
        out.append(
            f'<span foreground="#{accent}">{_escape(word)}</span>'
            if _norm(word) and _norm(word) not in base_words
            else _escape(word)
        )
    return " ".join(out)


def _choose(r, ed):
    b, c, v = r.place
    if v not in dict(r.bible.chapter(ed, b, c)):
        body = r.panel("Different numbering")
        body.append(label(f"{ed} has no {b} {c}:{v}. Your position is unchanged."))
        return
    if r.close_panel():
        return
    anchor = r.anchor()
    r.ed = ed
    r.save("welcomed", True)
    end = r.end if r.end in dict(r.bible.chapter(ed, b, c)) else v
    r.go(b, c, v, end=end, anchor=anchor)


def recommendations(r, blind=False, mood="Balanced", sample=0, revealed=None, tab=None):
    from ui import Gtk, Gdk, button, label, box, NAMES, MOODS, EDITION_META

    if tab is None:
        tab = "BLIND TEST" if (blind or revealed) else "EDITIONS"
    body = r.panel("Edition Deck")
    r.edition_tab = tab
    tabs = box(False, 4)
    body.append(tabs)
    for i, name in enumerate(("EDITIONS", "BLIND TEST", "PACKS")):
        btn = button(name, lambda n=name: recommendations(r, tab=n), style="compact")
        if name == tab:
            btn.add_css_class("current")
        tabs.append(btn)

    if tab == "EDITIONS":
        _editions_tab(r, body, NAMES, EDITION_META)
    elif tab == "PACKS":
        _render_packs(r, body)
    else:
        _blind_tab(r, body, blind, mood, sample, revealed)


def _toggle_parallel(r, ed):
    """Toggle parallel inline: save + reopen the deck, not r.parallel's go()."""
    if ed == r.ed or r.get("parallel", "") == ed:
        target = ""
    else:
        target = ed
    if r.side.get_visible():
        r.save("parallel", target)
        recommendations(r, tab="EDITIONS")
    else:
        r.parallel(ed)


def _editions_tab(r, body, NAMES, EDITION_META):
    from ui import Gtk, Gdk, button, label, box

    benchmarks = [
        ("Current verse", None),
        ("Psalm 23:1", "Psalm 23:1"),
        ("John 3:16", "John 3:16"),
        ("Genesis 1:1", "Genesis 1:1"),
    ]
    state = {"index": 0, "ed": r.ed}
    card = box(True, 6, "card")
    card.add_css_class("edition-preview")
    head = box(False, 6)
    ref_label = label("", "eyebrow")
    ref_label.set_wrap(False)
    head.append(ref_label)
    head.append(Gtk.Box(hexpand=True))
    cycle_btn = button("Current verse", lambda: next_benchmark(), style="compact")
    head.append(cycle_btn)
    card.append(head)
    preview = label("", "prose")
    preview.set_use_markup(True)
    preview.set_width_chars(1)
    preview.set_max_width_chars(38)
    preview_scroll = Gtk.ScrolledWindow(
        hscrollbar_policy=Gtk.PolicyType.NEVER,
        vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
        propagate_natural_height=False,
        propagate_natural_width=False,
        min_content_height=108,
        max_content_height=108,
    )
    preview_scroll.set_child(preview)
    card.append(preview_scroll)
    body.append(card)
    r.edition_preview_label = preview
    r.edition_preview_ref = ref_label
    r.edition_cycle_btn = cycle_btn
    r.edition_card = card
    r.edition_preview_scroll = preview_scroll

    def resolve(ed):
        q = benchmarks[state["index"]][1]
        if q is None:
            b, c, v = r.place
            return (b, c, v, v), f"{b} {c}:{v} · {ed}"
        dest = r.bible.passage(ed, q)
        return dest, f"{q} · {ed}"

    def update_preview(ed):
        state["ed"] = ed
        for other, other_row in rows.items():
            other_row.remove_css_class("active")
            if other == ed:
                other_row.add_css_class("active")
        preview_scroll.get_vadjustment().set_value(0)
        dest, ref = resolve(ed)
        r.edition_preview_ed = ed
        ref_label.set_text(ref)
        if not dest:
            preview.set_markup(f'<span alpha="0.6">Not numbered in {ed}</span>')
            return
        b, c, v, _end = dest
        text = _verse_text(r.bible, ed, b, c, v)
        if not text:
            preview.set_markup(f'<span alpha="0.6">Not numbered in {ed}</span>')
            return
        base = None
        if ed != r.ed:
            base_dest, _ = resolve(r.ed)
            if base_dest:
                base = _verse_text(r.bible, r.ed, *base_dest[:3])
        preview.set_markup(f'<span line_height="1.15">{_preview_markup(r, text, base)}</span>')

    def next_benchmark():
        state["index"] = (state["index"] + 1) % len(benchmarks)
        cycle_btn.get_child().set_text(benchmarks[state["index"]][0])
        update_preview(state["ed"])

    rows = {}
    pills = {}
    r.edition_rows = rows
    r.edition_pills = pills
    eds = list(r.bible.editions)
    parallel_ed = r.get("parallel", "")

    def focus_row(ed):
        row = rows.get(ed)
        if row:
            row.grab_focus()
            update_preview(ed)

    roster = box(True, 4)
    body.append(roster)

    for idx, ed in enumerate(eds):
        meta = EDITION_META.get(ed, (0, "", "BALANCED", 5))
        row_box = box(False, 6, "edition-row")
        row = button("", lambda ed=ed: _choose(r, ed), style="tile")
        row.set_hexpand(True)
        row.set_focusable(True)
        cell = box(False, 10)
        badge = label(("● " if ed == r.ed else "") + ed, "badge")
        badge.add_css_class("edition-badge")
        if ed == parallel_ed:
            badge.add_css_class("parallel")
        badge.set_size_request(56, -1)
        cell.append(badge)
        mid = box(True, 2)
        mid.set_hexpand(True)
        name_label = label(f"{NAMES.get(ed, ed)} · {meta[0]} · {meta[1]}")
        name_label.set_max_width_chars(34)
        name_label.set_wrap(True)
        mid.append(name_label)
        gauge_text = _gauge(ed)
        gaps = r.bible.gaps.get(ed, [])
        if gaps:
            gauge_text += f"  ·  {len(gaps)} gaps"
        gauge = label(gauge_text, "edition-gauge")
        gauge.set_max_width_chars(34)
        gauge.set_wrap(True)
        mid.append(gauge)
        cell.append(mid)
        row.set_child(cell)
        pill = button("∥", lambda ed=ed: _toggle_parallel(r, ed), style="compact")
        pill.add_css_class("parallel-pill")
        pill.set_tooltip_text("Read in parallel · P")
        if ed == parallel_ed:
            pill.add_css_class("current")
        row_box.append(row)
        row_box.append(pill)
        rows[ed] = row
        pills[ed] = pill
        roster.append(row_box)
        row_box_motion = Gtk.EventControllerMotion()
        row_box_motion.connect("enter", lambda _c, _x, _y, ed=ed: update_preview(ed))
        row_box.add_controller(row_box_motion)
        foc = Gtk.EventControllerFocus()
        foc.connect("enter", lambda _c, ed=ed: update_preview(ed))
        row.add_controller(foc)

        def on_key(_ctl, keyval, _code, _state, idx=idx, ed=ed):
            name = Gdk.keyval_name(keyval)
            if name in ("j", "Down"):
                focus_row(eds[min(idx + 1, len(eds) - 1)])
                return True
            if name in ("k", "Up"):
                focus_row(eds[max(idx - 1, 0)])
                return True
            if name == "Return" or name == "KP_Enter":
                _choose(r, ed)
                return True
            if name == "p":
                _toggle_parallel(r, ed)
                return True
            if name in ("1", "2", "3"):
                recommendations(
                    r,
                    tab={"1": "EDITIONS", "2": "BLIND TEST", "3": "PACKS"}[name],
                )
                return True
            return False

        key_ctl = Gtk.EventControllerKey.new()
        key_ctl.connect("key-pressed", on_key)
        row.add_controller(key_ctl)

    roster_motion = Gtk.EventControllerMotion()
    roster_motion.connect("leave", lambda _c: update_preview(r.ed))
    roster.add_controller(roster_motion)

    update_preview(r.ed)
    if r.ed in rows:
        rows[r.ed].grab_focus()


def _blind_tab(r, body, blind, mood, sample, revealed):
    from ui import button, label, box, NAMES, MOODS

    if revealed:
        body.append(label(f"You picked {NAMES.get(revealed, revealed)}. Choose a named sample to start reading.", "small"))
    elif blind:
        body.append(label("Pick a sample to reveal its name. Your translation won’t change until you choose a named edition.", "small"))
    else:
        body.append(label("Compare the same passage in different voices.", "small"))
    row = box(False, 3)
    body.append(row)
    for style in profiles:
        mood_btn = button(("✓ " if style == mood else "") + style, lambda s=style: recommendations(r, blind, s, sample, tab="BLIND TEST"), style="compact")
        if style == mood:
            mood_btn.add_css_class("current")
        row.append(mood_btn)
    q = examples[sample]
    body.append(label("SAMPLE", "eyebrow"))
    body.append(button(q + "   ·   Next passage →", lambda: recommendations(r, blind, mood, (sample + 1) % len(examples), revealed, tab="BLIND TEST"), style="compact"))
    for i, ed in enumerate(choices(r.bible.editions, mood)):
        dest = r.bible.passage(ed, q)
        if not dest:
            continue
        b, c, v, end = dest
        text = " ".join(s for n, s in r.bible.chapter(ed, b, c) if v <= n <= end)
        if blind and not revealed:
            title = chr(65 + i)
        else:
            title = NAMES.get(ed, ed) + "  ·  " + MOODS.get(ed, "")
            if revealed and ed == revealed:
                title = "✓  " + title
            if ed == r.ed and not blind:
                title += "  ·  Current"

        def select(ed=ed):
            if blind and not revealed:
                recommendations(r, False, mood, sample, ed, tab="BLIND TEST")
            else:
                _choose(r, ed)

        card = button("", select, style="tile")
        cell = box(True, 6)
        cell.append(label(title, "eyebrow"))
        cell.append(label(text, "prose"))
        if ed == r.ed and not blind:
            cell.append(label("Current translation", "small"))
        card.set_child(cell)
        body.append(card)


def _render_packs(r, body):
    from ui import Gtk, GLib, button, label, box
    import packs, sqlite3

    r.pack_body = body
    busy = getattr(r, "importing", False)
    if getattr(r, "pack_message", ""):
        body.append(label(r.pack_message, "accent"))

    def chosen(dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if not file or body.get_root() != r.window:
            return
        if file.get_path():
            import_file(r, file.get_path())
        else:
            r.pack_message = "Choose a file saved on this computer."
            manage(r)

    def choose():
        dialog = Gtk.FileDialog(title="Add a local translation", modal=True)
        dialog.open(r.window, None, chosen)

    add = button("Add local edition JSON…", choose, style="tile")
    add.set_sensitive(not busy)
    body.append(add)
    body.append(label("Accepts verified HelloAO simple JSON files for the editions below. No downloads or account required.", "small"))

    for ed, name in packs.NAMES.items():
        bundled = packs.BASE / (ed + ".db")
        local = packs.local_dir() / bundled.name
        file = bundled if bundled.is_file() else local
        state = "Not installed"
        removable = False
        if ed in r.bible.failed:
            state = "Verification failed"
        elif ed in r.bible.editions and file.is_file():
            state = ("Included" if file == bundled else "Local copy") + f" · {file.stat().st_size / 1e6:.1f} MB"
            if ed in (r.ed, r.get("parallel")):
                state += " · In use"
            elif file == local and not busy:
                removable = True
        row = box(False, 10)
        row.add_css_class("edition-row")
        badge = label(ed, "badge")
        badge.add_css_class("edition-badge")
        badge.set_size_request(56, -1)
        row.append(badge)
        mid = box(True, 2)
        mid.set_hexpand(True)
        mid.append(label(name))
        mid.append(label(state, "small"))
        row.append(mid)
        if removable:
            remove_btn = button("Remove", lambda *_: None, style="compact")
            armed = {"on": False}

            def on_remove(_btn=remove_btn, ed=ed, armed=armed):
                if not armed["on"]:
                    armed["on"] = True
                    _btn.set_child(label("Confirm?", center=True))
                    _btn.add_css_class("current")
                    return
                if ed in (r.ed, r.get("parallel")) or getattr(r, "importing", False):
                    return
                try:
                    packs.remove_local(ed)
                    refresh_editions(r)
                    r.return_search = None
                    r.pack_message = ed + " removed. Your notes are safe."
                except (ValueError, OSError, sqlite3.Error):
                    r.pack_message = "Could not verify removal. Reopen Selah to check your files."
                manage(r)

            remove_btn.connect("clicked", on_remove)
            row.append(remove_btn)
        body.append(row)


def manage(r, body=None):
    if body is None:
        recommendations(r, tab="PACKS")
        return
    _render_packs(r, body)


def plans(r):
    from ui import button, label

    body = r.panel("At your own pace")
    body.append(
        label("No deadlines or streaks. Read a chapter whenever you like.", "small")
    )

    def check(name, i, q):
        b, c, v, end = r.bible.passage(r.ed, q)
        updates = {"plan:" + name: i + 1}
        if ":" not in q:
            updates["read"] = sorted(set(r.get("read", [])) | {f"{b}|{c}"})
        r.lib.set_many(updates)
        plans(r)

    for name in (*themes, "Whole Bible", "New Testament", "Psalms and Proverbs"):
        refs = plan(r.bible, r.ed, name)
        key = "plan:" + name
        index = min(len(refs), r.get(key, 0))
        body.append(label(name, "title"))
        body.append(label(f"{index} of {len(refs)} readings", "small"))
        if index < len(refs):
            q = refs[index]
            dest = r.bible.passage(r.ed, q)
            if not dest:
                body.append(label(q + " · unavailable in " + r.ed, "small"))
            else:
                body.append(button("Read " + q, lambda q=q: r.find(q), style="tile"))
                if dest[:2] == r.place[:2] and (
                    ":" not in q or dest[2] <= r.place[2] <= dest[3]
                ):
                    body.append(
                        button("Mark read", lambda n=name, i=index, q=q: check(n, i, q))
                    )
                    body.append(
                        button("Explore links", lambda: r.studio(1), style="compact")
                    )
                    body.append(
                        button("Explore Atlas", lambda: r.studio(2), style="compact")
                    )
        if index:
            body.append(
                button(
                    "Undo last check",
                    lambda k=key, i=index: (r.save(k, i - 1), plans(r)),
                )
            )
