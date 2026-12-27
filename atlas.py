"""OpenBible.info, CC BY 4.0: selected point associations and passage links.
Coastline: Natural Earth 1:10m, cropped to the southern Levant. North up.
"""

import json, math, sys, functools
from pathlib import Path

FILE = Path(__file__).resolve().parent / "studies" / "atlas.json"
PICKS = [
    ("Bethlehem", "a112427", "m9b8daa"),
    ("Jerusalem", "a15257a", "m66c5b8"),
    ("Nazareth", "af5884f", "mb3f688"),
    ("Capernaum", "af2161c", "m66efd0"),
    ("Cana", "a031bda", "m7c7d60"),
    ("Jericho · NT", "aaf03fa", "mdf4652"),
    ("Joppa", "ae023a9", "mcb49f3"),
    ("Caesarea", "a58735e", "m11da12"),
    ("Damascus", "a69c1d4", "m878978"),
    ("Jericho · OT", "a231f80", "m95349d"),
    ("Shechem", "adf74d4", "m657590"),
    ("Dothan", "ab635e4", "m8774a2"),
    ("Bethel", "a64f355", "me58522"),
    ("Mount Carmel", "a3e21c6", "mf9b7d7"),
    ("Jezreel", "ae0bf4a", "mda3bc1"),
    ("Samaria", "a041bb3", "me64af8"),
    ("Hebron", "a85151a", "m86f941"),
    ("Shiloh", "aa4680a", "m12f296"),
    ("Gibeon", "aede336", "mf55105"),
    ("Megiddo", "a8554e3", "mf52435"),
    ("Tyre", "a160272", "m11c602"),
    ("Sidon", "a98e4d7", "mfccaed"),
]


def build(root):
    from engine import OSIS, BOOKS

    lookup = dict(zip(OSIS, BOOKS))

    def records(file):
        with (root / (file + ".jsonl")).open() as f:
            return {r["id"]: r for r in map(json.loads, f)}

    ancient = records("ancient")
    modern = records("modern")
    points = []
    for name, a, m in PICKS:
        item = modern[m]
        score = item["ancient_associations"][a]["score"]
        x, y = map(float, item["lonlat"].split(","))
        refs = []
        for record in ancient[a]["verses"]:
            fields = record["osis"].split(".")
            if (
                len(fields) == 3
                and fields[0] in lookup
                and fields[1].isdigit()
                and fields[2].isdigit()
            ):
                refs.append([lookup[fields[0]], int(fields[1]), int(fields[2])])
        confidence = (
            "high" if score == 1000 else "probable" if score >= 800 else "disputed"
        )
        print(name, x, y, score, len(refs))
        points.append(
            dict(
                name=name,
                modern=item["friendly_id"],
                x=x,
                y=y,
                confidence=confidence,
                refs=refs,
            )
        )
    coast = []
    for feature in json.loads((root / "ne_10m_coastline.geojson").read_text())[
        "features"
    ]:
        geometry = feature["geometry"]
        lines = (
            geometry["coordinates"]
            if geometry["type"] == "MultiLineString"
            else [geometry["coordinates"]]
        )
        for line in lines:
            segment = [[x, y] for x, y in line if 33.5 < x < 36.9 and 30.9 < y < 34.5]
            if segment:
                if segment[0][1] > segment[-1][1]:
                    segment.reverse()
                if not coast:
                    coast = segment
                elif coast[-1] == segment[0]:
                    coast.extend(segment[1:])
                elif segment[-1] == coast[0]:
                    coast = segment[:-1] + coast
    if len(coast) < 10 or coast[0][1] > 31.5 or coast[-1][1] < 33.8:
        raise ValueError("Missing coastline")
    print("Coast", len(coast), coast[0], coast[-1])
    for stops in journeys.values():
        for name, ref in stops:
            book, pos = ref.rsplit(" ", 1)
            chapter, verse = map(int, pos.split(":"))
            if not any(
                p["name"] == name and [book, chapter, verse] in p["refs"]
                for p in points
            ):
                raise ValueError((name, ref))
    import tempfile

    with tempfile.NamedTemporaryFile("w", dir=FILE.parent, delete=False) as tmp:
        json.dump(dict(points=points, coast=coast), tmp)
    Path(tmp.name).replace(FILE)
    load.cache_clear()


@functools.cache
def load():
    try:
        obj = json.loads(FILE.read_text())
        places = obj["points"]
        coast = obj.get("coast", [])
        from engine import BOOKS

        if not isinstance(places, list):
            raise ValueError
        for p in places:
            if not (
                33 < p["x"] < 37 and 30 < p["y"] < 35 and isinstance(p["refs"], list)
            ):
                raise ValueError
            if not all(
                isinstance(p[k], str) and p[k].isprintable() and p[k]
                for k in ("name", "modern")
            ):
                raise ValueError
            if p["confidence"] not in ("high", "probable", "disputed"):
                raise ValueError
            for book, ch, v in p["refs"]:
                if (
                    book not in BOOKS
                    or type(ch) != int
                    or type(v) != int
                    or min(ch, v) < 1
                ):
                    raise ValueError
        if len({p["name"] for p in places}) != len(places):
            raise ValueError
        try:
            if not isinstance(coast, list) or not all(
                33 <= x <= 37 and 30 <= y <= 35 for x, y in coast
            ):
                coast = []
        except (TypeError, ValueError):
            coast = []
        return places, coast
    except (OSError, TypeError, KeyError, ValueError):
        return [], []


def match(b, c, v):
    return gazetteer().get((b, c, v), [])


journeys = {
    "Jacob to Bethel": [("Shechem", "Genesis 35:4"), ("Bethel", "Genesis 35:6")],
    "Joseph to Dothan": [("Shechem", "Genesis 37:14"), ("Dothan", "Genesis 37:17")],
    "Elijah to Jezreel": [
        ("Mount Carmel", "1 Kings 18:42"),
        ("Jezreel", "1 Kings 18:46"),
    ],
    "Elisha returns to Samaria": [
        ("Bethel", "2 Kings 2:23"),
        ("Mount Carmel", "2 Kings 2:25"),
        ("Samaria", "2 Kings 2:25"),
    ],
    "Joseph to Bethlehem": [("Nazareth", "Luke 2:4"), ("Bethlehem", "Luke 2:4")],
    "Jesus to Capernaum": [("Nazareth", "Matthew 4:13"), ("Capernaum", "Matthew 4:13")],
    "Peter to Caesarea": [("Joppa", "Acts 10:23"), ("Caesarea", "Acts 10:24")],
}


def available(points):
    names = {p["name"] for p in points}
    return {
        key: stops
        for key, stops in journeys.items()
        if all(name in names for name, _ in stops)
    }


def project(w, h, x, y):
    scale = min(w / 2.4, h / 2.5)
    return w / 2 + (x - 35.42) * 0.84 * scale, h / 2 + (32.58 - y) * scale


def nearest(w, h, x, y, active):
    hits = []
    for i, p in enumerate(load()[0]):
        distance = math.dist((x, y), project(w, h, p["x"], p["y"]))
        if distance <= 12:
            hits.append((distance, i))
    if not hits:
        return None
    hits.sort()
    if hits[0][1] == active and len(hits) > 1 and hits[1][0] - hits[0][0] < 4:
        return hits[1][1]
    return hits[0][1]


def draw(ctx, w, h, active, route=None):
    if min(w, h) < 4:
        return []
    points, coast = load()
    stops = available(points).get(route, [])

    def proj(x, y):
        return project(w, h, x, y)

    ctx.set_source_rgb(0.12, 0.23, 0.22)
    ctx.paint()
    if coast:
        ctx.move_to(-w, 2 * h)
        for pt in coast:
            ctx.line_to(*proj(*pt))
        ctx.line_to(-w, -h)
        ctx.close_path()
        ctx.set_source_rgb(0.08, 0.17, 0.25)
        ctx.fill_preserve()
        ctx.set_source_rgb(0.43, 0.63, 0.7)
        ctx.set_line_width(1)
        ctx.stroke()
    ctx.select_font_face("Sans")
    ctx.set_font_size(10)
    ctx.set_source_rgb(0.82, 0.84, 0.8)
    ctx.move_to(w - 35, 21)
    ctx.show_text("N ↑")
    locations = {p["name"]: proj(p["x"], p["y"]) for p in points}
    if stops:
        ctx.save()
        ctx.set_dash([4, 3])
        ctx.set_line_width(1.7)
        ctx.set_source_rgb(1, 0.8, 0.47)
        ctx.new_path()
        ctx.move_to(*locations[stops[0][0]])
        for name, _ in stops[1:]:
            ctx.line_to(*locations[name])
        ctx.stroke()
        ctx.restore()
    focus = {name for name, _ in stops}
    if active is not None and 0 <= active < len(points):
        focus.add(points[active]["name"])
    ordered = sorted(points, key=lambda p: p["name"] in focus, reverse=True)
    gold = (1, 0.82, 0.52)
    white = (0.86, 0.92, 0.87)
    for p in reversed(ordered):
        x, y = locations[p["name"]]
        lit = p["name"] in focus
        ctx.set_source_rgb(*(gold if lit else white))
        if lit:
            ctx.arc(x, y, 6, 0, math.tau)
            ctx.stroke()
        ctx.arc(x, y, 3 if lit else 2.2, 0, math.tau)
        if p["confidence"] == "disputed":
            ctx.stroke()
        else:
            ctx.fill()
    # Keep marks unobstructed; give selected places first choice of label space.
    occupied = [(w - 43, 2, w, 28)] + [
        (x - 7, y - 7, x + 7, y + 7) for x, y in locations.values()
    ]
    labels = []
    for p in ordered:
        name = p["name"]
        x, y = locations[name]
        lit = name in focus
        if not lit and name not in anchors:
            continue
        ctx.set_font_size(12 if lit else 10)
        width = ctx.text_extents(clean(name)).x_advance + 6
        offsets = (9, 24, 39, 54) if lit else (9,)
        for gap, shift in (
            (g, s) for g in offsets for s in (0, -7, 7, -14, 14, -21, 21)
        ):
            for left in (x + gap, x - gap - width):
                top = y + shift - 8
                right = left + width
                bottom = top + 16
                if left < 2 or right > w - 2 or top < 2 or bottom > h - 2:
                    continue
                if any(
                    left < r and right > l and top < b and bottom > t
                    for l, t, r, b in occupied
                ):
                    continue
                occupied.append((left, top, right, bottom))
                labels.append((name, occupied[-1]))
                if gap > 9 or abs(shift) > 7:
                    ctx.save()
                    ctx.set_source_rgb(*(gold if lit else white))
                    ctx.set_line_width(0.7)
                    ctx.move_to(x, y)
                    ctx.line_to(left if left > x else right, top + 8)
                    ctx.stroke()
                    ctx.restore()
                ctx.set_source_rgb(0.08, 0.17, 0.19)
                ctx.rectangle(left, top, width, 16)
                ctx.fill()
                ctx.set_source_rgb(*(gold if lit else white))
                ctx.move_to(left + 3, top + 12)
                ctx.show_text(clean(name))
                break
            else:
                continue
            break
    return labels


voyages = {
    "Paul · Cyprus and Galatia": [
        ("Syrian Antioch", "Acts 13:1"),
        ("Salamis", "Acts 13:5"),
        ("Paphos", "Acts 13:6"),
        ("Perga", "Acts 13:13"),
        ("Pisidian Antioch", "Acts 13:14"),
        ("Iconium", "Acts 14:1"),
        ("Lystra", "Acts 14:8"),
        ("Derbe", "Acts 14:20"),
    ],
    "Paul · Macedonia and Greece": [
        ("Troas", "Acts 16:8"),
        ("Neapolis", "Acts 16:11"),
        ("Philippi", "Acts 16:12"),
        ("Thessalonica", "Acts 17:1"),
        ("Berea", "Acts 17:10"),
        ("Athens", "Acts 17:15"),
        ("Corinth", "Acts 18:1"),
        ("Ephesus", "Acts 18:19"),
    ],
    "Paul · Aegean return": [
        ("Philippi", "Acts 20:6"),
        ("Troas", "Acts 20:6"),
        ("Miletus", "Acts 20:15"),
        ("Caesarea", "Acts 21:8"),
    ],
}


@functools.cache
def geography():
    try:
        raw = json.loads(FILE.with_name("geography.json").read_text())
        for path in raw["land"] + [
            line for group in raw["waters"].values() for line in group
        ]:
            if not path or not all(5 < x < 51 and 20 < y < 50 for x, y in path):
                raise ValueError
        for point in raw["sites"]:
            if not (
                10 < point["x"] < 46
                and 26 < point["y"] < 44
                and point["name"].isprintable()
                and point["modern"].isprintable()
                and point["confidence"] in ("high", "probable")
                and all(len(v) == 3 for v in point["refs"])
            ):
                raise ValueError
        return raw
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        return dict(land=[], waters={}, sites=[])


# OpenBible ancient/modern associations ae7274b, af301ca, a562fcc.
# These are illustrative trail markers, not additional high-confidence cities.
markers = {
    "Emmaus": (35.164190, 31.792890, "Qalunya · disputed candidate"),
    "Egypt": (31.307500, 30.129444, "regional marker only · exact destination unknown"),
    "Sea of Galilee": (35.590033, 32.818906, "lake · shoreline not specified"),
}
anchors = {
    "Jerusalem",
    "Jericho · NT",
    "Capernaum",
    "Bethlehem",
    "Nazareth",
    "Damascus",
}


def clean(name):
    import re

    return re.sub(r" \d+$", "", name)


stories = {
    "Joseph · Hebron to Egypt": [
        (
            "Hebron",
            "Genesis 37:14",
            "Jacob sends Joseph out from the valley of Hebron.",
        ),
        (
            "Shechem",
            "Genesis 37:15",
            "A stranger finds Joseph wandering in the fields.",
        ),
        ("Dothan", "Genesis 37:17", "Joseph follows his brothers to Dothan."),
        ("Egypt", "Genesis 39:1", "In Egypt, Potiphar buys Joseph from the caravan."),
    ],
    "Elijah · Fire and flight": [
        ("Mount Carmel", "1 Kings 18:38", "Fire falls on the offering."),
        ("Jezreel", "1 Kings 18:46", "Elijah outruns Ahab to the entrance of Jezreel."),
        ("Jezreel", "1 Kings 19:2", "Jezebel sends a threat against his life."),
        ("Beersheba 1", "1 Kings 19:3", "Elijah leaves his servant at Beersheba."),
    ],
    "Jesus · Galilean ministry": [
        ("Nazareth", "John 1:45", "Philip tells Nathanael about Jesus of Nazareth."),
        ("Cana", "John 2:1", "A wedding brings the story to Cana."),
        (
            "Capernaum",
            "John 2:12",
            "Jesus spends a few days with family and disciples.",
        ),
        ("Sea of Galilee", "John 6:1", "Jesus crosses the Sea of Galilee."),
        ("Jerusalem", "John 7:14", "Jesus teaches in the temple during the festival."),
    ],
    "Emmaus · Resurrection appearances": [
        ("Jerusalem", "Luke 24:13", "Two disciples leave Jerusalem for Emmaus."),
        ("Emmaus", "Luke 24:30", "At the table Jesus breaks bread."),
        ("Jerusalem", "Luke 24:33", "The two hurry back to tell the others."),
        (
            "Bethany 1",
            "Luke 24:50",
            "Jesus leads them toward Bethany and blesses them.",
        ),
    ],
}
for title, route, scenes in [
    (
        "Paul · First voyage",
        "Paul · Cyprus and Galatia",
        [
            "The church gathers in Antioch.",
            "They proclaim the word in the synagogues.",
            "They cross Cyprus to Paphos.",
            "John leaves the company at Perga.",
            "They enter the synagogue on the Sabbath.",
            "Many Jews and Greeks believe.",
            "A man unable to walk listens to Paul.",
            "Paul and Barnabas leave for Derbe.",
        ],
    ),
    (
        "Paul · Second voyage",
        "Paul · Macedonia and Greece",
        [
            "They come down to Troas.",
            "The ship reaches Neapolis.",
            "They stay in the Roman colony of Philippi.",
            "They reach the synagogue in Thessalonica.",
            "The believers send Paul and Silas away by night.",
            "Paul’s companions bring him to Athens.",
            "Paul travels on to Corinth.",
            "Paul reasons in the synagogue in Ephesus.",
        ],
    ),
]:
    stories[title] = [
        (*stop, scene) for stop, scene in zip(voyages[route], scenes, strict=True)
    ]


def sites():
    return load()[0] + geography()["sites"]


@functools.cache
def gazetteer():
    index = {}
    for p in sites():
        for ref in p["refs"]:
            index.setdefault(tuple(ref), []).append(p)
    return index


def trace(ctx, coords, t):
    ctx.new_path()
    if not coords:
        return
    ctx.move_to(*coords[0])
    remaining = t * (len(coords) - 1)
    for (x, y), (a, b) in zip(coords, coords[1:]):
        if remaining <= 0:
            break
        part = min(1, remaining)
        ctx.line_to(x + (a - x) * part, y + (b - y) * part)
        remaining -= 1


def show(reader, active=None, route=None):
    import cartography

    cartography.show(reader, active, route)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
