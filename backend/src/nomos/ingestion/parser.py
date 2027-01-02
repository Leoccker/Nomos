"""Extract the consolidated articles of each norm in a pinned Planalto page.

This parser does not infer when an amendment took effect. Struck wording is
excluded from the current-text index; the original HTML remains the evidence
for later historical-version work.
"""

from collections.abc import Collection, Iterator
from dataclasses import dataclass, field, replace
from hashlib import sha256
from html.parser import HTMLParser
import re
from unicodedata import normalize

# Planalto's own spellings: "A rt. 107", "Art 187", "Art. . 154", "Art. 1.072", "Art. 1337", "Art. 401A.", "Art. 359-M-A",
# "Art. 6o-A.", "Art. 5 7. (VETADO)", "Art. 131.O Ministro", "Art. 58.Contribuinte".
ARTICLE_RE = re.compile(r"^A ?rt\b[\s.]*(\d \d(?=\. \()|\d{1,3}(?:\.\d{3})?|\d{4})(?!\d)([º°o]?(?:-[A-Z]\b){1,2}|[A-NP-Z](?=\.))?"
                        r"\s*[º°o]?(?:[.\-]?\s+(?=\S)|\.(?=\(|[AO] |Contribuinte )|-(?=[A-Z]))", re.I)
# Struck headers are only read for the history, so they may be looser: "Art. 60.Nos dez primeiros anos" (ADCT).
STRUCK_ARTICLE_RE = re.compile(rf"{ARTICLE_RE.pattern}|^Art\. ?(\d{{1,3}})(-[A-Z])?\.(?=\w)", re.I)
# "Art. 1.620. a 1.629. (Revogado", "Art. 144. a Art. 147. (Revogado", "Art. 561. e Art. 562. (Revogado".
RANGE_RE = re.compile(r"([ae]) (?:Art\. )?(\d{1,3}(?:\.\d{3})?)\.? (?=\(Revogad)", re.I)
LEVELS = ("PARTE", "LIVRO", "TÍTULO", "SUBTÍTULO", "CAPÍTULO", "SEÇÃO", "SUBSEÇÃO")
HEADING_RE = re.compile(r"^(PARTE (?=GERAL|ESPECIAL)|LIVRO\b|(?:SUB)?T[IÍ]TULO\b|CAP[IÍ]TULO\b|SEÇÃO\b|SUBSEÇÃO\b)", re.I)
REVOKED_RE = re.compile(r"\b(?:Revogad|Suprimid)[oa]s?\b", re.I)
LABEL_RE = re.compile(r"^(A ?rt\b|§|Parágrafo\b|Pena\b|[IVXLC]+(?:\s*[-–.)]| [a-z])|[a-z]\s*\))", re.I)
# CP arts. 187 to 196: several revoked articles, each with its title, in one paragraph.
REVOKED_LIST_RE = re.compile(r"(?<! [ae]) (?=Art\.? \d+\. \(Revogad)|(?<=\)) (?=[A-Z][^()]* Art\.? \d+\. \(Revogad)")
NOTE_RE = re.compile(r"\([^()]*(?:\([^()]*\)[^()]*)*\)")
FOOTER_RE = re.compile(r"^(Brasília ?,|Rio de Janeiro, (?:em )?\d|Este texto não substitui)", re.I)


# Planalto glues emphasized words to their neighbours ("do<b>caput</b>deste"); an emphasis
# boundary between two letters is a word break, next to punctuation it is not.
EMPHASIS = {"b", "i", "em", "strong"}
# Lei 11.343 has its headings, and art. 65-A, in <h4> and <h5>.
BLOCKS = {"p", "h4", "h5"}
BOUNDARY = "\x00"


def clean(parts: list[str]) -> str:
    joined = re.sub(rf"(?<=\w){BOUNDARY}+(?=\w)", " ", "".join(parts)).replace(BOUNDARY, "")
    # Planalto writes some accents as separate characters (Lei 11.101), which neither headings nor the search match.
    return " ".join(normalize("NFC", joined).replace("\xa0", " ").split())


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
        if tag in BLOCKS:
            self._flush()  # Planalto leaves many <p> unclosed; a new one ends the previous, as in browsers.
            self.open = True
        elif tag == "br":
            self.handle_data(" ")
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
        if tag in BLOCKS:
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
    # Every paragraph of the article, struck wording included, as (whole, current): what history.py reads.
    paragraphs: tuple[tuple[str, str], ...] = field(default=(), compare=False, repr=False)


def article_ref(match: re.Match) -> str:
    return re.sub("[. ]", "", match[1]) + (f"-{match[2].lstrip('º°o-').upper()}" if match[2] else "")


def without_notes(line: str) -> str:
    """Drop "(Incluído pela Lei nº …).", "(Vigência)" and the loose "Vigência" link."""
    return re.sub(r"(?:(?:^|\s)Vigência| \.)$", "", " ".join(NOTE_RE.sub(" ", line).split()))


def is_title(line: str) -> bool:
    """A name such as "Feminicídio (Incluído pela Lei nº 14.994, de 2024)"; clauses end in ";", ":" or carry a label."""
    title = without_notes(line).rstrip('."”’')
    return not LABEL_RE.match(title) and 3 < len(title) and title[-1].isalpha() and len(title.split()) <= 20


def parse_page(raw: bytes, manifest: dict) -> dict[str, list[Article]]:
    """A page may hold several norms (CF and ADCT).

    `starts_after` is the paragraph just before a norm's body; `ends_before`, the first one of an annex.
    `wrapped_headings` tells that names in capitals may go on in the next paragraph (CPP).
    `quoted_articles` are struck articles of another law, in the middle of an article of this one (Lei 5.478, art. 19).
    """
    if manifest.get("kind") == "sumulas":
        return parse_sumulas(raw, manifest)
    parser = Paragraphs()
    parser.feed(raw.decode(manifest["encoding"]))
    sections: dict[str, list[Article]] = {}
    end = len(parser.paragraphs)

    def position(key: str, marker: str) -> int:
        found = [index for index, (whole, _) in enumerate(parser.paragraphs) if whole == marker]
        if len(found) != 1:
            raise ValueError(f"{key.upper()}: expected exactly one heading “{marker}”, found {len(found)}")
        return found[0]

    for key, spec in reversed(manifest["norms"].items()):
        boundary = -1
        if marker := spec.get("starts_after"):
            boundary = position(key, marker)
        if marker := spec.get("ends_before"):
            end = position(key, marker)
        sections[key] = parse_section(parser.paragraphs[boundary + 1:end], spec["norm_urn"], spec["title"],
                                      wrapped_headings=spec.get("wrapped_headings", False),
                                      quoted_articles=spec.get("quoted_articles", ()))
        end = boundary
    return {key: sections[key] for key in manifest["norms"]}


# "Súmula Vinculante 9 (cancelada)".
SUMULA_RE = re.compile(r"Súmula(?: Vinculante)? (\d+)(?: \((\w+)\))?")


def parse_sumulas(raw: bytes, manifest: dict) -> dict[str, list[Article]]:
    """Each title opens a súmula. A cancelled one keeps its wording, so its text starts with the title that says so."""
    parser = Paragraphs()
    parser.feed(raw.decode(manifest["encoding"]))
    (key, spec), = manifest["norms"].items()
    found: list[tuple[str, str | None, list[str]]] = []
    for line, _ in parser.paragraphs:
        if title := SUMULA_RE.fullmatch(line):
            if title[2] not in (None, "cancelada", "superada", "revogada"):
                raise ValueError(f"Situação desconhecida: {line}")
            found.append((title[1], title[2], [line] if title[2] else []))
        elif found and not re.match(r"s[úu]mula\b", line, re.I):  # a mistyped title would join the text above it
            found[-1][2].append(line)
        else:
            raise ValueError(f"Título de súmula não reconhecido: {line[:120]}")
    articles = []
    for ref, status, lines in found:
        if len(lines) == (1 if status else 0):
            raise ValueError(f"Súmula sem enunciado: {ref}")
        body = "\n".join(lines)
        if "está pendente de publicação" in body:  # approved but never published (SV 30): there is no wording yet
            continue
        articles.append(Article(ref=ref, urn=f"{spec['norm_urn']};{ref}", heading_path=spec["title"], text=body,
                                content_sha256=sha256(body.encode("utf-8")).hexdigest(),
                                source_status="revogado" if status else "texto_consolidado"))
    return {key: articles}


def split_revoked(paragraphs: list[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    for whole, current in paragraphs:
        if whole == current:
            yield from ((part, part) for part in REVOKED_LIST_RE.split(whole))
        else:
            yield whole, current


def parse_section(paragraphs: list[tuple[str, str]], urn: str, root_name: str, *,
                  wrapped_headings: bool = False, quoted_articles: Collection[str] = ()) -> list[Article]:
    headings: dict[str, str] = {}
    selected: dict[str, tuple[int, Article]] = {}
    refs: list[str] = []
    path = root_name
    status = "vigente"
    rank = 0
    lines: list[str] = []
    everything: dict[str, list[tuple[str, str]]] = {}
    within: list[str] = []  # the articles a paragraph belongs to, until a heading, struck or not

    def publish() -> None:
        body = "\n".join(line for line in lines if line).strip()
        if not body:
            return
        for ref in refs:
            article = Article(
                ref=ref,
                urn=f"{urn}!art{ref.lower().replace('-', '')}",
                heading_path=path,
                text=body,
                content_sha256=sha256(body.encode("utf-8")).hexdigest(),
                source_status=status,
            )
            previous = selected.get(ref)
            if previous is None or rank > previous[0]:
                selected[ref] = (rank, article)

    unnamed: str | None = None
    wrapped: str | None = None

    for whole, current in split_revoked(paragraphs):
        if FOOTER_RE.match(whole):
            break
        if HEADING_RE.match(whole):
            within = []
        if HEADING_RE.match(current):
            publish()
            refs, lines = [], []
            # "PARTE GERAL TÍTULO I DA APLICAÇÃO DA LEI PENAL" is two headings in one paragraph.
            for title in re.split(r"(?<=^PARTE GERAL) (?=TÍTULO)", current):
                level = HEADING_RE.match(title)[1].strip().upper().replace("TITULO", "TÍTULO").replace("CAPITULO", "CAPÍTULO")
                for lower in LEVELS[LEVELS.index(level):]:
                    headings.pop(lower, None)
                headings[level] = without_notes(title)
            # "TÍTULO I" alone: the next paragraph is its name.
            unnamed = level if level != "PARTE" and len(headings[level].split()) == 2 else None
            wrapped = None
            continue

        header = ARTICLE_RE.match(whole)
        if header and article_ref(header) not in quoted_articles:
            unnamed = wrapped = None
            # "Juiz das Garantias" may have its "(Incluído pela Lei nº 13.964, de 2019)" in the next paragraph.
            note = [lines.pop()] if len(lines) > 1 and not without_notes(lines[-1]) and is_title(lines[-2]) else []
            rubric = [lines.pop(), *note] if lines and lines[-1][:1].isupper() and is_title(lines[-1]) else []
            if note and not rubric:
                lines += note
            publish()
            refs = [article_ref(header)]
            if span := RANGE_RE.match(whole[header.end():]):
                start, end = int(refs[0]), int(span[2].replace(".", ""))
                refs = [str(number) for number in (range(start, end + 1) if span[1].lower() == "a" else (start, end))]
            within = refs
            path = " › ".join([root_name, *(headings[level] for level in LEVELS if level in headings)])
            in_force = ARTICLE_RE.match(current)
            rest = without_notes(current[in_force.end():]).strip(" .:") if in_force else ""
            revoked = REVOKED_RE.search(current) and (not in_force or rest in ("", "Parágrafo único") or RANGE_RE.match(current[in_force.end():]))
            status = "revogado" if revoked else "texto_consolidado" if in_force else "historico"
            # A revoked article may come back: Lei 8.213, art. 122, is on the page twice, revoked and then in force.
            rank = 2 if revoked else 3 if in_force else 0
            lines = [*rubric, current]
        elif wrapped_headings and (unnamed or wrapped) and without_notes(current).isupper():
            # "DO PROCESSO E DO JULGAMENTO DOS CRIMES" / "CONTRA A PROPRIEDADE IMATERIAL": one name in two paragraphs.
            wrapped, unnamed = unnamed or wrapped, None
            headings[wrapped] += f" {without_notes(current)}"
        elif current and unnamed and is_title(current):
            headings[unnamed] += f" {without_notes(current).rstrip('”’')}"
            unnamed = None
        elif current:
            wrapped = None
            # Outside an article only a rubric matters: it belongs to the next one.
            lines.append(current)
        if not header and not re.search(r"\w", current) and (old := STRUCK_ARTICLE_RE.match(whole)):
            within = [old[3] + (old[4] or "").upper()]
        for ref in within:
            everything.setdefault(ref, []).append((whole, current))
    publish()

    return [replace(selected[ref][1], paragraphs=tuple(everything[ref])) for ref in sorted(selected, key=lambda value: (int(value.split("-")[0]), value))]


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
        # Revoked long ago and not even mentioned on the page (CPP arts. 194 and 611), as confirmed by a person.
        expected -= set(expected_norm.get("omitted_articles", ())) - set(refs)
        if len(refs) != len(set(refs)) or set(refs) != expected or len(refs) != expected_norm["expected_article_count"]:
            raise ValueError(f"{key} article manifest differs: missing={sorted(expected - set(refs))}, unexpected={sorted(set(refs) - expected)}")
        revoked = {article.ref for article in articles if article.source_status == "revogado"}
        if revoked != set(expected_norm["revoked_articles"]):
            raise ValueError(f"{key} revoked article manifest differs")
        if any(article.source_status not in {"texto_consolidado", "revogado"} for article in articles):
            raise ValueError(f"{key} contains an article without a current source status")
    return parsed
