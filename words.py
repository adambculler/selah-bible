"""Private optional interlinear. Data: Berean translation tables and Open Scriptures Strong's."""

from pathlib import Path
import re, json, sqlite3, sys, html, functools

DB = Path(__file__).resolve().parent / "studies" / "words.db"


def build(folder):
    tmp = DB.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("create table lex(code text primary key, entry text) without rowid")
    for file in folder.glob("strongs-*-dictionary.js"):
        text = file.read_text()
        start = re.search(r"var strongs\w+\s*=\s*", text).end()
        dictionary, _ = json.JSONDecoder().raw_decode(text[start:])
        print(file.name, len(dictionary))
        db.executemany(
            "insert into lex values(?,?)",
            ((k, json.dumps(v, ensure_ascii=False)) for k, v in dictionary.items()),
        )
    db.execute("create table tokens(ref,lang,form,translit,grammar,code,english)")

    def tokens():
        with (folder / "bsb_tables.tsv").open(encoding="utf-8-sig") as f:
            next(f)
            ref = None
            for line in f:
                a = line.rstrip("\r\n").split("\t")
                if a[12]:
                    ref = re.sub("^Psalm ", "Psalms ", a[12].strip())
                if (
                    not ref
                    or a[4] not in ("Greek", "Hebrew", "Aramaic")
                    or not a[5].strip()
                ):
                    continue
                num = a[11] if a[4] == "Greek" else a[10]
                key = ("G" if a[4] == "Greek" else "H") + num if num.isdigit() else ""
                yield (
                    ref,
                    a[4],
                    a[5],
                    a[7],
                    a[9],
                    key,
                    html.unescape(re.sub("<[^>]+>", "", a[18])).strip(),
                )

    db.executemany("insert into tokens values(?,?,?,?,?,?,?)", tokens())
    db.execute("create index passage on tokens(ref)")
    db.execute("create index lexeme on tokens(code)")
    db.commit()
    print(
        db.execute("select lang,count(*) from tokens group by lang").fetchall(),
        db.execute("pragma integrity_check").fetchone(),
    )
    db.close()
    tmp.replace(DB)


@functools.cache
def connection():
    db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def rows(book, c, v):
    try:
        return (
            connection()
            .execute(
                "select * from tokens where ref=? order by rowid", (f"{book} {c}:{v}",)
            )
            .fetchall()
        )
    except sqlite3.Error:
        return []


def definition(code):
    row = connection().execute("select entry from lex where code=?", (code,)).fetchone()
    return json.loads(row[0]) if row else {}


def uses(code):
    return (
        [
            r[0]
            for r in connection().execute(
                "select distinct ref from tokens where code=?", (code,)
            )
        ]
        if code
        else []
    )


def build_guides(archive):
    import hashlib, struct, zipfile, zlib

    inputs = json.loads(DB.parents[1].joinpath("sources.json").read_text())
    expected = next(
        r["sha256"] for r in inputs if r["file"] == "inputs/StrongsGreek.zip"
    )
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("Unexpected Greek dictionary snapshot")
    records = {}
    with zipfile.ZipFile(archive) as z:

        def data(ext):
            return z.read("modules/lexdict/zld/strongsgreek/dict." + ext)

        blob = data("zdt")
        index = data("dat")
        chunks = [
            zlib.decompress(blob[i : i + n])
            for i, n in struct.iter_unpack("<II", data("zdx"))
        ]
        for offset, length in struct.iter_unpack("<II", data("idx")):
            term, locator = index[offset : offset + length].split(b"\r\n", 1)
            if not term.isdigit() or len(locator) != 8:
                continue
            block, pos = struct.unpack("<II", locator)
            chunk = chunks[block]
            i, n = struct.unpack_from("<II", chunk, 4 + 8 * pos)
            raw = chunk[i : i + n].rstrip(b"\0").decode()
            if not raw.startswith(f'<entryFree n="{int(term)}">'):
                continue
            form = re.findall(r"<orth>([^<]+)</orth>", raw)
            pron = re.findall(r"<pron[^>]*>\{([^{}<>]+)\}</pron>", raw)
            if len(form) != 1 or len(pron) != 1:
                continue
            key = "G" + str(int(term))
            lemma = definition(key).get("lemma")
            if not lemma or normalize(lemma) != normalize(form[0]):
                continue
            if key in records:
                raise ValueError("Duplicate Greek entry " + key)
            records[key] = [form[0], pron[0].strip()]
    if len(records) < 4500 or records["G25"][1] != "ag-ap-ah'-o":
        raise ValueError("Greek guide validation failed")
    dest = DB.with_name("greek-pron.json")
    tmp = dest.with_suffix(".building")
    with tmp.open("x") as out:
        json.dump(records, out, ensure_ascii=False, sort_keys=True)
    tmp.replace(dest)
    print("Matched Greek headwords", len(records))


def normalize(text):
    import unicodedata

    return unicodedata.normalize("NFC", text.strip())


@functools.cache
def guides():
    try:
        data = json.loads(DB.with_name("greek-pron.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def pronunciation(code, info):
    if code.startswith("H"):
        return info.get("pron", "")
    entry = guides().get(code)
    if (
        not isinstance(entry, list)
        or len(entry) != 2
        or not all(isinstance(s, str) for s in entry)
    ):
        return ""
    return entry[1] if normalize(entry[0]) == normalize(info.get("lemma", "")) else ""


@functools.lru_cache(maxsize=256)
def frequencies(code):
    from engine import BOOKS
    from collections import Counter

    data = (
        Counter(
            q.rsplit(" ", 1)[0]
            for (q,) in connection().execute(
                "select ref from tokens where code=?", (code,)
            )
        )
        if code
        else {}
    )
    return tuple(data.get(b, 0) for b in BOOKS)


@functools.lru_cache(maxsize=1024)
def occurrences(code):
    return (
        connection()
        .execute("select count(*) from tokens where code=?", (code,))
        .fetchone()[0]
    )


def spark(code, limit=5):
    from engine import BOOKS
    from studio import short

    counts = frequencies(code)
    peak = max(counts, default=0)
    if not peak:
        return "No indexed occurrences"
    top = sorted((i for i, n in enumerate(counts) if n), key=lambda i: -counts[i])[
        :limit
    ]
    bars = "▁▂▃▄▅▆▇█"
    return "  ".join(
        f"{short(BOOKS[i])} {bars[round(7 * counts[i] / peak)]}" for i in sorted(top)
    )


def grammar(s):
    # Berean tables store expanded grammatical names; translate affix notation too.
    s = re.sub(r"(Preposition|Conjunction|Article)-([a-z]+)\b", r"\1 (prefix \2)", s)
    return (
        s.replace(" - ", " · ").replace(" | ", " + ").replace(" Person ", " person ")
        or "Grammar unavailable"
    )


def caption(text, style=None, width=32):
    from ui import label

    item = label(text, style)
    item.set_max_width_chars(width)
    return item


def card(heading):
    from ui import box

    panel = box(gap=8, style="card")
    panel.append(caption(heading, "eyebrow"))
    return panel


def navigate(body, dismiss, autofocus=True):
    """Route plain keys before the reader's verse arrows, only inside this view."""
    from ui import Gtk, Gdk

    def actions(widget):
        if not widget.get_visible() or not widget.get_sensitive():
            return
        if isinstance(widget, Gtk.Button):
            yield widget
        elif isinstance(widget, Gtk.Expander):
            yield widget
            if widget.get_expanded():
                yield from actions(widget.get_child())
        else:
            for child in widget:
                yield from actions(child)

    def pressed(controller, key, code, state):
        if state & Gtk.accelerator_get_default_mod_mask():
            return False
        focus = controller.get_widget().get_focus()
        if not focus or not focus.is_ancestor(body):
            return False
        if key == Gdk.KEY_Escape:
            dismiss()
            return True
        if key in (Gdk.KEY_Up, Gdk.KEY_Down):
            items = list(actions(body))
            if items:
                step = 1 if key == Gdk.KEY_Down else -1
                index = items.index(focus) if focus in items else (-1 if step > 0 else 0)
                items[(index + step) % len(items)].grab_focus()
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if isinstance(focus, Gtk.Expander):
                focus.set_expanded(not focus.get_expanded())
                return True
            if isinstance(focus, Gtk.Button):
                focus.emit("clicked")
                return True
        return False

    keys = Gtk.EventControllerKey()
    keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed", pressed)

    def attach(widget):
        widget.get_root().add_controller(keys)
        first = next(actions(widget), None)
        if autofocus and first:
            first.grab_focus()

    def detach(widget):
        if keys.get_widget():
            keys.get_widget().remove_controller(keys)

    body.connect("map", attach)
    body.connect("unmap", detach)
    if body.get_mapped():
        attach(body)


def lexeme(row):
    from ui import Gtk, box

    cell = box(gap=4)
    cell.append(caption(row["form"], "title", 20))
    meta = box(False, 8)
    roman = caption(row["translit"], "accent", 18)
    roman.set_hexpand(True)
    meta.append(roman)
    code = row["code"]
    if code:
        badge = caption(f"{code} · {occurrences(code):,}×", "hud")
        badge.add_css_class("badge")
        badge.set_valign(Gtk.Align.CENTER)
        badge.set_wrap(False)
        meta.append(badge)
    cell.append(meta)
    cell.append(caption(row["english"]))
    return cell


def show(reader, chosen=None):
    from ui import label, button, box, Gtk, describe
    from studio import clear
    from engine import BOOKS
    from studio import short

    b, c, v = reader.place
    body = reader.panel("Words")
    data = rows(b, c, v)
    reader.word_code = ""
    body.set_spacing(10)
    body.append(label(f"{b} {c}:{v} · Berean order", "hud"))
    if not data:
        body.append(label("No word data for this reference or pack unavailable."))
        return
    if chosen is None:
        import echoes

        body.append(label("HEBREW" if BOOKS.index(b) < 39 else "GREEK", "eyebrow"))
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            min_children_per_line=1,
            max_children_per_line=1,
            row_spacing=4,
        )
        body.append(flow)

        def detail(i):
            reader.drill(0, lambda: show(reader, i))

        for i, row in enumerate(data):
            chip = button("", lambda i=i: detail(i), style="compact")
            chip.set_hexpand(True)
            chip.set_child(lexeme(row))
            chip.add_css_class("lexeme")
            describe(chip, " · ".join([row["form"], row["translit"], row["english"],
                                       row["code"] or "No number"]))
            flow.append(chip)
        echo = echoes.peek(reader)
        if echo:
            body.append(echo)
        navigate(body, reader.close_panel)
        return

    import roots

    row = data[chosen]
    code = row["code"]
    reader.word_code = code if code and code[0] in "GH" else ""
    info = definition(code) if code else {}
    panel = card("LEXEME")
    panel.append(lexeme(row))
    if info.get("lemma") and info["lemma"] != row["form"]:
        panel.append(caption("Headword  ·  " + info["lemma"], "token"))
    panel.append(caption(grammar(row["grammar"]), "small"))
    body.append(panel)
    if not code:
        panel.append(label("No Strong’s number", "small"))
        return
    refs = uses(code)
    counts = dict(zip(BOOKS, frequencies(code)))
    body.append(roots.projection_card(reader, code, sum(counts.values()), len(refs)))
    guide = pronunciation(code, info)
    if guide:
        body.append(label("Headword pronunciation  ·  " + guide))
        body.append(
            label(
                (
                    "CrossWire StrongsGreek 2.0"
                    if code.startswith("G")
                    else "Open Scriptures Hebrew dictionary"
                )
                + " · dictionary form only",
                "small",
            )
        )
    else:
        body.append(label("No verified pronunciation for this headword.", "small"))
    for key, heading in [
        ("strongs_def", "Definition"),
        ("derivation", "Derivation"),
        ("kjv_def", "KJV renderings"),
    ]:
        if info.get(key):
            body.append(caption(heading.upper(), "eyebrow"))
            body.append(caption(info[key].strip()))
    peak = max(1, max(counts.values(), default=1))
    which = None
    # Keep the full, keyboard-accessible per-book table a disclosure away.
    from ui import disclosure

    chart = box(gap=2)
    all_books = disclosure("Concordance · 66 books")
    all_books.set_child(chart)
    body.append(all_books)
    results = box()
    body.append(results)

    def select(name):
        nonlocal which
        which = name if name != which else None
        for entry in chart:
            (entry.add_css_class if entry.book == which else entry.remove_css_class)(
                "current"
            )
        clear(results)
        items = [q for q in refs if not which or q.rsplit(" ", 1)[0] == which]
        results.append(
            label(f"{which or 'All books'} · {len(items)} linked passages", "hud")
        )

        def batch(i):
            for j, ref in enumerate(items[i : i + 25]):
                item = button(ref, lambda q=ref: reader.find(q), style="compact")
                results.append(item)
                if not j and (i or name):
                    all_books.set_expanded(False)
                    item.grab_focus()
            if i + 25 < len(items):
                more = button("More", lambda: (results.remove(more), batch(i + 25)))
                results.append(more)

        batch(0)

    for name, n in counts.items():
        size = max(1, round(n * 12 / peak)) if n else 0
        row = button(
            f"{short(name)}  {'█' * size:░<12}  {n:,}",
            lambda name=name: select(name),
            style="compact",
        )
        row.book = name
        row.get_child().add_css_class("hud")
        row.get_child().set_xalign(0)
        describe(row, f"{name}: {n} occurrences")
        row.set_sensitive(n > 0)
        chart.append(row)
    select(None)
    navigate(body, reader.close_panel)


if __name__ == "__main__":
    if sys.argv[1] == "pronunciation":
        build_guides(Path(sys.argv[2]))
    else:
        build(Path(sys.argv[1]))
