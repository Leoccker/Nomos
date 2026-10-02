"""Extract the consolidated CF/1988 and ADCT from a pinned Planalto page.

This parser does not infer when an amendment took effect. Struck wording is
excluded from the current-text index; the original HTML remains the evidence
for later historical-version work.
"""

from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import re

CF_URN = "urn:lex:br:federal:constituicao:1988-10-05;1988"
ADCT_URN = "urn:nomos:br:federal:adct:1988"
ADCT_MARKER = "ATO DAS DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS"
ARTICLE_RE = re.compile(r"^Art\.\s*(\d{1,3})(?:-([A-Z]))?\s*[º°o]?[.\-]?\s+(?=\S)", re.I)
HEADING_RE = re.compile(r"^(TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO)\b", re.I)
REVOKED_RE = re.compile(r"\bRevogad[oa]s?\b", re.I)
FOOTER_RE = re.compile(r"^(Brasília,|Este texto não substitui)", re.I)


# Planalto glues emphasized words to their neighbours ("do<b>caput</b>deste"); an emphasis
# boundary between two letters is a word break, next to punctuation it is not.
EMPHASIS = {"b", "i", "em", "strong"}
BOUNDARY = "\x00"


def clean(parts: list[str]) -> str:
    joined = re.sub(rf"(?<=\w){BOUNDARY}+(?=\w)", " ", "".join(parts)).replace(BOUNDARY, "")
    return " ".join(joined.replace("\xa0", " ").split())


class Paragraphs(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, bool]] = []
        self.depth = 0
        self.all_parts: list[str] = []
        self.current_parts: list[str] = []
        self.paragraphs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        crossed = tag in {"strike", "s", "del"} or "line-through" in (attributes.get("style") or "").lower()
        self.tags.append((tag, crossed))
        if tag == "p":
            self.depth += 1
            self.all_parts = []
            self.current_parts = []
        elif tag in EMPHASIS:
            self._boundary()

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.all_parts.append(data)
            if not any(crossed for _, crossed in self.tags):
                self.current_parts.append(data)

    def _boundary(self) -> None:
        if self.depth:
            self.all_parts.append(BOUNDARY)
            self.current_parts.append(BOUNDARY)

    def handle_endtag(self, tag: str) -> None:
        if tag in EMPHASIS:
            self._boundary()
        if tag == "p" and self.depth:
            self.depth -= 1
            whole = clean(self.all_parts)
            if whole:
                self.paragraphs.append((whole, clean(self.current_parts)))
        for index in range(len(self.tags) - 1, -1, -1):
            if self.tags[index][0] == tag:
                del self.tags[index:]
                break


@dataclass(frozen=True)
class Article:
    ref: str
    urn: str
    heading_path: str
    text: str
    content_sha256: str
    source_status: str


def parse_constitution(raw: bytes) -> dict[str, list[Article]]:
    parser = Paragraphs()
    parser.feed(raw.decode("cp1252"))
    boundaries = [index for index, (whole, _) in enumerate(parser.paragraphs) if whole == ADCT_MARKER]
    if len(boundaries) != 1:
        raise ValueError("Expected exactly one ADCT body heading")
    boundary = boundaries[0]
    return {
        "cf": parse_section(parser.paragraphs[:boundary], CF_URN, "Constituição Federal"),
        "adct": parse_section(parser.paragraphs[boundary + 1:], ADCT_URN, "ADCT"),
    }


def parse_section(paragraphs: list[tuple[str, str]], urn: str, root_name: str) -> list[Article]:
    headings: dict[str, str] = {}
    selected: dict[str, tuple[int, Article]] = {}
    current_ref: str | None = None
    current_path = root_name
    current_status = "vigente"
    rank = 0
    lines: list[str] = []

    def publish() -> None:
        if current_ref is None:
            return
        body = "\n".join(line for line in lines if line).strip()
        if not body:
            return
        article = Article(
            ref=current_ref,
            urn=f"{urn}!art{current_ref.lower().replace('-', '')}",
            heading_path=current_path,
            text=body,
            content_sha256=sha256(body.encode("utf-8")).hexdigest(),
            source_status=current_status,
        )
        previous = selected.get(current_ref)
        if previous is None or rank > previous[0]:
            selected[current_ref] = (rank, article)

    for whole, current in paragraphs:
        if FOOTER_RE.match(whole):
            publish()
            break
        heading = HEADING_RE.match(current)
        if heading:
            publish()
            current_ref = None
            lines = []
            level = heading.group(1).upper()
            if level == "TÍTULO":
                headings.clear()
            elif level == "CAPÍTULO":
                headings.pop("SEÇÃO", None)
                headings.pop("SUBSEÇÃO", None)
            elif level == "SEÇÃO":
                headings.pop("SUBSEÇÃO", None)
            headings[level] = current
            continue

        old_header = ARTICLE_RE.match(whole)
        new_header = ARTICLE_RE.match(current)
        if old_header:
            publish()
            current_ref = old_header.group(1) + (f"-{old_header.group(2).upper()}" if old_header.group(2) else "")
            current_path = " › ".join([root_name, *(headings[level] for level in ("TÍTULO", "CAPÍTULO", "SEÇÃO", "SUBSEÇÃO") if level in headings)])
            current_status = "texto_consolidado" if new_header else "revogado" if REVOKED_RE.search(current) else "historico"
            rank = 3 if new_header else 2 if current_status == "revogado" else 0
            lines = [current]
        elif current_ref is not None and current:
            lines.append(current)
    else:
        publish()

    return [selected[ref][1] for ref in sorted(selected, key=lambda value: (int(value.split("-")[0]), value))]
