"""Curated Biblical Threads: short, offline arcs across the canon.

Each stop is (ref, short_note); refs use short book names resolved by
parse_ref() against engine.BOOKS. No network, no claims beyond the text.
"""

import re

# Short-name aliases -> canonical engine.BOOKS names.
ALIASES = {
    "GEN": "Genesis", "GENESIS": "Genesis",
    "EXOD": "Exodus", "EXODUS": "Exodus",
    "DEUT": "Deuteronomy", "DEUTERONOMY": "Deuteronomy",
    "1KGS": "1 Kings", "1 KGS": "1 Kings", "1KING": "1 Kings", "1 KINGS": "1 Kings",
    "2SAM": "2 Samuel", "2 SAM": "2 Samuel", "2SAMUEL": "2 Samuel",
    "PS": "Psalms", "PSALM": "Psalms", "PSALMS": "Psalms",
    "PROV": "Proverbs", "PROVERBS": "Proverbs",
    "ISA": "Isaiah", "ISAIAH": "Isaiah",
    "JER": "Jeremiah", "JEREMIAH": "Jeremiah",
    "EZEK": "Ezekiel", "EZEKIEL": "Ezekiel",
    "JOHN": "John",
    "1PET": "1 Peter", "1 PET": "1 Peter", "1PETER": "1 Peter",
    "1COR": "1 Corinthians", "1 COR": "1 Corinthians", "1CORINTHIANS": "1 Corinthians",
    "LUKE": "Luke",
    "HEB": "Hebrews", "HEBREWS": "Hebrews",
    "REV": "Revelation", "REVELATION": "Revelation",
}

THREADS = [
    ("The Seed & The Lamb", [
        ("Gen 3:15", "The promised seed who crushes the serpent."),
        ("Gen 22:8", "Abraham lays Isaac on the altar."),
        ("Exod 12:13", "The blood on the doorposts spares the house."),
        ("Isa 53:7", "The Lamb leads and is silent."),
        ("John 1:29", "Behold the Lamb of God."),
        ("1 Pet 1:19", "Precious blood of Christ, a lamb without blemish."),
        ("Rev 5:6", "The Lamb standing as if slain."),
    ]),
    ("Temple & Presence", [
        ("Gen 2:8", "A garden planted in Eden."),
        ("Exod 40:34", "The glory fills the tabernacle."),
        ("1 Kgs 8:10", "The cloud fills the house of the LORD."),
        ("Ezek 47:1", "The river flows from the threshold."),
        ("John 1:14", "The Word dwells among us."),
        ("1 Cor 3:16", "You are the temple of God."),
        ("Rev 21:3", "God dwells with His people; no temple needed."),
    ]),
    ("Living Water", [
        ("Exod 17:6", "Water from the rock at Massah."),
        ("Ps 42:1", "My soul thirsts for God."),
        ("Isa 55:1", "Come, drink freely from the waters of salvation."),
        ("Jer 2:13", "Waters dug without cause."),
        ("John 4:14", "A spring of water gushing up into life."),
        ("John 7:38", "Rivers of living water."),
        ("Rev 22:1", "The river of the water of life."),
    ]),
    ("Light in Darkness", [
        ("Gen 1:3", "God said, Let there be light."),
        ("Ps 27:1", "The LORD is my light and salvation."),
        ("Isa 9:2", "The people who walked in darkness saw a great light."),
        ("Isa 60:1", "Arise, shine; your light has come."),
        ("John 1:5", "The light shines in the darkness."),
        ("John 8:12", "I am the light of the world."),
        ("Rev 22:5", "The Lamb is its light."),
    ]),
    ("Shepherd & Flock", [
        ("Gen 48:15", "God, who has been my shepherd all my life."),
        ("Ps 23:1", "The LORD is my shepherd."),
        ("Isa 40:11", "He tends His flock like a shepherd."),
        ("Ezek 34:11", "I will seek and save My sheep."),
        ("John 10:11", "I am the good shepherd."),
        ("Heb 13:20", "The great Shepherd of the sheep."),
        ("Rev 7:17", "The Lamb will shepherd them."),
    ]),
    ("Tree of Life", [
        ("Gen 2:9", "The tree of life in the middle of the garden."),
        ("Gen 3:24", "He placed cherubim to guard the way to the tree."),
        ("Prov 3:18", "She is a tree of life to those who hold her fast."),
        ("Prov 11:30", "The fruit of the righteous is a tree of life."),
        ("Ezek 47:12", "Fruit for food, leaves for healing."),
        ("Rev 2:7", "To the one who conquers, the tree of life."),
        ("Rev 22:2", "The leaves of the tree for the healing of the nations."),
    ]),
    ("Exile & Return", [
        ("Gen 3:23", "Driven out of the garden."),
        ("Deut 30:3", "God will turn you back from captivity."),
        ("Ps 137:1", "By the rivers of Babylon we sat down and wept."),
        ("Isa 40:3", "A voice cries in the wilderness: prepare the way."),
        ("Jer 29:11", "Plans to give you hope and a future."),
        ("Luke 15:20", "The prodigal runs home."),
        ("Heb 11:16", "They longed for a better country."),
    ]),
    ("Covenant & Promise", [
        ("Gen 9:13", "I set My rainbow in the cloud."),
        ("Gen 12:2", "I will make you a great nation."),
        ("Gen 15:5", "Look toward heaven and count the stars."),
        ("Exod 19:5", "If you will obey Me fully, you will be My treasure."),
        ("2 Sam 7:16", "Your house and kingdom will endure forever."),
        ("Jer 31:31", "A new covenant written on the heart."),
        ("Luke 22:20", "This cup is the new covenant in My blood."),
    ]),
]

_PATTERN = re.compile(r"^([1-3]?\s*[A-Za-z]+)\s+(\d+):(\d+)$")


def picker(reader):
    from ui import box, button, describe
    import words

    body = reader.panel("Threads")
    body.set_spacing(8)
    body.append(words.caption("BIBLICAL THREADS", "eyebrow"))

    def pick(name):
        reader.close_panel()
        reader.start_thread(name)

    for name, stops in THREADS:
        row = button("", lambda n=name: pick(n), style="compact")
        row.add_css_class("lexeme")
        cell = box(gap=4)
        cell.append(words.caption(name, "token"))
        route = f"{len(stops)} stops  ·  {stops[0][0]} → {stops[-1][0]}"
        cell.append(words.caption(route, "hud"))
        row.set_child(cell)
        describe(row, f"{name}, {len(stops)} stops")
        body.append(row)
    words.navigate(body, reader.close_panel)


def parse_ref(ref):
    """'Exod 12:13' -> ('Exodus', 12, 13); None when unresolvable."""
    m = _PATTERN.match(ref.strip())
    if not m:
        return None
    key = re.sub(r"\s+", "", m.group(1).upper())
    book = ALIASES.get(key) or ALIASES.get(m.group(1).upper())
    if not book:
        return None
    return book, int(m.group(2)), int(m.group(3))


def get(name):
    for title, stops in THREADS:
        if title.lower() == name.lower():
            return title, stops
    return None


def resolve(bible, ed, name):
    """Stops as (book, chapter, verse, note, text) — text '' when absent."""
    found = get(name)
    if not found:
        return []
    _, stops = found
    out = []
    for ref, note in stops:
        parsed = parse_ref(ref)
        if not parsed:
            continue
        b, c, v = parsed
        text = dict(bible.chapter(ed, b, c)).get(v, "")
        out.append((b, c, v, note, text))
    return out


def clamp_index(index, count):
    return max(0, min(count - 1, index)) if count else 0
