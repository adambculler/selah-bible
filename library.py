"""Private, local SQLite storage for Selah. Resume and history are JSON settings."""

from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import tempfile


def valid_ref(ref):
    import re
    from engine import BOOKS

    if not isinstance(ref, str):
        return False
    parts = ref.split("|")
    return (
        len(parts) == 4
        and bool(re.fullmatch("[A-Z0-9]{2,12}", parts[0]))
        and parts[1] in BOOKS
        and all(re.fullmatch("[1-9][0-9]{0,2}", n) for n in parts[2:])
    )


def valid_name(name):
    return (
        isinstance(name, str)
        and 0 < len(name) <= 60
        and name.isprintable()
        and name == name.strip()
    )


def valid_view(value):
    return (
        isinstance(value, list)
        and len(value) == 4
        and valid_ref(value[0])
        and type(value[1]) is int
        and int(value[0].split("|")[-1]) <= value[1] <= 999
        and (value[2] is None or (type(value[2]) is int and 1 <= value[2] <= 999))
        and type(value[3]) in (float, int)
        and 0 <= value[3] <= 1000000
    )


def validate_settings(src):
    from engine import BOOKS

    choices = {
        "size": (16, 18, 21, 24, 28, 34),
        "width": (560, 720, 890),
        "spacing": (1.35, 1.62, 1.9),
        "font": ("Noto Serif", "Liberation Serif", "Adwaita Sans"),
        "layout": ("Reader Flow", "Verse by verse"),
        "scene": ("Promise", "Promise · Night", "Dawn", "Moonrise", "Plain", "Off"),
        "theme": ("Vespers", "Linen", "Olive", "Ink", "Omarchy"),
        "turn": ("Glide", "Fade", "Instant"),
    }
    bookmarks = set()
    for ref, flag, note in src.execute("SELECT ref,bookmark,note FROM marks"):
        if not valid_ref(ref) or flag not in (0, 1) or "\0" in note:
            raise ValueError("Invalid annotation")
        if flag:
            bookmarks.add(ref)
    for key, raw in src.execute("SELECT key,value FROM settings"):
        try:
            value = json.loads(raw)
        except RecursionError as exc:
            raise ValueError("Invalid setting") from exc
        ok = True
        if key in choices:
            ok = value in choices[key] and type(value) is type(choices[key][0])
        elif key in (
            "red",
            "motion",
            "numbers",
            "headings",
            "welcomed",
            "skip_sanctuary",
        ):
            ok = type(value) is bool
        elif key in ("edition", "parallel"):
            ok = isinstance(value, str) and (
                (key == "parallel" and not value) or valid_ref(value + "|John|1|1")
            )
        elif key == "place":
            ok = (
                isinstance(value, list)
                and len(value) == 3
                and value[0] in BOOKS
                and all(type(n) is int and 1 <= n <= 999 for n in value[1:])
            )
        elif key == "read":
            ok = (
                isinstance(value, list)
                and len(value) <= 1189
                and all(
                    isinstance(k, str) and valid_ref("BSB|" + k + "|1") for k in value
                )
                and len(set(value)) == len(value)
            )
        elif key == "history":
            ok = (
                isinstance(value, list)
                and len(value) <= 40
                and all(map(valid_ref, value))
            )
        elif key.startswith("plan:"):
            ok = type(value) is int and 0 <= value <= 1189
        elif key == "viewport":
            ok = valid_view(value)
        elif key == "collections":
            ok = (
                isinstance(value, dict)
                and len({s.casefold() for s in value}) == len(value)
                and all(
                    valid_name(name)
                    and isinstance(refs, list)
                    and refs
                    and all(valid_ref(r) and r in bookmarks for r in refs)
                    and len(set(refs)) == len(refs)
                    for name, refs in value.items()
                )
            )
        if not ok:
            raise ValueError("Invalid reading preference")


class Library:
    @staticmethod
    def default_path():
        root = Path(os.environ.get("XDG_DATA_HOME", ""))
        if not root.is_absolute():
            root = Path.home() / ".local" / "share"
        return root / "selah" / "library.sqlite3"

    def __init__(self, path=None):
        default = path is None
        if default:
            path = self.default_path()
        self.path = Path(path).expanduser().absolute()
        folder = self.path.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if default:
            folder.chmod(0o700)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        self._db = sqlite3.connect(self.path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)"
        )

        self._db.execute("""CREATE TABLE IF NOT EXISTS marks (
            ref TEXT PRIMARY KEY NOT NULL, color TEXT NOT NULL,
            note TEXT NOT NULL, bookmark INTEGER NOT NULL CHECK(bookmark IN (0,1)))""")

    def lookup(self, ref):
        row = self._db.execute(
            "SELECT color,note,bookmark FROM marks WHERE ref=?", (ref,)
        ).fetchone()
        color, note, bookmark = row or ("", "", False)
        return dict(color=color, note=note, bookmark=bool(bookmark))

    def mark(self, ref, color=None, note=None, bookmark=None):
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            fields = self.lookup(ref)
            for key, value in dict(color=color, note=note, bookmark=bookmark).items():
                if value is not None:
                    fields[key] = value
            if any(fields.values()):
                self._db.execute(
                    "INSERT OR REPLACE INTO marks VALUES (:ref,:color,:note,:bookmark)",
                    dict(fields, ref=ref),
                )
            else:
                self._db.execute("DELETE FROM marks WHERE ref=?", (ref,))

            if bookmark is False:
                groups = self.collections()
                for refs in groups.values():
                    if ref in refs:
                        refs.remove(ref)
                self._store_groups(groups)

    def collections(self):
        return self.get("collections", {})

    def _store_groups(self, groups):
        groups = {name: refs for name, refs in groups.items() if refs}
        self._db.execute(
            "INSERT OR REPLACE INTO settings VALUES (?,?)",
            ("collections", json.dumps(groups)),
        )

    def collect(self, ref, name, add=True):
        name = name.strip()
        if not valid_ref(ref) or not valid_name(name):
            raise ValueError("Invalid collection")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            groups = self.collections()
            name = next(
                (key for key in groups if key.casefold() == name.casefold()), name
            )
            refs = groups.setdefault(name, [])
            if add:
                if ref not in refs:
                    refs.append(ref)
                self._db.execute(
                    "INSERT INTO marks VALUES (?, '', '', 1) ON CONFLICT(ref) DO UPDATE SET bookmark=1",
                    (ref,),
                )
            elif ref in refs:
                refs.remove(ref)
            self._store_groups(groups)

    def entries(self):
        rows = self._db.execute(
            "SELECT ref,color,note,bookmark FROM marks ORDER BY ref"
        )
        return [dict(ref=r, color=c, note=n, bookmark=bool(b)) for r, c, n, b in rows]

    def _external(self, path):
        file = Path(path).expanduser().absolute()
        if file.exists() and file.samefile(self.path):
            raise ValueError("Choose a file other than the live library")
        return file

    @contextmanager
    def _output(self, path):
        target = self._external(path)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            stage = Path(tmp.name)
        try:
            yield stage
            stage.replace(target)
        finally:
            stage.unlink(missing_ok=True)

    def backup(self, path):
        with self._output(path) as stage, closing(sqlite3.connect(stage)) as dest:
            self._db.backup(dest)

    def restore(self, path):
        uri = self._external(path).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as src, self._db:
            src.execute("PRAGMA trusted_schema=OFF")
            src.execute("BEGIN")
            if src.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Damaged backup")
            tables = src.execute("SELECT name FROM sqlite_schema WHERE type='table'")
            if {name for (name,) in tables} != {"marks", "settings"}:
                raise ValueError("Not a Selah backup")
            if src.execute("""SELECT 1 FROM settings WHERE typeof(key)!='text'
                              OR typeof(value)!='text' OR NOT json_valid(value) LIMIT 1""").fetchone():
                raise ValueError("Invalid settings in backup")
            if src.execute("""SELECT 1 FROM marks WHERE typeof(ref)!='text'
                              OR typeof(color)!='text' OR typeof(note)!='text'
                              OR bookmark NOT IN (0,1) LIMIT 1""").fetchone():
                raise ValueError("Invalid marks in backup")
            validate_settings(src)
            self._db.execute("DELETE FROM settings")
            self._db.execute("DELETE FROM marks")
            self._db.executemany(
                "INSERT INTO settings VALUES (?,?)",
                src.execute("SELECT key,value FROM settings"),
            )
            self._db.executemany(
                "INSERT INTO marks VALUES (?,?,?,?)",
                src.execute("SELECT ref,color,note,bookmark FROM marks"),
            )

    def export(self, path):
        """Write annotations only; settings and browsing history stay private."""
        with self._output(path) as stage, stage.open("w", encoding="utf-8") as out:
            out.write("# Selah library\n")
            groups = self.collections()
            for item in self.entries():
                names = [name for name, refs in groups.items() if item["ref"] in refs]
                title = item["ref"]
                parts = title.split("|")
                if len(parts) == 4:
                    version, book, chapter, verse = parts
                    title = f"{book} {chapter}:{verse} ({version})"
                out.write(f"\n## {title}\n\n")
                if names:
                    out.write("- Collections: " + ", ".join(names) + "\n")
                if item["bookmark"]:
                    out.write("- Bookmark\n")
                if item["color"]:
                    out.write(f"- Highlight: {item['color']}\n")
                if item["note"]:
                    out.write("\n" + item["note"] + "\n")

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def get(self, key, default=None):
        row = self._db.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return default if row is None else json.loads(row[0])

    def set(self, key, value):
        self.set_many({key: value})

    def set_many(self, settings):
        """Commit related reader state together, including on interrupted navigation."""
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO settings VALUES (?,?)",
                ((k, json.dumps(v, allow_nan=False)) for k, v in settings.items()),
            )
