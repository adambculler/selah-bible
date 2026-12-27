"""CrossWire Easton 2.0.1 and MHCC 2.0. Read source text only, no HTML execution."""

from pathlib import Path
import functools, html, re, sqlite3, struct, sys, zipfile, zlib
from engine import Bible, BOOKS

DB = Path(__file__).resolve().parent / "studies" / "reference.db"


def plain(raw):
    text = raw.rstrip(b"\x00").decode("utf8")
    text = re.sub(r"</(?:p|div|title|sense)>", "\n", text)
    text = html.unescape(re.sub("<[^>]+>", "", text)).strip()
    # Easton's copy uses a full stop after "In the LXX." mid-sentence;
    # it is a comma, not a sentence break (and "the LXX. version" takes
    # no stop at all).
    return (
        text.replace("In the LXX. ", "In the LXX, ")
        .replace("LXX. version", "LXX version")
    )


def build(root):
    tmp = DB.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(
        "create table dictionary(term text primary key, body); create table passages(b,c,v,k,primary key(b,c,v)) without rowid; create table comments(k integer primary key,body);"
    )
    with zipfile.ZipFile(root / "Easton.zip") as z:

        def data(ext):
            return z.read("modules/lexdict/zld/easton/easton." + ext)

        blob = data("zdt")
        index = data("dat")
        chunks = [
            zlib.decompress(blob[i : i + n])
            for i, n in struct.iter_unpack("<II", data("zdx"))
        ]
        for offset, length in struct.iter_unpack("<II", data("idx")):
            term, locator = index[offset : offset + length].split(b"\r\n", 1)
            if len(locator) != 8:
                continue
            block, pos = struct.unpack("<II", locator)
            chunk = chunks[block]
            i, n = struct.unpack_from("<II", chunk, 4 + 8 * pos)
            db.execute(
                "insert or ignore into dictionary values(?,?)",
                (term.decode(), plain(chunk[i : i + n])),
            )
    bible = Bible()
    with zipfile.ZipFile(root / "MHCC.zip") as z:
        for prefix, books in [("ot", BOOKS[:39]), ("nt", BOOKS[39:])]:

            def data(ext):
                return z.read("modules/comments/zcom/mhcc/" + prefix + ".bz" + ext)

            blob = data("z")
            blocks = [
                zlib.decompress(blob[i : i + n])
                for i, n, size in struct.iter_unpack("<III", data("s"))
            ]
            refs = list(struct.iter_unpack("<IIH", data("v")))
            cursor = 2
            known = {}
            for ordinal, b in enumerate(books, 1):
                for c in range(bible.chapters("KJV", b) + 1):
                    for v in (
                        [0]
                        if c == 0
                        else [0] + [n for n, _ in bible.chapter("KJV", b, c)]
                    ):
                        record = refs[cursor]
                        cursor += 1
                        block, i, n = record
                        if n == 0:
                            if v:
                                db.execute(
                                    "insert into passages values(?,?,?,NULL)", (b, c, v)
                                )
                            continue
                        if block != ordinal:
                            raise ValueError((b, c, v, record))
                        if record not in known:
                            text = plain(blocks[block][i : i + n])
                            known[record] = db.execute(
                                "insert into comments(body) values(?)", (text,)
                            ).lastrowid
                        db.execute(
                            "insert into passages values(?,?,?,?)",
                            (b, c, v, known[record]),
                        )
            if cursor != len(refs):
                raise ValueError((cursor, len(refs)))
    text = (root / "mhcc.txt").read_text(encoding="utf-8-sig")
    headers = list(re.finditer(r"^ {22,}([A-Za-z1-3].*)$", text, re.M))[3:-1]
    if [h[1].strip() for h in headers] != BOOKS:
        raise ValueError("Unexpected CCEL book order")
    for h, b in zip(headers, BOOKS):
        intro = " ".join(text[h.end() :].split("________", 1)[0].split())
        if not intro or intro.startswith("Chapter ") or len(intro) > 10000:
            continue
        k = db.execute("insert into comments(body) values(?)", (intro,)).lastrowid
        db.execute("insert or replace into passages values(?,0,0,?)", (b, k))
    print(
        "Book introductions",
        db.execute(
            'select count(*) from passages join comments using(k) where c=0 and body!=""'
        ).fetchone(),
    )
    bible.db.close()
    db.commit()
    for table in ["dictionary", "passages", "comments"]:
        print(table, db.execute(f"select count(*) from {table}").fetchone())
    print(db.execute("pragma integrity_check").fetchone())
    db.close()
    tmp.replace(DB)


@functools.cache
def conn():
    return sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)


def entry(q):
    row = (
        conn()
        .execute("select body from dictionary where term=?", (q.strip().upper(),))
        .fetchone()
    )
    return row[0] if row else ""


def comment(book, c, v):
    row = (
        conn()
        .execute(
            "select body from passages left join comments using(k) where b=? and c=? and v=?",
            (book, c, v),
        )
        .fetchone()
    )
    if not row:
        return ""
    if row[0] or not v:
        return row[0] or ""
    # Some SWORD index entries cover only the first part of a printed heading.
    # Accept a second range only when the first agrees with the entire index span.
    parts = []
    matches = []
    for lo, hi, count, body in conn().execute(
        "select min(v),max(v),count(*),body from passages join comments using(k) where b=? and c=? and v>0 group by k order by min(v)",
        (book, c),
    ):
        if not body:
            continue
        parts.append(body)
        heading = re.search(
            r"\bVerses? (\d+)(?:-(\d+))?\s*,\s*(\d+)(?:-(\d+))?(?=\s+[A-Za-z])", body
        )
        if not heading or hi - lo + 1 != count:
            continue
        a, z, x, y = heading.groups()
        if (int(a), int(z or a)) == (lo, hi) and hi < int(x) <= v <= int(y or x):
            matches.append(body)
    if len(matches) == 1:
        return matches[0]
    if not parts:
        chapter = comment(book, c, 0)
        if chapter:
            parts.append(chapter)
    return CONTEXT + "\n\n".join(parts) if parts else ""


CONTEXT = "Chapter context only · no entry indexed for this verse.\n\n"


def present(body):
    """Space printed headings without changing the stored commentary."""

    def heading(m):
        numbers = re.sub(r"\s*,\s*", ", ", m[2]).replace("-", "–")
        return "\n\n" + m[1] + " " + numbers + "\n\n"

    body = re.sub(
        r"\b(Verses?) (\d+(?:-\d+)?(?:\s*,\s*\d+(?:-\d+)?)*)\s+", heading, body
    )
    body = re.sub(r"(?<=\S)(\(\d+(?:-\d+)?\))", r" \1", body)
    body = re.sub(r"(?<=\)) {3,}", r"\n", body)
    lines = "\n".join(line.strip() for line in body.strip().splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines)


def echo(verse, body, others=()):
    """Return a source excerpt with distinctive shared words, never an alignment."""

    def windows(text):
        words = re.findall(r"\w+", text.casefold())
        return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}

    phrases = windows(verse)
    for other in others:
        phrases.difference_update(windows(other))
        if not phrases:
            return None
    if not phrases:
        return None
    found = None
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        tokens = re.findall(r"\w+", sentence.casefold())
        if any(tuple(tokens[i : i + 5]) in phrases for i in range(len(tokens) - 4)):
            if found is not None:
                return None
            found = sentence.strip()
    return found if found and len(found) <= 480 else None


TRAILS = {
    "Timeline · Joseph in Egypt": [
        ("Joseph", "Genesis 37:28"),
        ("Joseph", "Genesis 41:46"),
        ("Joseph", "Genesis 45:6"),
        ("Jacob", "Genesis 47:28"),
        ("Joseph", "Genesis 50:26"),
    ],
    "Family line · Abraham to Jacob": [
        ("Abraham", "Genesis 11:27"),
        ("Isaac", "Genesis 21:3"),
        ("Jacob", "Genesis 25:26"),
    ],
    "Family line · Ruth to David": [
        ("Boaz", "Ruth 4:18–22"),
        ("Ruth", "Matthew 1:5–6"),
        ("David", "Matthew 1:6"),
    ],
    "Weights & measures": [
        ("Cubit", "Exodus 25:10"),
        ("Measure", "Leviticus 19:36"),
        ("Bath", "Ezekiel 45:11"),
        ("Shekel", "Ezekiel 45:12"),
    ],
}


def trail(reader, title):
    from ui import button, label, disclosure

    p = reader.panel(title)
    p.append(button("← Reference", lambda: reader.studio(3)))
    p.append(
        label(
            "Selected passages in narrative order · "
            + reader.ed
            + " · historical dictionary estimates may vary.",
            "small",
        )
    )
    for term, q in TRAILS[title]:
        dest = reader.bible.passage(reader.ed, q)
        if not dest:
            p.append(label(q + " · unavailable"))
            continue
        b, c, v, end = dest
        text = " ".join(
            s for n, s in reader.bible.chapter(reader.ed, b, c) if v <= n <= end
        )
        reader.tile(p, q, text, lambda q=q: reader.find(q))
        more = disclosure("Easton · " + term)
        more.set_child(label(entry(term)))
        p.append(more)


def terms(reader):
    text = reader.lines[reader.place[2]]
    words = list(dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z-]{2,}", text)))
    names = [
        word.upper()
        for word in sorted(words, key=lambda w: not w[0].isupper())
        if word.lower()
        not in "the and with him his then now was had are for her your you she see how from that this they".split()
    ]
    return list(dict.fromkeys(w for w in names if entry(w)))[:12]


def article(reader, term):
    from ui import label

    p = reader.panel(term.title())
    p.append(label("Easton · 1897 · historical reference", "small"))
    text = label(entry(term), "comment")
    text.set_selectable(True)
    p.append(text)


def show(reader):
    from ui import button, label, Gtk, disclosure

    panel = reader.panel("Reference")
    b, c, v = reader.place
    if not DB.exists():
        panel.append(label("Optional reference pack not installed."))
        return
    try:
        intro = comment(b, 0, 0)
        text = comment(b, c, v)
    except sqlite3.Error:
        panel.append(label("Reference pack unavailable."))
        return
    from studio import flow

    chips = flow(3)
    panel.append(chips)

    def open_term(t):
        reader.drill(3, lambda: article(reader, t))

    for term in terms(reader):
        chips.append(
            button("✦ " + term.title(), lambda t=term: open_term(t), style="compact")
        )
    from ui import describe

    field = Gtk.Entry(placeholder_text="Try Aaron or cubit")
    describe(field, "Search Easton’s Bible Dictionary")
    panel.append(field)
    from ui import box

    answers = box()
    panel.append(answers)

    def query(*_):
        while answers.get_first_child():
            answers.remove(answers.get_first_child())
        q = field.get_text().upper().strip()[:70]
        if not q:
            return
        hits = (
            conn()
            .execute(
                "select term from dictionary where term>=? and term<? order by term limit 12",
                (q, q + "\uffff"),
            )
            .fetchall()
        )
        if not hits:
            answers.append(label("No matching entry.", "small"))
        for (term,) in hits:
            answers.append(
                button(term.title(), lambda t=term: open_term(t), style="tile")
            )

    field.connect("changed", query)
    panel.append(label("MATTHEW HENRY", "eyebrow"))
    if intro:
        overview = disclosure("Introduction · " + b)
        overview.set_child(label(intro))
        panel.append(overview)
    courses = disclosure("Timeline, family lines & measures")
    listbox = box()
    courses.set_child(listbox)
    panel.append(courses)
    for title in TRAILS:
        listbox.append(
            button(
                title,
                lambda t=title: reader.drill(3, lambda: trail(reader, t)),
                style="tile",
            )
        )
    if text.startswith(CONTEXT):
        panel.append(label(f"{b} {c} · Chapter commentary", "badge"))
        context = text[len(CONTEXT) :]
        chapter = dict(reader.bible.chapter("KJV", b, c))
        excerpt = echo(
            chapter.get(v, ""), context, (s for n, s in chapter.items() if n != v)
        )
        context = present(context)
        if excerpt:
            panel.append(label(excerpt, "echo"))
            more = disclosure("Read full chapter context")
            more.set_child(label(context, "comment"))
            panel.append(more)
        else:
            panel.append(label(context, "comment"))
    else:
        panel.append(label(f"{b} {c}:{v}", "title"))
        for part in (present(text) or "No entry at this verse number.").split("\n\n"):
            panel.append(
                label(part, "badge" if part.startswith("Verse") else "comment")
            )
        sections = conn().execute(
            "select body from passages join comments using(k) where b=? and c=? and v>0 group by k order by min(v)",
            (b, c),
        )
        context = "\n\n".join(present(s) for (s,) in sections if s)
        if context:
            more = disclosure("Full chapter commentary")
            more.set_child(label(context, "comment"))
            panel.append(more)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
