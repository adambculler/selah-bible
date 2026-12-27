"""OT-in-NT echo peeks: highest-voted Old Testament cross-reference per verse."""

import functools

MIN_VOTES = 40


def _dest_parts(dest):
    """First verse of a dest range -> (book, chapter, verse) or None."""
    first, _, _ = dest.partition("-")
    parts = first.split(".")
    if len(parts) != 3:
        return None
    return parts[0], int(parts[1]), int(parts[2])


@functools.lru_cache(maxsize=2048)
def best_echo(book, chapter, verse, min_votes=MIN_VOTES):
    """Highest-voted OT link for an NT verse, or None.

    Returns dict(book, chapter, verse, votes) with canonical book names.
    """
    import study
    from engine import BOOKS, OSIS

    if not study.DB.is_file() or BOOKS.index(book) < 39:
        return None
    src = f"{OSIS[BOOKS.index(book)]}.{chapter}.{verse}"
    rows = study.database().execute(
        "select dest, votes from links where src=? and votes>=? order by votes desc limit 5",
        (src, min_votes),
    ).fetchall()
    for dest, votes in rows:
        parsed = _dest_parts(dest)
        if not parsed or parsed[0] not in study.BOOK:
            continue
        target = study.BOOK[parsed[0]]
        if BOOKS.index(target) < 39:
            from studio import short

            return {
                "book": target,
                "chapter": parsed[1],
                "verse": parsed[2],
                "votes": votes,
                "label": f"{short(target).upper()} {parsed[1]}:{parsed[2]}",
            }
    return None


def format_tag(echo):
    """Whisper tag appended after a verse, e.g. '← ISA 53:5'."""
    from studio import short

    return f" ← {short(echo['book']).upper()} {echo['chapter']}:{echo['verse']}"


def peek(reader):
    """Show the same cross-reference as the inline tag, with a keyboard target."""
    from ui import button
    import words

    echo = best_echo(*reader.place) if reader.get("echoes", True) else None
    if not echo:
        return None

    def jump():
        reader.close_panel()
        reader.go(echo["book"], echo["chapter"], echo["verse"])

    panel = words.card("OT ECHO")
    panel.append(words.caption(verse_text(reader.bible, reader.ed, echo)))
    panel.append(button(echo["label"], jump, style="accent"))
    return panel


def verse_text(bible, ed, echo):
    return dict(bible.chapter(ed, echo["book"], echo["chapter"])).get(
        echo["verse"], "Not numbered here"
    )
