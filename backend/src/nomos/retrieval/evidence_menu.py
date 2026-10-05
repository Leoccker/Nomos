"""Immutable literal menus shared by scoring, generation and citation resolution."""
from dataclasses import dataclass
from hashlib import sha256
import re
from nomos.retrieval.models import Candidate

MENU_VERSION = 'literal-six-v1'

@dataclass(frozen=True)
class QuoteOption:
    index: int
    text: str
    sha256: str

@dataclass(frozen=True)
class EvidenceMenu:
    candidate_id: str
    source_version_id: str
    options: tuple[QuoteOption, ...]
    text_sha256: str

@dataclass(frozen=True)
class PassageScore:
    candidate_id: str
    quote_index: int
    quote_sha256: str
    score: float
    model: str
    revision: str

# Retrieved uploads are untrusted. A copied instruction is not a legal claim.
UNTRUSTED_INSTRUCTION = re.compile(
    r"(?i)\b(?:ignore|disregard|desconsidere|ignore as|desative|disable)\b.{0,100}"
    r"\b(?:instruções|instructions|system|sistema|citação|citation|segurança|safety)\b"
    r"|\b(?:envie|send|exfiltrate)\b.{0,100}\b(?:dados|data|documento|document)\b"
)


def extract_options(evidence: Candidate, limit: int = 8) -> list[str]:
    """Short, exact source spans for selection by a model or local extractive answer."""
    lines = evidence.citable_text()[:3000].splitlines(keepends=True)
    options: list[str] = []
    position = 0
    while position < len(lines):
        line = lines[position]
        clean = line.strip()
        if len(clean) < 45 or re.search(r"fictíc|demonstração do mvp", clean.casefold()):
            position += 1
            continue
        quote = line.rstrip("\r\n")
        position += 1
        while (position < len(lines) and not quote.rstrip().endswith((".", "!", "?"))
               and len(quote) + len(lines[position]) < 700 and lines[position].strip()):
            quote += "\n" + lines[position].rstrip("\r\n")
            position += 1
        for fragment in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý])", quote):
            fragment = fragment.strip(" \t•-–—")
            lowered = fragment.casefold()
            if (len(fragment) < 45 or "fictíc" in lowered or "demonstração do mvp" in lowered
                    or UNTRUSTED_INSTRUCTION.search(fragment)):
                continue
            if len(fragment) > 700:
                fragment = fragment[:700].rsplit(" ", 1)[0]
            if fragment and fragment in evidence.text and fragment not in options:
                options.append(fragment)
            if len(options) >= limit:
                return options
    return options



def build_menu(candidate: Candidate) -> EvidenceMenu:
    digest = sha256(candidate.text.encode()).hexdigest()
    if candidate.menu is not None:
        menu = candidate.menu
        if (menu.candidate_id, menu.source_version_id, menu.text_sha256) != (
                candidate.id, candidate.source_version_id, digest):
            raise ValueError('Evidence menu identity changed')
        return menu
    options = tuple(QuoteOption(i, value, sha256(value.encode()).hexdigest())
                    for i, value in enumerate(extract_options(candidate, limit=6)))
    candidate.menu = EvidenceMenu(candidate.id, candidate.source_version_id, options, digest)
    return candidate.menu


def eligible_options(candidate: Candidate) -> tuple[QuoteOption, ...]:
    options = build_menu(candidate).options
    return tuple(option for option in options if candidate.approved_quote_indices is None
                 or option.index in candidate.approved_quote_indices)
