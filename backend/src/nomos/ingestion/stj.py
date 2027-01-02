"""Turn the STJ's PDF with all its súmulas into the page that parse_sumulas reads.

pdftotext -layout VerbetesSTJ.pdf - | python -m nomos.ingestion.stj > stj.htm
"""

from html import escape
import re
import sys

ENTRY_RE = re.compile(r"^\s*● SÚMULA (\d+)(?: \(SÚMULA (\w+)\))?\s+VEJA MAIS\s*$", re.M)
FOOTER_RE = re.compile(r"^\f?\s*scon\.stj\.jus\.br/SCON/sumstj/\s+\d+\s*$", re.M)
# "(SÚMULA 603, SEGUNDA SEÇÃO, julgado em 22/02/2018, DJe 26/02/2018)"; the newest ones leave the number out.
JUDGMENT_RE = re.compile(r"\((?:SÚMULA (\d+), )?((?:(?:PRIMEIRA|SEGUNDA|TERCEIRA) SEÇÃO|CORTE ESPECIAL), [^()]*)\)")
NOTE_RE = re.compile(r" ?(SÚMULA [A-Z]+|MODIFICAÇÃO DE TEXTO|QUESTÃO DE ORDEM): ")
# What was in force before a change must not be read as the current wording.
FORMER_RE = re.compile(r" ?REDAÇÃO ANTERIOR\b.*")


def page(text: str) -> str:
    parts = ENTRY_RE.split(FOOTER_RE.sub("", text))
    entries = {}
    for number, status, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        body = re.sub(r"(?<=\w)- (?=\w)", "-", " ".join(body.split()))  # "estado-" / "membro" broken across lines
        judgment = JUDGMENT_RE.search(body)
        if number in entries or not judgment or judgment[1] not in (None, number) or not body[:judgment.start()].strip():
            raise ValueError(f"Súmula {number} fora do formato esperado: {body[:120]}")
        kind, *notes = NOTE_RE.split(body[judgment.end():])
        if kind.strip(" ."):
            raise ValueError(f"Súmula {number} com texto que o leitor não conhece: {kind[:120]}")
        notes = [note for note in (FORMER_RE.sub("", note).strip() for note in notes[1::2]) if note]
        status = {"ALTERADA": None}.get(status, status and status.lower())  # a changed súmula is in force
        entries[number] = (status, [body[:judgment.start()].strip(), f"{judgment[2]}.", *notes])
    numbers = sorted(map(int, entries))
    if not numbers or numbers != list(range(1, numbers[-1] + 1)) or len(entries) != text.count("● SÚMULA"):
        raise ValueError("Faltam súmulas no texto do PDF")
    return "\n".join(f"<h4>Súmula {number}{f' ({status})' if status else ''}</h4>\n" + "\n".join(f"<p>{escape(line)}</p>" for line in lines)
                     for number in numbers for status, lines in [entries[str(number)]]) + "\n"


if __name__ == "__main__":
    sys.stdout.write(page(sys.stdin.read()))
