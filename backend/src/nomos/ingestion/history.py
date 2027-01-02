"""Rebuild the wordings an article had over time, from the struck text Planalto keeps and the amendment dates.

An epoch is a period in which the whole article read the same. Whatever the page does not settle (a wording that
is missing, an undated revocation, an amendment in force by stages) makes the period "sem_vigencia": it is known
to exist, never quoted. The current text is always the one the parser publishes.
"""

from dataclasses import dataclass, field, replace
from datetime import date
from itertools import chain
import json
from pathlib import Path
import re

from nomos.ingestion.parser import NOTE_RE, STRUCK_ARTICLE_RE, Article, without_notes

CHANGE_RE = re.compile(r"inclu[ií]|acresc|reda[çc][ãa]o dada|numerad|transformad|revogad|suprimid", re.I)
MOVED_RE = re.compile(r"numerad|transformad|inclu[ií]do em §", re.I)
INCLUDED_RE = re.compile(r"inclu|acresc", re.I)
GONE_RE = re.compile(r"revogad|suprimid", re.I)
REMARK_RE = re.compile(r"\(\s*(?:vide|vig)", re.I)
# "Emenda Constitucional nº 28, de 25/05/2000", "Emenda Constituição Constitucional nº 45, de 2004",
# "Emenda Constitucional de Revisão nº 3, de 1994".
AMENDMENT_RE = re.compile(r"Emenda\s+(?:Constitui[çc][ãa]o\s+)?Constitui?cional(\s+de\s+Revis[ãa]o)?\s+n[º°o.]*\s*(\d+)"
                          r"\s*,?\s*(?:de)?\s*(?:\d{1,2}[./]\d{1,2}[./])?(\d{4}|\d{2}\b)", re.I)
PARAGRAPH_RE = re.compile(r"^(?:§\s*(\d+)\s*\.?\s*[º°o]?(-[A-Z]\b)?|Par[áa]grafo [úu]nico)", re.I)
ITEM_RE = re.compile(r"^([IVXLC]+)(?:-?([A-Z])(?=\s*[-–.]|\s[a-z]))?\s*(?:[-–.)]|(?=\s[a-z(]))")
LETTER_RE = re.compile(r"^([a-z]{1,2})\s*\)")
# What is left of a line that was struck except for its label or its final period.
LEFTOVER_RE = re.compile(r"(?:(?:§\s*\d+\s*[º°o]?|[IVXLC]+|[A-Za-z])?[\s.,;:)–-]+)*(?:§\s*\d+\s*[º°o]?|[IVXLC]+|[A-Za-z])?")
LABEL_RE = re.compile(r"^(?:Art\.?\s*[\d.]+\s*[º°o]?(?:-[A-Z])?|§\s*\d+\s*\.?\s*[º°o]?(?:-[A-Z])?|Par[áa]grafo [úu]nico"
                      r"|[IVXLC]+(?:-[A-Z])?(?!\w)|[a-z]\s*\))", re.I)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}

Path_ = tuple[str, ...]


@dataclass(frozen=True)
class Epoch:
    valid_from: date
    valid_to: date | None  # first day it no longer applies; None: today's text
    text: str  # empty when sem_vigencia
    legal_status: str  # vigente | revogado | sem_vigencia
    fonte_alteracao: str | None  # "EC 28/2000"; None: the original wording


@dataclass
class Wording:
    path: Path_
    text: str
    struck: bool
    start: date | None = None
    end: date | None = None
    included: bool = False  # its note says it was new then, so nothing is missing before it
    moved: bool = False
    gone: bool = False  # "§ 6º (Revogado)": says that there is no provision
    leftover: str = ""  # what the page still shows after the provision ended
    sources: list[tuple[date, str]] = field(default_factory=list)
    parent: "Wording | None" = None


def load_amendments(data: Path, stem: str) -> dict | None:
    """Dates of the amendments of a page, checked by a person; a law without this file has no history."""
    path = data / "amendments" / f"{stem}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _amendment(note: str, table: dict) -> str | None:
    found = AMENDMENT_RE.search(note)
    if not found:
        return None
    name = f"{'ECR' if found[1] else 'EC'} {int(found[2])}"
    if name not in table:
        raise ValueError(f"{name}, de {found[3]}, não está no arquivo de emendas")
    if not table[name]["signed_on"][:4].endswith(found[3]):
        raise ValueError(f"{name}: a página diz {found[3]}")
    return name


def _path(line: str, previous: Path_) -> Path_ | None:
    """Where a line sits: caput, § 1º, its item I, its letter a. None when the line has no label.

    A "Parágrafo único" is § 1º: that is what it becomes when an amendment adds others.
    """
    if STRUCK_ARTICLE_RE.match(line):
        return ("caput",)
    if found := PARAGRAPH_RE.match(line):
        return ("§" + (found[1] or "1") + (found[2] or "").strip("-"),)
    if found := ITEM_RE.match(line):
        return (previous[0], found[1] + (f"-{found[2]}" if found[2] else ""))
    if found := LETTER_RE.match(line):
        return (*(previous[:2] if len(previous) > 1 else (previous[0], "")), found[1])
    return None


def _order(path: Path_) -> tuple:
    """The order of the law, which the page breaks when it lists old wordings after the new ones."""
    def position(label: str) -> tuple[int, str]:
        if label.startswith("§"):
            number = re.match(r"\d+", label[1:])[0]
            return int(number), label[1 + len(number):]
        roman, _, suffix = label.partition("-")
        if re.fullmatch("[IVXLC]+", roman):
            values = [ROMAN[char] for char in roman]
            return sum(-value if value < max(values[index:]) else value for index, value in enumerate(values)), suffix
        return 0, label
    return tuple(map(position, path))


def _without_later_notes(line: str) -> str:
    """The line as it read, without what was written on it after it was replaced."""
    return " ".join(NOTE_RE.sub(lambda note: " " if GONE_RE.search(note[0]) or REMARK_RE.match(note[0]) else note[0],
                                line).split())


def _split(paragraph: tuple[str, str]) -> list[tuple[str, str]]:
    """Two wordings of a § struck in the same paragraph (CF art. 156, § 3º) are two lines."""
    whole, current = paragraph
    found = re.match(r"§\s*(\d+)", whole)
    again = re.search(rf"(?<=[.;)]) §\s*{found[1]}\b", whole) if found and current != whole else None
    if again is None:
        return [paragraph]
    return [(whole[:again.start()], ""), (whole[again.end() - len(again[0].strip()):], current)]


def _read(article: Article, key: str, history: dict, doubt) -> list[Wording]:
    table, table_notes = history["amendments"], history.get("missing_notes", {})
    wordings: list[Wording] = []
    path: Path_ = ("caput",)
    latest: dict[Path_, Wording] = {}
    missing_notes = table_notes.get(key, {})
    for whole, current in chain.from_iterable(map(_split, article.paragraphs)):
        label = _path(whole, path)
        if label is None and not re.search(r"\w", without_notes(whole)):
            continue  # "(Vide Emenda Constitucional nº 132, de 2023) Vigência" alone: a remark, not a provision
        path = label or path
        item = Wording(label or (*path, f"~{len(wordings)}"), "", False)
        undated = False
        # Notes Planalto left out or got wrong, checked by a person against the amendment itself.
        fixed = next((note for beginning, note in missing_notes.items() if whole.startswith(beginning)), None)
        for note in [fixed] if fixed else NOTE_RE.findall(whole):
            if not CHANGE_RE.search(note) or REMARK_RE.match(note):
                continue
            name = _amendment(note, table)
            if name is None:
                if not GONE_RE.search(note):
                    raise ValueError(f"anotação não reconhecida: {note}")
                undated = True
                continue
            dates = table[name].get("in_force_from", {})
            when = date.fromisoformat(dates.get(key) or dates.get("*") or table[name]["published_on"])
            item.sources.append((when, name))
            if GONE_RE.search(note):
                item.end = when
            elif item.start is None or when > item.start:
                item.start = when
                item.included = bool(INCLUDED_RE.search(note))
                item.moved = bool(MOVED_RE.search(note))
        item.gone = not re.search(r"\w", LABEL_RE.sub("", without_notes(whole)))
        rest = without_notes(current)
        item.struck = item.end is not None or current != whole and bool(LEFTOVER_RE.fullmatch(rest))
        if item.gone:
            # "§ 6º (Revogado)" starts when the provision ends.
            item.start, item.end = item.start or item.end, item.end if item.start else None
            if item.start is None:
                item.struck = True
        elif current != whole and not item.struck:
            doubt(item.start, None, "só parte do texto está riscada", whole)
        item.text = current if not item.struck else _without_later_notes(whole)
        item.leftover = current if re.search(r"\w", current) else ""
        item.parent = next((latest[item.path[:size]] for size in range(len(item.path) - 1, 0, -1)
                            if item.path[:size] in latest), latest.get(("caput",)))
        latest[item.path] = item
        wordings.append(item)
    return wordings


def _resolve_starts(wordings: list[Wording], base: date, doubt) -> None:
    """Without a note of its own, a line is as old as the list of items it belongs to."""
    for item in wordings:  # a parent always comes before its items
        if item.start is not None or item.gone:
            continue
        item.start, parent = base, item.parent
        if parent is None or parent is item or parent.start in (None, base):
            continue
        if len(item.path) == 1:  # a § stands by itself, unless the whole article is new
            item.start, item.included = (parent.start, True) if parent.included else (base, False)
            continue
        while parent.start != base:
            earlier = [other for other in wordings if other.path == parent.path and other.start
                       and other.start < parent.start]
            before = max(earlier, key=lambda other: other.start, default=None)
            # The earlier wording also introduced a list, without this item of its own on the page: it is the same one.
            if before is None or not _opens_list(before.text) or any(
                    other.parent is before and other.path == item.path for other in wordings):
                break
            parent = before
        if parent.start != base and not (parent.included and _opens_list(parent.text)):
            doubt(base, parent.start, "item sem anotação em dispositivo alterado", item.text)
        item.start, item.included = parent.start, parent.start != base


def _opens_list(line: str) -> bool:
    return re.sub(r"\s*Produção de efeitos?$", "", without_notes(line)).endswith(":")


def _list_end(item: Wording, by_path: dict[Path_, list[Wording]]) -> date | None:
    """When the provision above stopped introducing a list, or ended."""
    above = next((by_path[item.path[:size]] for size in range(len(item.path) - 1, 0, -1) if item.path[:size] in by_path), [])
    later = sorted((other for other in above if other.start and (other.end is None or other.end > item.start)),
                   key=lambda other: other.start)
    return next((other.end for other, following in zip(later, [*later[1:], None])
                 if following is None or not _opens_list(following.text)), None)


def _same(one: str, other: str) -> bool:
    return re.sub(r"\W", "", without_notes(one)) == re.sub(r"\W", "", without_notes(other))


def _cut_list(live: list[Wording]) -> bool:
    """"só poderão ser feitas:" and nothing after it: the page lost the old items (CF art. 169, § 1º, until 1998)."""
    paths = {item.path for item in live}
    return any(_opens_list(item.text) and not any(path[:len(item.path)] == item.path and len(path) > len(item.path)
                                                  for path in paths) for item in live)


def _end_old_blocks(wordings: list[Wording]) -> None:
    """Struck lines listed before a new "Art. N" are the whole old article: they ended when the new one began.

    When the new header comes right after the old one, the page lists old and new line by line instead.
    """
    block: list[Wording] = []
    for item in wordings:
        if item.path == ("caput",):
            if all(other.struck for other in block):
                for other in block:
                    if other.end is None and other.start and item.start and other.start < item.start and not any(
                            later.path == other.path and later.start and other.start < later.start < item.start
                            for later in wordings):
                        other.end = item.start
            block = []
        else:
            block.append(item)
    headers = [item for item in wordings if item.path == ("caput",)]
    if headers and headers[-1].struck and headers[-1].end:  # the whole article was revoked
        for item in wordings:
            if item.struck and item.end is None and item.start and not any(
                    other.path == item.path and other.start and other.start > item.start for other in wordings):
                item.end = headers[-1].end


def epochs(article: Article, norm: str, history: dict, doubts: list[str] | None = None) -> list[Epoch]:
    """Every period of the article, oldest first; `doubts` gets why some are not settled.

    Raises ValueError when the page cites an amendment that is not in the file yet, or cannot be read.
    """
    table, base = history["amendments"], date.fromisoformat(history["original_from"])
    key = f"{norm} {article.ref}"
    unknown: list[tuple[date, date | None]] = []  # periods the page does not settle

    def doubt(since: date | None, until: date | None, reason: str, line: str = "") -> None:
        unknown.append((since or base, until))
        if doubts is not None:
            doubts.append(f"{key}, {since or base} a {until or 'redação atual'}: {reason}{line and ': ' + line[:110]}")

    wordings = _read(article, key, history, doubt)
    _resolve_starts(wordings, base, doubt)
    changes = sorted({when for item in wordings for when in (item.start, item.end) if when and when != base})

    _end_old_blocks(wordings)
    by_path: dict[Path_, list[Wording]] = {}
    for item in wordings:
        by_path.setdefault(item.path, []).append(item)
    for versions in by_path.values():
        dated = sorted((item for item in versions if item.start), key=lambda item: item.start)
        if not dated:  # "(Revogado)", and neither what it was nor when it ended
            doubt(base, None, "revogação sem data nem texto anterior", versions[0].text)
            continue
        first = dated[0]
        # "a) cinco anos [...]; b) até dois anos [...]" is one struck paragraph: b) had its earlier wording there.
        inside = any(other.struck and other.path[:-1] == first.path[:-1] and f" {first.path[-1]}) " in other.text
                     for other in wordings)
        if first.start != base and not first.included and not inside:
            doubt(base, first.start, "dispositivo renumerado" if first.moved else "a redação anterior não está na página",
                  first.text)
        for item, following in zip(dated, dated[1:]):
            if item.start == following.start and item.struck and _same(item.text, following.text):
                # Two amendments of the same day wrote the same article (CF art. 246, EC 6 and EC 7).
                item.end = item.start
                continue
            if item.start == following.start or not item.struck:
                doubt(item.start, None, "duas redações do mesmo dispositivo ao mesmo tempo", following.text)
            if item.end and item.end > following.start:
                doubt(following.start, item.end, "redação nova antes do fim da anterior", following.text)
            if not item.end or item.end > following.start:
                item.end = following.start
    for item in wordings:
        if item.struck and item.end is None and item.start:
            if len(item.path) > 1 and (gone := _list_end(item, by_path)):
                item.end = gone  # it went away with the list it was part of
                continue
            later = [when for when in changes if when > item.start]
            if len(later) != 1:  # it was in force until one of the later changes, and the page does not say which
                doubt(later[0] if later else item.start, None, "texto riscado sem data de fim", item.text)
            item.end = later[0] if later else None

    for name in {name for item in wordings for _, name in item.sources}:
        windows = table[name].get("unsettled", {})
        if window := windows.get(key) or windows.get("*"):
            doubt(date.fromisoformat(window[0]), window[1] and date.fromisoformat(window[1]), f"vigência da {name}")

    dated = [item for item in wordings if item.start]
    latest = max(date_ for item in dated for date_ in (item.start, item.end) if date_)
    # An amendment in force by stages: the current text only counts once its window closes, unless that is still to come.
    checked = date.fromisoformat(history["retrieved_on"])
    latest = max([latest, *(until for since, until in unknown if until and since <= latest < until <= checked)])
    first = min(item.start for item in dated)
    limits = sorted({first, latest} | {limit for item in dated for limit in (item.start, item.end) if limit}
                    | {limit for period in unknown for limit in period if limit and first <= limit <= latest})
    result: list[Epoch] = []
    for start in limits:
        live = [item for item in dated if item.start <= start and (item.end is None or start < item.end)]
        if start == latest:
            status, body = "revogado" if article.source_status == "revogado" else "vigente", article.text
        elif any(since <= start and (until is None or start < until) for since, until in unknown) or _cut_list(live):
            status, body = "sem_vigencia", ""
        else:
            status = "vigente" if any(item.path == ("caput",) and not item.gone for item in live) else "revogado"
            shown = {id(item) for item in live}
            paths = {item.path for item in live}
            lines = [(item.path, item.text if id(item) in shown else item.leftover) for item in dated
                     if id(item) in shown or item.leftover and item.end and item.end <= start and item.path not in paths]
            body = "\n".join(line for _, line in sorted(lines, key=lambda entry: _order(entry[0])) if line)
        if result and start != latest and (result[-1].text, result[-1].legal_status) == (body, status):
            continue
        # A period that only opens because an uncertain one closed comes from the latest change before it.
        changed_on = max((when for item in wordings for when, _ in item.sources if when <= start), default=None)
        names = {name for item in wordings for when, name in item.sources if when == changed_on}
        source = ", ".join(f"{name}/{table[name]['signed_on'][:4]}" for name in
                           sorted(names, key=lambda name: (name.split()[0], int(name.split()[1])))) or None
        if result:
            result[-1] = replace(result[-1], valid_to=start)
        result.append(Epoch(start, None, body, status, source))
    return result
