"""Parse the pinned Planalto CDC snapshot into article-level records."""

from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import re

NORM_URN = "urn:lex:br:federal:lei:1990-09-11;8078"
ARTICLE_RE = re.compile(
    r"^Art\.\s*(\d{1,3})(?:-([A-Z]))?\s*[º°o]?[.\-]?\s+(?=\S)",
    re.IGNORECASE,
)
HEADING_RE = re.compile(r"^(TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO)\b", re.IGNORECASE)
FOOTER_RE = re.compile(r"^(Brasília,|Este texto não substitui)", re.IGNORECASE)


class Paragraphs(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.parts: list[str] = []
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p":
            self.depth += 1
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self.depth:
            self.depth -= 1
            paragraph = " ".join("".join(self.parts).replace("\xa0", " ").split())
            if paragraph:
                self.paragraphs.append(paragraph)


@dataclass(frozen=True)
class Article:
    ref: str
    urn: str
    heading_path: str
    text: str
    content_sha256: str


def parse_cdc(raw: bytes) -> list[Article]:
    parser = Paragraphs()
    parser.feed(raw.decode("cp1252"))

    headings: dict[str, str] = {}
    articles: list[Article] = []
    current_ref: str | None = None
    current_path = ""
    lines: list[str] = []

    def publish() -> None:
        if current_ref is None:
            return
        body = "\n".join(lines)
        articles.append(
            Article(
                ref=current_ref,
                urn=f"{NORM_URN}!art{current_ref.lower().replace('-', '')}",
                heading_path=current_path,
                text=body,
                content_sha256=sha256(body.encode("utf-8")).hexdigest(),
            )
        )

    for paragraph in parser.paragraphs:
        if FOOTER_RE.match(paragraph):
            publish()
            break

        heading = HEADING_RE.match(paragraph)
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
            headings[level] = paragraph
            continue

        match = ARTICLE_RE.match(paragraph)
        if match:
            publish()
            current_ref = match.group(1) + (f"-{match.group(2).upper()}" if match.group(2) else "")
            current_path = " › ".join(
                headings[level] for level in ("TÍTULO", "CAPÍTULO", "SEÇÃO", "SUBSEÇÃO") if level in headings
            )
            lines = [paragraph]
        elif current_ref is not None:
            lines.append(paragraph)
    else:
        publish()

    return articles

