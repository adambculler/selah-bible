"""Root projection: chapter-level Strong's occurrence counts for [4:SKY]."""

import functools

import words


@functools.lru_cache(maxsize=128)
def projection(code):
    """Map (book, chapter) -> occurrence count for a Strong's code."""
    from engine import BOOKS

    if not code or not code[0] in "GH":
        return {}
    out = {}
    for ref, n in words.connection().execute(
        "select ref, count(*) from tokens where code=? group by ref", (code,)
    ):
        book, _, loc = ref.rpartition(" ")
        try:
            out[(book, int(loc.split(":", 1)[0]))] = (
                out.get((book, int(loc.split(":", 1)[0])), 0) + n
            )
        except ValueError:
            continue
    return out


def totals(code):
    """(total occurrences, number of books touched) for a code."""
    from engine import BOOKS

    data = projection(code)
    return sum(data.values()), len({b for b, _ in data})


def projection_card(reader, code, total, verses):
    from ui import button

    def project():
        reader.close_panel()
        reader.switch(4, projection=projection(code), projection_code=code)

    panel = words.card("ROOT PROJECTION")
    panel.append(words.caption(f"{total:,} occurrences  ·  {verses:,} verses", "hud"))
    panel.append(words.caption(words.spark(code), "hud"))
    if code[0] in "GH":
        panel.append(button("[P] Project on Sky", project, style="accent"))
    return panel


@functools.lru_cache(maxsize=128)
def telemetry(code):
    """Crisp top-bar line for Root Projection Mode, e.g. G25 · ἀγαπάω ..."""
    from studio import short

    try:
        info = words.definition(code)
    except Exception:
        info = {}
    name = info.get("lemma") or code
    translit = info.get("translit", "")
    total, books = totals(code)
    gloss = f" ({translit})" if translit else ""
    return (
        f"ROOT SKY // {code} · {name}{gloss} · {total:,}× "
        f"across {books} {'book' if books == 1 else 'books'} · [ESC CLEAR]"
    )
