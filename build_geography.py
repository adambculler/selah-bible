"""Build an offline geography supplement from OpenBible and Natural Earth snapshots."""

import json, tempfile, sys
from pathlib import Path
from engine import BOOKS, OSIS
from atlas import PICKS
from collections import defaultdict


def build(root, out):
    modern = {m["id"]: m for m in map(json.loads, (root / "modern.jsonl").open())}
    seen = {a for _, a, _ in PICKS}
    sites = []
    names = set()
    book = dict(zip(OSIS, BOOKS))
    for r in map(json.loads, (root / "ancient.jsonl").open()):
        if r["id"] in seen or "settlement" not in r["types"]:
            continue
        choices = sorted(
            (
                (z["score"], m)
                for m, z in r.get("modern_associations", {}).items()
                if modern.get(m, {}).get("lonlat")
            ),
            reverse=True,
        )
        if (
            not choices
            or choices[0][0] < 800
            or len(choices) > 1
            and choices[0][0] == choices[1][0]
        ):
            continue
        score, m = choices[0]
        item = modern[m]
        x, y = map(float, item["lonlat"].split(","))
        refs = []
        if not (10 < x < 46 and 26 < y < 44):
            continue
        for verse in r.get("verses", ()):
            parts = verse["osis"].split(".")
            if (
                len(parts) == 3
                and parts[0] in book
                and parts[1].isdigit()
                and parts[2].isdigit()
                and min(int(parts[1]), int(parts[2])) > 0
            ):
                refs.append([book[parts[0]], int(parts[1]), int(parts[2])])
        name = {"Antioch 1": "Syrian Antioch", "Antioch 2": "Pisidian Antioch"}.get(
            r["friendly_id"], r["friendly_id"]
        )
        if not refs or name in names or name in {n for n, _, _ in PICKS}:
            continue
        names.add(name)
        sites.append(
            dict(
                name=name,
                modern=item["friendly_id"],
                x=x,
                y=y,
                refs=refs,
                confidence="high" if score == 1000 else "probable",
                source=[r["id"], m],
            )
        )
    sites.sort(
        key=lambda p: (
            not any(b == "Acts" for b, _, _ in p["refs"]),
            -len(p["refs"]),
            p["name"],
        )
    )
    sites = sites[:178]

    def features(key):
        return json.loads((root / f"ne_10m_{key}.geojson").read_text())["features"]

    waters = defaultdict(list)
    for key in ["lakes", "rivers_lake_centerlines"]:
        for f in features(key):
            name = f["properties"].get("name")
            if name in ("Jordan", "Sea of Galilee", "Dead Sea"):
                for line in f["geometry"]["coordinates"]:
                    if all(34 < x < 37 and 30 < y < 35 for x, y in line):
                        waters[name].append(line)
    assert len(waters) == 3
    from shapely.geometry import shape, box

    clip = box(6, 21, 50, 49)
    land = []
    for f in features("land"):
        geo = (
            shape(f["geometry"])
            .intersection(clip)
            .simplify(0.004, preserve_topology=True)
        )
        if geo.is_empty:
            continue
        for poly in getattr(geo, "geoms", [geo]):
            if poly.geom_type == "Polygon":
                land.append(
                    [[round(x, 5), round(y, 5)] for x, y in poly.exterior.coords]
                )
    print(len(sites), len(land), {k: sum(map(len, v)) for k, v in waters.items()})
    assert land and len(sites) > 100
    with tempfile.NamedTemporaryFile("w", dir=out.parent, delete=False) as temp:
        json.dump(
            dict(sites=sites, waters=waters, land=land), temp, separators=(",", ":")
        )
    Path(temp.name).replace(out)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
