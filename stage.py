"""Private, unprivileged staging. Never packages the user's data directory."""

from pathlib import Path
import sys, hashlib, json, shutil, tempfile, tarfile

ROOT = Path(__file__).resolve().parent
FILES = "selah.py ui.py theme.py motion.py omnibar.py lens.py ascii_engine.py hardware.py studio.py links_viz.py reading.py cartography.py delights.py cli.py art.py engine.py library.py study.py guides.py typeset.py words.py atlas.py packs.py reference.py plate_renderer.py selah.svg README.md RESOURCES.md GUIDE.md sources.json data/art.db data/scripture.db data/layout.db data/speech.db".split()
FILES.extend(['roots.py', 'threads.py', 'echoes.py', 'bookart.py', 'LICENSE'])
EXTRAS = [
    "studies/" + s
    for s in (
        "study.db",
        "words.db",
        "atlas.json",
        "geography.json",
        "reference.db",
        "greek-pron.json",
    )
] + ["packs/" + s + ".db" for s in ("ASV", "DBY", "MSB", "WBS", "GNV", "YLT")]


def hashfile(f):
    with f.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    items = {}
    for f in sorted(root.rglob("*")):
        if f.is_symlink():
            raise ValueError("Unexpected link")
        if f.is_file() and f != root / "manifest.json":
            items[f.relative_to(root).as_posix()] = hashfile(f)
    return items


def build(dest, full=False):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    for rel in FILES + (EXTRAS if full else []):
        src = ROOT / rel
        if src.resolve() != src or not src.is_file():
            raise ValueError(rel)
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest / rel)
    shutil.copyfile(
        ROOT / "org.selah.Reader.desktop", dest / "org.selah.Reader.desktop"
    )
    (dest / "selah").write_text(
        '#!/bin/sh\nexec /usr/bin/python3 -B "$(dirname "$(readlink -f "$0")")/cli.py" "$@"\n'
    )
    (dest / "selah").chmod(0o755)
    (dest / "manifest.json").write_text(
        json.dumps(inventory(dest), indent=2, sort_keys=True) + "\n"
    )
    verify(dest)
    return dest


def verify(root):
    if root.is_symlink() or not (root / "manifest.json").is_file():
        raise ValueError("Missing manifest")
    current = inventory(root)
    allowed = set(FILES + ["selah", "org.selah.Reader.desktop"])
    if set(current) not in (allowed, allowed | set(EXTRAS)) or current != json.loads(
        (root / "manifest.json").read_text()
    ):
        raise ValueError("Incomplete or changed candidate")


def install(bundle, target):
    verify(bundle)
    target.mkdir(exist_ok=True, parents=True)
    current = target / "current"
    previous = target / "previous"
    if previous.exists():
        raise ValueError("Preserve the previous version before upgrading again")
    if current.exists():
        verify(current)
    with tempfile.TemporaryDirectory(dir=target) as work:
        temp = Path(work) / "new"
        shutil.copytree(bundle, temp)
        verify(temp)
        if current.exists():
            current.rename(previous)
        try:
            temp.rename(current)
        except OSError:
            if previous.exists():
                previous.rename(current)
            raise


def rollback(target):
    old = target / "previous"
    new = target / "current"
    verify(old)
    verify(new)
    with tempfile.TemporaryDirectory(dir=target) as work:
        other = Path(work) / "other"
        new.rename(other)
        try:
            old.rename(new)
        except OSError:
            other.rename(new)
            raise
        other.rename(old)


def uninstall(target):
    for folder in ("current", "previous"):
        path = target / folder
        if path.exists():
            verify(path)
            for rel in list(inventory(path)) + ["manifest.json"]:
                (path / rel).unlink()
            for d in ("data", "packs", "studies"):
                if (path / d).is_dir() and not any((path / d).iterdir()):
                    (path / d).rmdir()
            path.rmdir()


def archive(folder):
    out = folder.with_suffix(".tar.xz")
    with tarfile.open(out, "x:xz", preset=2) as tar:
        for f in sorted(folder.rglob("*")):
            if not f.is_file():
                continue
            info = tar.gettarinfo(str(f), "selah/" + f.relative_to(folder).as_posix())
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = ""
            info.mode = 0o755 if f.name == "selah" else 0o644
            with f.open("rb") as file:
                tar.addfile(info, file)
    print(out.name, out.stat().st_size, hashfile(out))


def source(dest):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    tests = (
        "art art_plates bookart context engine experience features guides library "
        "liturgy modes_polish passage polish reader resources soak stage studio_polish "
        "study themes_polish typeset ultimate"
    ).split()
    for rel in (
        [f for f in FILES if not f.startswith("data/")]
        + ["stage.py", "measure.py", "build_geography.py", "compile_art.py",
           "org.selah.Reader.desktop"]
        + ["test_" + s + ".py" for s in tests]
    ):
        f = ROOT / rel
        if f.resolve() != f or not f.is_file():
            raise ValueError(rel)
        shutil.copyfile(f, dest / rel)
    (dest / "manifest.json").write_text(
        json.dumps(inventory(dest), indent=2, sort_keys=True) + "\n"
    )
    return dest


if __name__ == "__main__":
    target = Path(sys.argv[1])
    archive(source(target / "source"))
    archive(build(target / "core"))
    archive(build(target / "full", True))
