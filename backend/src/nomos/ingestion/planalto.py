"""Baixa as leis do Planalto, mostra o que mudou e fixa a nova versão em `data/`.

Não toca no banco; quem publica é o serviço `atualizador`. Usa só a biblioteca padrão, para rodar fora do contêiner.
"""

import argparse
from collections import Counter
from datetime import date
import difflib
from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from nomos.ingestion.norms import by_hand, manifest_paths
from nomos.ingestion.parser import ARTICLE_RE, Article, Paragraphs, parse_page, validate

# O Planalto derruba a conexão de clientes sem User-Agent de navegador.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
# Entre aspas é artigo de outra lei, citado por esta.
ARTICLE_LIKE = re.compile(r"^[^\w\"“”]*A\s?rts?\b[\s.]*\d", re.I)
# Dispositivo revogado continua na página com "(Revogado)"; rótulo que some costuma ser erro de edição do Planalto.
LABEL = re.compile(r"^(§\s*\d+(?:[º°o](?:-[A-Z])?|-[A-Z])?|[IVXLC]+(?:-[A-Z])?)(?=[\s.–-])")
AMENDMENT = re.compile(r"(?:Emenda Constitucional|Medida Provisória|Lei Complementar|Lei) nº\s*[\d.]+, de \d{4}")

Parsed = dict[str, list[Article]]


def download(url: str, etag: str | None) -> tuple[bytes, str | None] | None:
    """None quando o servidor diz que a página não mudou."""
    headers = {"User-Agent": USER_AGENT, **({"If-None-Match": etag} if etag else {})}
    try:
        with urlopen(Request(url, headers=headers), timeout=60) as response:
            return response.read(), response.headers.get("ETag")
    except HTTPError as error:
        if error.code == 304:
            return None
        raise


def trim(raw: bytes) -> bytes:
    """Corta o script anti-robô do fim: ele traz um token novo a cada download."""
    # Não dá para cortar em </html>: na página da CF essa tag aparece no meio do texto.
    # A página da Lei 11.340 é UTF-16, e o servidor acrescenta espaços de um byte só depois da última tag.
    return re.sub(rb"(>\0?) +\Z", rb"\1", raw.split(b'<script id="f5_cspm">')[0])


def unread_articles(paragraphs: list[tuple[str, str]]) -> list[str]:
    return [current for _, current in paragraphs if ARTICLE_LIKE.match(current) and not ARTICLE_RE.match(current)]


def article_spec(articles: list[Article]) -> dict:
    refs = [article.ref for article in articles]
    return {"base_article_range": [1, max(int(ref.split("-")[0]) for ref in refs)],
            "suffixed_articles": [ref for ref in refs if "-" in ref],
            "revoked_articles": [article.ref for article in articles if article.source_status == "revogado"],
            "expected_article_count": len(refs)}


def missing_articles(old: Parsed, new: Parsed) -> list[str]:
    return [f"{norm} {ref}" for norm in old
            for ref in sorted({item.ref for item in old[norm]} - {item.ref for item in new[norm]})]


def label(line: str) -> str | None:
    found = LABEL.match(line)
    return re.sub(r"[\sº°o]", "", found[1]) if found else None


def missing_provisions(old: Parsed, new: Parsed, page: str) -> list[str]:
    current = {(norm, item.ref): item for norm, items in new.items() for item in items}
    missing = []
    for norm, items in old.items():
        for item in items:
            after = current.get((norm, item.ref))
            if after is None or after.source_status != item.source_status:
                continue
            gone = Counter(map(label, item.text.split("\n"))) - Counter(map(label, after.text.split("\n")))
            # Texto que continua na página, riscado, é revogação ou medida provisória que caducou, não sumiço.
            missing += [f"{norm} art. {item.ref}, {name}" for line in item.text.split("\n")
                        if (name := label(line)) in gone and name and line[:80] not in page]
    return missing


def broken_anchors(new: Parsed, data: Path) -> list[str]:
    """Âncoras do glossário e da avaliação que deixaram de ser texto literal do artigo."""
    texts = {(norm, item.ref): item.text for norm, items in new.items() for item in items
             if item.source_status == "texto_consolidado"}
    glossary = json.loads((data / "glossary/cf.json").read_text(encoding="utf-8"))["entries"]
    queue = json.loads((data / "eval/review_queue.json").read_text(encoding="utf-8"))["examples"]
    anchors = [(f"glossário “{entry['term']}”", item["norm"], item["article_ref"], item["anchor"])
               for entry in glossary for item in entry["provisions"]]
    anchors += [(f"avaliação {row['id']}", row["norm"], row["article_ref"], row["evidence_anchor"])
                for row in queue if row.get("supported")]
    codes = json.loads((data / "eval/retrieval_codes.json").read_text(encoding="utf-8"))["development"]
    anchors += [(f"pergunta “{row['question']}”", row["norm"], row["article_ref"], row["evidence_anchor"]) for row in codes]
    return [f"{name}: {norm} art. {ref}" for name, norm, ref, anchor in anchors
            if norm in new and anchor not in texts.get((norm, ref), "")]


def report(old: Parsed, new: Parsed, broken: list[str], missing: list[str]) -> str:
    out, amendments = ["# Mudanças no texto do Planalto"], set()
    for norm in new:
        before, after = ({item.ref: item for item in side[norm]} for side in (old, new))
        out.append(f"\n## {norm.upper()}: {len(before)} → {len(after)} artigos")
        if not before:
            out.append("\nLei nova. Confira a lista de artigos com uma fonte independente.")
            continue
        if gone := [ref for ref in before if ref not in after]:
            out.append(f"\n**Sumiram:** {', '.join(gone)}")
        for ref, item in after.items():
            previous = before.get(ref)
            if previous and (previous.text, previous.source_status) == (item.text, item.source_status):
                continue
            kind = "novo" if previous is None else "revogado" if item.source_status != previous.source_status else "alterado"
            lines = [line for line in difflib.unified_diff(previous.text.split("\n") if previous else [],
                                                          item.text.split("\n"), lineterm="", n=0)
                     if line[:1] in "+-" and not line.startswith(("+++", "---"))]
            added = "\n".join(line for line in lines if line.startswith("+"))
            amendments.update(AMENDMENT.findall(added))
            note = " — conferir vigência" if "Vigência)" in added else ""
            out.append(f"\n### Art. {ref} ({kind}){note}\n\n```diff\n" + "\n".join(lines) + "\n```")
    if missing:
        out.append("\n## Sumiram sem aviso de revogação\n\nPode ser erro de edição do Planalto. Confira na emenda e em "
                   "https://normas.leg.br:\n\n" + "\n".join(f"- {item}" for item in missing))
    if amendments:
        out.append("\n## Conferir vigência e regra de transição\n\nO texto consolidado não traz as regras de "
                   "transição da norma que alterou:\n\n" + "\n".join(f"- {name}" for name in sorted(amendments)))
    if broken:
        out.append("\n## Âncoras quebradas (corrigir antes do commit)\n\n" + "\n".join(f"- {item}" for item in broken))
    return "\n".join(out)


def update(path: Path, page: bytes, etag: str | None, *, accept_missing: bool = False) -> str | None:
    """Grava a página nova e devolve o relatório; None quando o conteúdo é o já fixado."""
    data = path.parents[1]
    manifest = json.loads(path.read_text(encoding="utf-8"))
    raw = trim(page)
    # Lei nova: o manifesto ainda não aponta para nenhuma página.
    old_file = data / "raw" / manifest["source_file"] if "source_file" in manifest else None
    old_raw = old_file.read_bytes() if old_file else b""
    if raw == trim(old_raw):
        return None
    parser = Paragraphs()
    parser.feed(raw.decode(manifest["encoding"]))
    if unread := unread_articles(parser.paragraphs):
        raise ValueError("Linhas que parecem artigo e o parser não leu:\n" + "\n".join(line[:120] for line in unread))
    new = parse_page(raw, manifest)
    old = parse_page(old_raw, manifest) if old_file else {norm: [] for norm in new}
    page_text = "\n".join(whole for whole, _ in parser.paragraphs)
    if (gone := missing_articles(old, new) + missing_provisions(old, new, page_text)) and not accept_missing:
        raise ValueError(f"Sumiram sem aviso de revogação: {', '.join(gone)}. Pode ser erro de edição do Planalto. "
                         "Confira na emenda e em https://normas.leg.br; se estiver certo, use --aceitar-sumidos")

    old_hash, digest = manifest.get("source_sha256"), sha256(raw).hexdigest()
    prefix = old_file.name.rsplit("-", 1)[0] if old_file else path.stem
    manifest.update(source_file=f"{prefix}-{digest}.htm", source_sha256=digest,
                    retrieved_on=date.today().isoformat(), etag=etag)
    for norm, articles in new.items():
        manifest["norms"][norm].update(article_spec(articles))
    validate(raw, manifest)

    broken = broken_anchors(new, data)
    (data / "raw" / manifest["source_file"]).write_bytes(raw)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if old_file is None:
        return report(old, new, broken, gone)
    old_file.unlink()
    for name in ("review_queue.json", "final_test_template.json"):
        target = data / "eval" / name
        content = target.read_text(encoding="utf-8")
        # Uma pergunta aprovada por alguém vale para o texto que essa pessoa leu; só rascunhos acompanham a fonte.
        if not any(item.startswith("avaliação") for item in broken) and '"approved"' not in content:
            target.write_text(content.replace(old_hash, digest), encoding="utf-8")
    return report(old, new, broken, gone)


def refresh(path: Path, *, accept_missing: bool = False) -> str | None:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    page = download(manifest["source_url"], manifest.get("etag"))
    return update(path, *page, accept_missing=accept_missing) if page else None


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--aceitar-sumidos", action="store_true",
                           help="aceita artigos, parágrafos e incisos que existiam na versão anterior e não aparecem na nova")
    args = arguments.parse_args()
    refused = False
    for path in manifest_paths():
        if by_hand(path):
            continue
        try:
            print(refresh(path, accept_missing=args.aceitar_sumidos) or f"{path.stem}: nada mudou no Planalto.")
        except (ValueError, OSError, HTTPException) as error:
            refused = True
            print(f"Erro em {path.stem}, nada foi gravado para ela: {error}", file=sys.stderr)
    sys.exit(refused)


if __name__ == "__main__":
    main()
