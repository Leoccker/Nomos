"""Query references and conservative evidence coverage."""

from calendar import monthrange
from datetime import date
import re

from nomos.ingestion.norms import Norm, norms
from nomos.retrieval.glossary import normalize
from nomos.retrieval.models import Candidate

STOP = {"a", "ao", "aos", "as", "de", "da", "das", "do", "dos", "e", "em", "na", "nas", "no",
        "nos", "o", "os", "para", "por", "que", "qual", "quais", "quero", "sobre", "um", "uma",
        "é", "são", "como", "me", "diga", "pode", "ser", "se", "há", "tem", "ter", "com", "pela",
        "pelo", "direito", "constituição", "constitucional", "artigo", "art", "lei", "caso",
        "diz", "fala", "prevê", "preve", "dispõe", "dispoe", "estabelece"}


def _terms(value: str) -> set[str]:
    return {term for term in re.findall(r"[\wÀ-ÿ]+", value.casefold()) if len(term) > 2 and term not in STOP}


QUOTED_RE = re.compile(r'[“"]([^”"]{4,200})[”"]')


def quoted_expressions(question: str) -> list[str]:
    """Expressions the user quoted; a provision containing one verbatim is direct evidence."""
    return [value for value in (normalize(match) for match in QUOTED_RE.findall(question)) if value]


def contains_expression(text: str, expressions: list[str]) -> bool:
    padded = f" {normalize(text)} "
    return any(f" {value} " in padded for value in expressions)


# What may sit between an article number and its law: "art. 5º, inciso XI, alínea a, da CF".
_QUALIFIERS = re.compile(r"(?: (?:d[aeo]s?|e|caput|incisos?|paragrafos?|unico|alineas?|lei|decreto|federal|n[o]?|"
                         r"[ivxlc]+|\d+[ao]?|[a-z]))*")


# "constituição em mora", "constituição de usufruto": the act of constituting, not the Constitution.
_NOT_THE_LAW = re.compile(r" constituicao (?=em mora |d[aeo]s? (?!republica |brasil |1988 ))")


def _law_mentions(text: str) -> list[tuple[int, str]]:
    """Position and key of each law named in a passage, in order."""
    text = _NOT_THE_LAW.sub(lambda match: " " * len(match[0]), f" {normalize(text)} ")
    return sorted((match.start(), key) for key, norm in norms().items() for alias in norm.aliases
                  for match in re.finditer(f"(?= {re.escape(normalize(alias))} )", text))


def named_laws(query: str) -> set[str]:
    keys = {key for _, key in _law_mentions(query)}
    return keys | {"adct"} if "cf" in keys else keys  # the ADCT is part of the Constitution


# Courts outside the corpus count too: "Súmula 7 do TST" names a source, and it is not the STJ.
_COURT = (r"(stj|stf|superior tribunal de justi[çc]a|supremo tribunal federal|t(?:st|se|nu|rf|j)[\w-]*|"
          r"tribunal (?:superior|regional|de justi[çc]a)|turma nacional)")
# "Súmula 7 do STJ", "súmulas 5 e 7/STJ", "STJ, Súmula nº 7", "Súmula Vinculante 11", "SV 11".
_SUMULA = re.compile(rf"(?:\b{_COURT}[\s,:]+)?\b(?:s[úu]mulas?(\s+vinculantes?)?|(sv))\s*(?:n(?:[º°o.]|\s)*)?"
                     r"(\d{1,3}(?:(?:,\s*|\s+e\s+)\d{1,3})*)(?![\w-]|\.\d)"
                     rf"(?:(?:\s*[/,(]\s*|\s+)(?:d[oa]\s+)?{_COURT}\b)?", re.I)


def sumula_mentions(text: str) -> list[tuple[str, str | None]]:
    """Number and source ("sv", "stj", "stf", another court) of each súmula named; None when the text does not say which court."""
    found = []
    for before, binding, short, numbers, after in _SUMULA.findall(text):
        court = (after or before).casefold()
        key = ("sv" if binding or short else "stj" if court.startswith("superior") else "stf" if court.startswith("supremo")
               else court or None)
        found.extend((str(int(number)), key) for number in re.findall(r"\d+", numbers))
    return found


def article_reference(query: str) -> tuple[str, str | None] | None:
    match = re.search(r"\bart(?:igo)?\.?\s*(\d{1,4}(?:\.\d{3})*)[º°o]?((?:-[a-z]){0,2})[º°]?(?![\w.-])", query.casefold())
    if match is None:
        # Without the court, "Súmula 7" may be the STF's or the STJ's.
        return next((mention for mention in sumula_mentions(query) if mention[1] in norms()), None)
    ref = (match.group(1).replace(".", "") + match.group(2)).upper()
    lowered = query.casefold()
    after = f" {normalize(lowered[match.end():])} "
    # A súmula named next to an article is another source, not the law of that article.
    named_after, named_before = ([item for item in _law_mentions(part) if norms()[item[1]].unit == "Art."]
                                 for part in (after, lowered[:match.start()]))
    # "Na Constituição, art. 5 do ADCT" is ADCT; "No CDC, art. 57 prevalece sobre a CF?" is CDC.
    if named_after and (not named_before or _QUALIFIERS.fullmatch(after[:named_after[0][0]])):
        return ref, named_after[0][1]
    return ref, named_before[-1][1] if named_before else None


MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")
_MONTH = "|".join((*MONTHS, "marco"))
# The year in "Lei nº 8.078, de 11 de setembro de 1990", "CF/88" or "CPC de 2015" names the law, and "arts. 1990 e 2000"
# are articles: none of them is a date asked about. "CP de 1995" is one: no code is from that year.
_LAW = (r"\b(?:leis?|decretos?|medida provis[óo]ria|emendas?|constitui[çc][ãa]o|c[óo]digo|estatuto|consolida[çc][ãa]o|"
        r"s[úu]mulas?|portaria|resolu[çc][ãa]o|processo|recurso|tema|cf|cp|cc|cpc|cpp|clt|cdc|ctn|eca|lep|ec|lc|dl|mp|resp|adi|re)\b"
        r"(?:[\s-]+(?:complementar|ordin[áa]ria|federal|lei|nacional|constitucional|vinculante|penal|civil|tribut[áa]rio|"
        r"de processo|de defesa do consumidor|das leis do trabalho|da rep[úu]blica|n[.º°o]*))*")
_NOT_A_DATE = re.compile(
    rf"{_LAW}\s+\d[\d.]*(?:\s*/\s*(?:\d{{4}}|\d{{2}})(?![\d/])|,?\s+de\s+(?:\d{{1,2}}/\d{{1,2}}/|"
    rf"\d{{1,2}}[º°o]?\s+de\s+(?:{_MONTH})\s+de\s+)?\d{{4}}\b)"
    rf"|(?!processo|recurso|tema|portaria|resolu){_LAW}(?:\s*/\s*(?:\d{{4}}|\d{{2}})(?![\d/])|,?\s+de\s+(?:1916|194[0136]|196[679]|1973|1984|1988|1990|2002|2015)\b)"
    r"|\bart(?:igo)?s?\b\.?\s*[\d.]+[º°o]?(?:(?:\s*,|\s+[ea])\s+[\d.]+[º°o]?)*", re.I)
_DATE = re.compile(
    r"\b(?:leis?|decretos?|medida provis[óo]ria|emendas?|constitui[çc][ãa]o|c[óo]digo|estatuto|consolida[çc][ãa]o|s[úu]mulas?|"
    r"portaria|resolu[çc][ãa]o|processo|recurso|tema|cf|cp|cc|cpc|cpp|clt|cdc|ctn|eca|lep|ec|lc|dl|mp|resp|adi|re)\b"
    r"(?:[\s-]+(?:complementar|ordin[áa]ria|federal|lei|nacional|constitucional|vinculante|penal|civil|tribut[áa]rio|"
    r"de processo|de defesa do consumidor|das leis do trabalho|da rep[úu]blica|n[.º°o]*|[\d.]+))*"
    rf"(?:\s*/\s*|,?\s+de\s+(?:\d{{1,2}}[º°o]?\s+de\s+(?:{_MONTH})\s+de\s+)?)(?:\d{{4}}|\d{{2}})\b"
    r"|\bart(?:igo)?s?\b\.?\s*[\d.]+[º°o]?(?:(?:\s*,|\s+[ea])\s+[\d.]+[º°o]?)*", re.I)
_DATE = re.compile(
    r"(?<![\w./-])(?P<d>\d{1,2})(?P<sep>[/.-])(?P<m>\d{1,2})(?P=sep)(?P<y>(?:19|20)\d\d)(?![\w/-]|\.\d)"
    r"|(?<![\w./-])(?P<d2>\d{1,2})(?P<sep2>[/-])(?P<m2>\d{1,2})(?P=sep2)(?P<y2>\d\d)(?![\w/-]|\.\d)"
    r"|(?<![\w./-])(?P<y6>(?:19|20)\d\d)-(?P<m6>\d\d)-(?P<d6>\d\d)(?![\w/-]|\.\d)"
    r"|(?<![\w./-])(?P<m3>\d{1,2})/(?P<y3>(?:19|20)\d\d)(?![\w/-]|\.\d)"
    rf"|(?:\b(?P<d4>\d{{1,2}})[º°o]?\s+de\s+)?\b(?P<m4>{_MONTH})(?:\s+de\s+|\s*/\s*|\s+)(?P<y4>(?:19|20)\d\d)\b"
    r"|\b(?:em|de|desde|at[ée]|ano|entre|antes|ap[óo]s|[ea])\s+(?P<y5>(?:19|20)\d\d)\b(?![/-]|[.,]\d|"
    r"\s+(?:reais|dias|horas|meses|anos|sal[áa]rios|metros|m2|m²|km|kg|pessoas|unidades))", re.I)


def past_dates(question: str) -> dict[str, tuple[date, date]]:
    """Each date before today written in the question, as it reads after "de" ("01/06/1995", "junho de 1995", "1995"), and its
    first and last day."""
    today, found = date.today(), {}
    now = (today.year, today.month, today.day)
    for match in _DATE.finditer(_NOT_A_DATE.sub(" ; ", question)):
        day, month, year = (next((value for key, value in match.groupdict().items() if key[0] == part and value), None)
                            for part in "dmy")
        year = int(year) if len(year) == 4 else int(year) + (2000 if int(year) <= today.year % 100 else 1900)
        if month:
            name = month.casefold().replace("marco", "março")
            month = int(month) if month.isdigit() else MONTHS.index(name) + 1
        try:
            whole = date(year, int(month or 1), int(day or 1))
        except ValueError:
            continue
        # A month or a year counts as past only once it is over.
        known = 1 + bool(month) + bool(day)
        if (year, whole.month, whole.day)[:known] < now[:known]:
            label = f"{whole:%d/%m/%Y}" if day else f"{MONTHS[whole.month - 1]} de {year}" if month else str(year)
            found[label] = (whole, whole if day else date(year, whole.month, monthrange(year, whole.month)[1]) if month
                            else date(year, 12, 31))
    return found


_LAW_NAME = (r"\b(?:constitui[çc][ãa]o(?:\s+federal)?|cf(?:/\d+)?|adct|leis?|c[óo]digo(?:\s+(?:penal|civil|de processo "
             r"(?:penal|civil)|de defesa do consumidor))?|cp|cc|cpc|cpp|clt|cdc|ctn|eca|art(?:igo)?s?)\b")
_SAID = (r"\b(?:diz|prev|estabelec|exig|permit|proib|inclu|admit|val|vig)[ií]am?\b"
         r"|\b(?:assegur|ved|autoriz|determin|limit|consider|trat|vigor)avam?\b|\bdispunham?\b")
# What was the law on the date, and not today's law for something that happened on it: "qual era a pena em 1995?",
# "o que a CF dizia em 1999?", "redação de 2003", "a Constituição em 1999".
_OLD_WORDING = re.compile(
    r"\b(?:qual|quais|o que|como|quant[oa]s?)\s+(?:era|eram|dizia|diziam|valia|valiam|previa|previam|vigorava|vigoravam)\b"
    rf"|{_LAW_NAME}[^?!;]{{0,80}}?(?:{_SAID})|(?:{_SAID})\s+(?:\w+\s+){{0,2}}{_LAW_NAME}"
    r"|\b(?:reda[çc][ãa]o|texto|vers[ãa]o)\b|\b(?:vigentes?|em vigor)\s+em\b"
    rf"|{_LAW_NAME}\s*,?\s+em\s+(?:\d|{_MONTH})", re.I)
# "Qual era o valor do contrato de 2019?" asks about a paper, and "a redação atual" about today.
_OTHER_SUBJECT = re.compile(r"\b(?:atua(?:l|is|lmente)|hoje|contratos?|documentos?|peti[çc](?:[ãa]o|[õo]es)|"
                            r"notifica[çc](?:[ãa]o|[õo]es)|laudos?|senten[çc]as?|boletos?|recibos?|escrituras?|testamentos?|ac[óo]rd(?:os?|[ãa]os?))\b", re.I)


def old_wording_day(question: str) -> date | None:
    """The day whose law the question asks for, when it writes one past date and is about the law of that time.

    Of a year or a month, its last day. In doubt, none: the answer then says that it shows today's text.
    """
    dates = past_dates(question)
    if len(dates) != 1 or _OTHER_SUBJECT.search(question) or not _OLD_WORDING.search(question):
        return None
    return next(iter(dates.values()))[1]


def _identity_terms(norm: Norm) -> set[str]:
    """Words that name the law itself: aliases, number and year."""
    return _terms(" ".join((*norm.aliases, *re.findall(r":(\d{4})-", norm.urn))))


def coverage(query: str, candidates: list[Candidate], *, window: int = 3) -> float:
    terms = _terms(query)
    evidence = _terms(" ".join(item.text for item in candidates[:window]))
    reference = article_reference(query)
    if reference is None:
        return len(terms & evidence) / len(terms) if terms else 0.0
    ref, norm = reference
    if norm is None and not any(item.source_type == "legislation" for item in candidates[:window]):
        return len(terms & evidence) / len(terms) if terms else 0.0
    # Article and edition numbers identify the source; they are not topical support.
    terms.discard(ref.casefold())
    if norm is not None:
        terms -= _identity_terms(norms()[norm])
    # A different article must never satisfy a question naming a specific article.
    matched = any(item.source_type == "legislation" and item.article_ref == ref
                  and (norm is None or item.norm == norm) for item in candidates[:window])
    if not matched:
        return 0.0
    return (len(terms & evidence) + 1) / (len(terms) + 1)

