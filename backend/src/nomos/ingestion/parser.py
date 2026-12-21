"""Extract the consolidated articles of each norm in a pinned Planalto page.

This parser does not infer when an amendment took effect. Struck wording is
excluded from the current-text index; the original HTML remains the evidence
for later historical-version work.
"""

from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import re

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
        self.open = False
        self.all_parts: list[str] = []
        self.current_parts: list[str] = []
        self.paragraphs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        crossed = tag in {"strike", "s", "del"} or "line-through" in (attributes.get("style") or "").lower()
        self.tags.append((tag, crossed))
        if tag == "p":
            self._flush()  # Planalto leaves many <p> unclosed; a new one ends the previous, as in browsers.
            self.open = True
        elif tag in EMPHASIS:
            self._boundary()

    def handle_data(self, data: str) -> None:
        if self.open:
            self.all_parts.append(data)
            # Planalto underlines ordinals with <s> ("§ 1<s>º</s>"): a lone ordinal sign is never struck wording.
            if data.strip() in {"º", "°"} or not any(crossed for _, crossed in self.tags):
                self.current_parts.append(data)

    def _boundary(self) -> None:
        if self.open:
            self.all_parts.append(BOUNDARY)
            self.current_parts.append(BOUNDARY)

    def _flush(self) -> None:
        whole = clean(self.all_parts)
        if whole:
            self.paragraphs.append((whole, clean(self.current_parts)))
        self.open = False
        self.all_parts = []
        self.current_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag in EMPHASIS:
            self._boundary()
        if tag == "p":
            self._flush()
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


def parse_page(raw: bytes, manifest: dict) -> dict[str, list[Article]]:
    """A page may hold several norms (CF and ADCT); `starts_after` is the heading that opens the later ones."""
    parser = Paragraphs()
    parser.feed(raw.decode(manifest["encoding"]))
    sections: dict[str, list[Article]] = {}
    end = len(parser.paragraphs)
    for key, spec in reversed(manifest["norms"].items()):
        boundary = -1
        if marker := spec.get("starts_after"):
            found = [index for index, (whole, _) in enumerate(parser.paragraphs) if whole == marker]
            if len(found) != 1:
                raise ValueError(f"Expected exactly one {key.upper()} body heading")
            boundary = found[0]
        sections[key] = parse_section(parser.paragraphs[boundary + 1:end], spec["norm_urn"], spec["title"])
        end = boundary
    return {key: sections[key] for key in manifest["norms"]}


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


def validate(raw: bytes, manifest: dict) -> dict[str, list[Article]]:
    digest = sha256(raw).hexdigest()
    if digest != manifest["source_sha256"]:
        raise ValueError(f"Snapshot SHA-256 differs from manifest: {digest}")
    decoded = raw.decode(manifest["encoding"])
    for marker in manifest["required_text"]:
        if marker not in decoded:
            raise ValueError(f"Snapshot lacks required marker: {marker}")
    parsed = parse_page(raw, manifest)
    for key, articles in parsed.items():
        expected_norm = manifest["norms"][key]
        refs = [article.ref for article in articles]
        first, last = expected_norm["base_article_range"]
        expected = {str(number) for number in range(first, last + 1)}
        expected.update(expected_norm["suffixed_articles"])
        if len(refs) != len(set(refs)) or set(refs) != expected or len(refs) != expected_norm["expected_article_count"]:
            raise ValueError(f"{key} article manifest differs: missing={sorted(expected - set(refs))}, unexpected={sorted(set(refs) - expected)}")
        revoked = {article.ref for article in articles if article.source_status == "revogado"}
        if revoked != set(expected_norm["revoked_articles"]):
            raise ValueError(f"{key} revoked article manifest differs")
        if any(article.source_status not in {"texto_consolidado", "revogado"} for article in articles):
            raise ValueError(f"{key} contains an article without a current source status")
    return parsed
