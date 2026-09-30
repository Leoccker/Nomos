"""Legal paragraph boundaries first; sentences only for oversized paragraphs."""

import re

CHUNKER_VERSION = "legal-paragraph-220-words-v2"
WORD_LIMIT = 220


def _words(text: str) -> int:
    return len(text.split())


def _split_long(paragraph: str) -> list[str]:
    if _words(paragraph) <= WORD_LIMIT:
        return [paragraph]
    sentences = re.split(r"(?<=[.!?;])\s+", paragraph)
    pieces: list[str] = []
    current: list[str] = []
    for sentence in sentences:
        if _words(sentence) > WORD_LIMIT:
            if current:
                pieces.append(" ".join(current))
                current = []
            words = sentence.split()
            pieces.extend(" ".join(words[start:start + WORD_LIMIT])
                          for start in range(0, len(words), WORD_LIMIT))
        elif _words(" ".join(current + [sentence])) > WORD_LIMIT:
            pieces.append(" ".join(current))
            current = [sentence]
        else:
            current.append(sentence)
    if current:
        pieces.append(" ".join(current))
    return pieces


def split_text(value: str, header: str = "") -> list[str]:
    paragraphs = [line.strip() for line in value.splitlines() if line.strip()]
    if not paragraphs:
        return []
    budget = WORD_LIMIT - _words(header)
    if budget < 100:
        raise ValueError("Header exceeds chunk budget")
    pieces: list[str] = []
    for paragraph in paragraphs:
        pieces.extend(_split_long(paragraph))
    groups: list[list[str]] = []
    current: list[str] = []
    for piece in pieces:
        if current and _words(" ".join(current + [piece])) > budget:
            groups.append(current)
            current = []
        current.append(piece)
    if current:
        groups.append(current)
    return [(header + "\n" if header else "") + "\n".join(group) for group in groups]
