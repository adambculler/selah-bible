"""Build available canonical chapter plates. No source images go in SQLite."""
import colorsys
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import zlib

import cairo
import numpy as np
from bookart import SAFE_GLYPHS

ROOT = Path(__file__).resolve().parent
MASTERS = ROOT / 'private-source/art-masters'
DB = ROOT / 'data/art.db'
COLS, ROWS = 168, 40
# Minimum plate-wide number of qualifying fire cells required before any
# fire tag is retained. Below this, fire tags are isolated and cleared.
MIN_FIRE_CELLS = 20
# The reader's verified repertoire omits @. Keep its brightest safe glyph.
RAMP = ''.join(c for c in ' .,:;-~=+*#@' if c in SAFE_GLYPHS)
SCHEMA = '''CREATE TABLE plates (
    key TEXT PRIMARY KEY, cols INTEGER NOT NULL, rows INTEGER NOT NULL,
    glows TEXT NOT NULL, payload BLOB NOT NULL, sha256 TEXT NOT NULL)'''


def canon():
    from engine import BOOKS
    from contextlib import closing
    uri = (ROOT/'data/scripture.db').as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        chapters = db.execute("select distinct book,c from verses where ed='BSB'").fetchall()
    ordered = sorted(chapters, key=lambda row: (BOOKS.index(row[0]), row[1]))
    if len(ordered) != 1189:
        raise ValueError('Expected 1,189 BSB chapters')
    return {b.lower().replace(' ', '-')+'-'+str(c):(b,c) for b,c in ordered}


def catalog():
    chapters = canon()
    found = {p.stem for p in MASTERS.glob('*.png')}
    if len(found) < 100 or found - chapters.keys():
        raise ValueError(f'Invalid chapter inventory ({len(found)}): {found - chapters.keys()}')
    return [key for key in chapters if key in found]


def grid(data, crop=(.06, .94)):
    image = cairo.ImageSurface.create_from_png(io.BytesIO(data))
    w, h = image.get_width(), image.get_height()
    if (w, h) != (1344, 756) or not 0 <= crop[0] < crop[1] <= 1:
        raise ValueError('Expected 1344x756 and a valid vertical crop')
    raw = np.frombuffer(image.get_data(), np.uint8).reshape(h, w, 4)
    rgb = raw[:, :, 2::-1] if sys.byteorder == 'little' else raw[:, :, 1:4]
    edges = np.rint(np.linspace(h*crop[0], h*crop[1], ROWS+1)).astype(int)
    if np.any(np.diff(edges) < 1):
        raise ValueError('Crop too short')
    bands = np.add.reduceat(rgb[:edges[-1]], edges[:-1], axis=0, dtype=float)
    return bands.reshape(ROWS, COLS, w//COLS, 3).mean(axis=2) / np.diff(edges)[:, None, None] / 255


def slot(rgb, light):
    hue, sat, _ = colorsys.rgb_to_hsv(*rgb)
    if sat < .18:
        return 0 if light < .29 else 1 if light < .69 else 2
    hue *= 360
    if hue < 30 or hue >= 330:
        return 3
    if hue < 72:
        return 4
    if hue < 161:
        return 7
    return 6 if hue < 202 else 5


def glyph(lum, mag, angle, color):
    if mag > .58 and lum > .22:
        if angle < 22 or angle >= 158:
            return '=' if lum > .65 else '~' if color == 6 else '-'
        if 68 <= angle < 112:
            return '|' if lum > .45 else ':'
        return '\\' if angle < 68 else '/'
    return RAMP[max(1, round(lum*(len(RAMP)-1)))]


def encode(data):
    rgb = grid(data)
    lum = rgb @ [.2126, .7152, .0722]
    lum = np.clip((lum-.045)/max(.01, np.percentile(lum, 99)-.045), 0, 1)**.92
    def sobel(a):
        p = np.pad(a, 1, mode='edge')
        d = p[:, 2:] - p[:, :-2]
        return d[:-2] + 2*d[1:-1] + d[2:]
    gx, gy = sobel(lum), sobel(lum.T).T
    mag = np.hypot(gx, gy)
    angles = (np.degrees(np.arctan2(gy, gx))+90) % 180
    cells = bytearray()
    colors = np.zeros_like(lum, dtype=int)
    fire_cells = 0
    for y, x in zip(*np.where(lum >= .07)):
        val = lum[y, x]
        s = slot(rgb[y, x], val)
        colors[y, x] = s
        c = glyph(val, mag[y, x], angles[y, x], s)
        tag = 0
        if s == 3 and val > .55:
            tag = 1
            fire_cells += 1
        elif s == 6 and c in '~-=':
            tag = 2
        elif y < .35*ROWS and val > .48 and np.count_nonzero(lum[max(0,y-1):y+2,max(0,x-1):x+2] > .25) == 1:
            tag = 3
        if c not in SAFE_GLYPHS:
            raise ValueError(c)
        cells.extend((int(y), int(x), ord(c), s, round(255*(.25+.75*val)), tag))
    if fire_cells < MIN_FIRE_CELLS:
        # Clear only fire tags; preserve all other tags and cell data.
        for offset in range(0, len(cells), 6):
            if cells[offset + 5] == 1:
                cells[offset + 5] = 0
    if not cells:
        raise ValueError('Empty plate')
    # Place normalized glows at separated concentrations of luminous cells.
    yy, xx = np.indices(lum.shape)
    weight = lum**2 * np.where(colors >= 3, 1., .55)
    padded = np.pad(weight, ((2,2),(5,5)))
    score = np.lib.stride_tricks.sliding_window_view(padded, (5,11)).mean(axis=(-2,-1))
    glows = []
    for _ in range(3):
        y, x = np.unravel_index(score.argmax(), score.shape)
        if score[y,x] < .09:
            break
        region = (abs(xx-x) <= 5) & (abs(yy-y) <= 2)
        s = int(np.bincount(colors[region], weights=weight[region]).argmax())
        glows.append([round((x+.5)/COLS,4),round((y+.5)/ROWS,4),.15,s,round(min(.32,.09+float(score[y,x])*.32),3)])
        score[((xx-x)/COLS)**2 + ((yy-y)/ROWS*.25)**2 < .15**2] = 0
    return json.dumps(glows, separators=(',', ':')), zlib.compress(cells, 9)


def main():
    keys = catalog()
    actual = {p.stem for p in MASTERS.glob('*.png')}
    if actual != set(keys):
        raise ValueError(f'Catalog mismatch: {actual.symmetric_difference(keys)}')
    sizes = []
    with tempfile.TemporaryDirectory(dir=DB.parent) as tmp:
        target = Path(tmp)/'art.db'
        db = sqlite3.connect(target)
        try:
            db.execute('pragma page_size=1024')
            db.execute(SCHEMA)
            with db:
                for key in keys:
                    data = (MASTERS/(key+'.png')).read_bytes()
                    glows, payload = encode(data)
                    sizes.append(len(glows)+len(payload))
                    db.execute('insert into plates values(?,?,?,?,?,?)',
                               (key,COLS,ROWS,glows,payload,hashlib.sha256(data).hexdigest()))
            if db.execute('pragma integrity_check').fetchone() != ('ok',):
                raise ValueError('SQLite integrity check failed')
        finally:
            db.close()
        size = target.stat().st_size
        print(f'{len(sizes)} plates; largest {max(sizes)} bytes; database {size} bytes')
        if max(sizes) > 25000 or size > 14_000_000:
            raise ValueError('Exceeded plate size budget')
        target.replace(DB)


if __name__ == '__main__':
    main()
