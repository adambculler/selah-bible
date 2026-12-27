"""Exercise real GTK frames and local lookups, without touching personal data."""

from time import perf_counter

start = perf_counter()
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
from cli import present
import tempfile, resource, statistics, sys
from pathlib import Path


def report(name, x):
    if x:
        print(
            name,
            len(x),
            "median/p95/max ms:",
            *[
                round(v, 2)
                for v in (
                    statistics.median(x),
                    sorted(x)[int(0.95 * (len(x) - 1))],
                    max(x),
                )
            ],
        )


with tempfile.TemporaryDirectory() as tmp:
    app = Gtk.Application(application_id="org.selah.Measure")
    app.register(None)
    window = present(app, Gtk, str(Path(tmp) / "lib.db"))
    loop = GLib.MainLoop()
    clock = window.get_frame_clock()
    frames = []
    ready = []
    active = []
    errors = []

    def failed(*info):
        errors.append(info[0].__name__)
        sys.__excepthook__(*info)

    sys.excepthook = failed

    def frame(clock):
        frames.append(perf_counter())
        if not ready and hasattr(app, "reader"):
            ready.append(frames[-1])
        if ready and app.reader.intro_timer:
            active.append(frames[-1])

    clock.connect("after-paint", frame)

    def run(ms):
        GLib.timeout_add(ms, loop.quit)
        loop.run()

    run(4550)
    r = app.reader
    print("First reader-backed paint ms:", round((ready[0] - start) * 1000, 2))
    r.close_panel()
    print(
        "Process code start to first GTK paint ms:",
        round((frames[0] - start) * 1000, 2),
    )
    report("Opening frame gaps", [(b - a) * 1000 for a, b in zip(frames, frames[1:])])

    def animation(label):
        gaps = [(b - a) * 1000 for a, b in zip(active, active[1:])]
        report(label, gaps)
        if gaps:
            print(
                "Gaps >=16.7 ms:",
                sum(g >= 16.7 for g in gaps),
                "of",
                len(gaps),
                "fps:",
                round(1000 / statistics.mean(gaps), 2),
            )
        active.clear()

    animation("Active opening")
    r.ambient()
    run(5500)
    animation("Ambient Promise")
    r.skip_intro()
    for ed in r.bible.editions:
        times = []
        for _ in range(6):
            for term in (
                "love",
                "light",
                "God",
                "Bethlehem",
                "the earth",
                "Zebedee",
                "zzzzzzz",
            ):
                t = perf_counter()
                hits = r.bible.search(ed, term, limit=24)
                times.append((perf_counter() - t) * 1000)
                if term in ("love", "God"):
                    assert hits
        report(ed + " search", times)
    turns = []
    anim = []
    for step in (1, 1, -1, -1):
        frames.clear()
        t = perf_counter()
        r.turn(step)
        run(300)
        turns.append((frames[0] - t) * 1000)
        anim.extend((b - a) * 1000 for a, b in zip(frames, frames[1:]) if b - t < 0.2)
    report("Turn to first paint", turns)
    report("Turn frame gaps", anim)
    print(
        "Peak RSS MiB",
        round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
    )
    r.window.destroy()
    sys.excepthook = sys.__excepthook__
    if errors:
        raise RuntimeError(errors)
