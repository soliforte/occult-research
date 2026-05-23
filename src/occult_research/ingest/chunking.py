"""Markdown chunker that prefers heading and paragraph boundaries."""


def chunk_markdown(text: str, *, chunk_size: int = 6000, overlap: int = 400) -> list[str]:
    """Split text into chunks of approximately chunk_size characters.

    Tries to break at markdown heading boundaries (## / ###) first, falling
    back to paragraph breaks (\\n\\n), then to a hard cut. Adjacent chunks
    overlap by `overlap` characters so an entity straddling a split still has
    full context in at least one chunk.
    """
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        end = pos + chunk_size
        if end >= n:
            chunks.append(text[pos:].strip())
            break

        cut = _find_break(text, pos, end)
        chunks.append(text[pos:cut].strip())
        pos = max(cut - overlap, pos + 1)

    return [c for c in chunks if c]


def _find_break(text: str, start: int, end: int) -> int:
    """Pick the latest sensible split point in (start, end]."""
    window_start = max(start + (end - start) // 2, end - 1500)
    for marker in ("\n## ", "\n### ", "\n\n"):
        idx = text.rfind(marker, window_start, end)
        if idx > 0:
            return idx
    return end
