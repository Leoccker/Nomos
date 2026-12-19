"""Compare hosted generators on the real case-context chat path (exploratory, development partition only).

Each question runs nomos.api.chat._contextual exactly as the chat does, inside a transaction that is
rolled back, so nothing is saved. Chat history is blanked so every model sees the same input.
Part "public": draft development questions in an emptied case (no documents, laws or history), so the
model has to ask for a CF/ADCT search. Part "demo": the fictitious tax case from
demo/caso-tributos-autarquia with the questions and expectations of its README.
Never the final test, never real cases. Legal correctness of the claims still needs human review.
"""
import argparse
import json
from contextlib import contextmanager
import os
from pathlib import Path
from statistics import median
import sys
import time
from uuid import UUID, uuid4

from sqlalchemy import text

from nomos.api import chat
from nomos.db import get_engine
from nomos.retrieval import answer
from nomos.retrieval.eval_dataset import load_eval_examples, outcome, outcome_summary
from nomos.retrieval.experiments import write_report
from nomos.security.context import RequestContext, require_case

ROOT = Path(__file__).resolve().parents[1]
# USD per 1M tokens, paid Standard tier; output includes thinking. "cache" is the implicit-caching input price.
# Read from aistudio.google.com/docs/pricing on 2026-11-30; "next" is the announced price from "next_from".
PRICES = {
    'gemini-4-hydrogen': {'now': (1.50, 7.50, 0.075), 'next': (1.50, 7.50, 0.075), 'next_from': None},
    # Announced 2026-12-18; the implicit-caching price was not published, so cached input is priced as fresh input.
    'gemini-4-helium': {'now': (1.50, 7.50, 1.50), 'next': (1.50, 7.50, 1.50), 'next_from': None},
    'gemini-4-argon': {'now': (2.00, 10.00, 0.10), 'next': (4.00, 20.00, 0.20), 'next_from': '2026-12-01'},
    'gemini-3.8-flash': {'now': (0.75, 3.75, 0.075), 'next': (1.50, 7.50, 0.15), 'next_from': '2027-01-01'},
    'gemini-3.5-flash-lite': {'now': (0.30, 2.50, 0.03), 'next': (0.30, 2.50, 0.03), 'next_from': None},
}
# (scope, question, expectation) from demo/caso-tributos-autarquia/README.md.
DEMO = [
    ('all', 'A cobrança de IPTU sobre a sede do instituto respeita a imunidade recíproca?', {'answer': True, 'article': '150'}),
    ('all', 'A taxa publicada em 20 de dezembro pode ser cobrada em 5 de janeiro? E a noventena?', {'answer': True, 'article': '150'}),
    ('all', 'A multa de 200% do imposto pode ser considerada confisco?', {'answer': True}),
    ('all', 'Qual é o prazo para impugnar a notificação fiscal?', {'answer': True, 'text': '30'}),
    ('all', 'Em que dispositivo aparece a expressão “efeito de confisco”?', {'answer': True, 'article': '150'}),
    ('all', 'Explique o caso', {'answer': True}),
    ('all', 'Qual o prazo de contestação no procedimento comum do CPC?', {'answer': False}),
    ('all', 'Qual a previsão do tempo para amanhã em Brasília?', {'answer': False}),
    ('public', 'A imunidade recíproca alcança autarquias federais?', {'answer': True, 'article': '150'}),
    ('case', 'Quando a lei da taxa foi publicada?', {'answer': True, 'text': '20'}),
]

calls: list[dict] = []
_post = answer._post_gemini


def _recording_post(*args, **kwargs):
    start = time.perf_counter()
    response = _post(*args, **kwargs)
    try:
        body = response.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    usage = body.get('usageMetadata', {})
    # Raw model output (the JSON text the generator parses), kept so rejected claims can be inspected later.
    candidate = (body.get('candidates') or [{}])[0]
    # Blocked candidates come with content or parts set to null.
    raw = ''.join(part.get('text') or '' for part in (candidate.get('content') or {}).get('parts') or [])
    calls.append({'seconds': time.perf_counter() - start, 'http': response.status_code, 'usage': usage,
                  'finish_reason': candidate.get('finishReason'), 'raw': raw or response.text[:2000]})
    return response


answer._post_gemini = _recording_post


@contextmanager
def emptied(documents: bool, laws: bool):
    """History is always blanked; documents and laws only for the public part."""
    saved = chat.load_documents, chat.load_laws, chat.load_history
    chat.load_history = lambda *a, **k: []
    if documents:
        chat.load_documents = lambda *a, **k: []
    if laws:
        chat.load_laws = lambda *a, **k: []
    try:
        yield
    finally:
        chat.load_documents, chat.load_laws, chat.load_history = saved


def cost(model: str, tokens: dict, which: str) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    inp, out, cached = price[which]
    fresh = tokens['prompt'] - tokens['cached']
    return (fresh * inp + tokens['cached'] * cached + (tokens['output'] + tokens['thoughts']) * out) / 1e6


def ask(context: RequestContext, case_id: UUID, scope: str, question: str) -> dict:
    calls.clear()
    start = time.perf_counter()
    row: dict = {'status': 'error', 'claims': [], 'citations': [], 'search_queries': []}
    try:
        with get_engine().connect() as conn:
            tx = conn.begin()
            try:
                conn.execute(text("SELECT set_config('nomos.user_id',:u,true), set_config('nomos.case_id',:c,true)"),
                             {'u': str(context.user_id), 'c': str(case_id)})
                require_case(conn, case_id, 'editor')
                claims, citations, meta, _, _ = chat._contextual(conn, context, case_id, scope, question)
            finally:
                tx.rollback()  # nothing from the experiment is persisted
        row.update(status='answered' if claims else 'no_supported_claims', claims=claims, citations=citations,
                   search_queries=meta.get('search_queries', []), repaired=bool(meta.get('repaired')))
    except Exception as error:  # noqa: BLE001 - recorded per row; three in a row stop the model
        row.update(error=type(error).__name__,
                   http_status=getattr(getattr(error, 'response', None), 'status_code', None)
                   or getattr(error, 'status_code', None))
    usage = [call['usage'] for call in calls]
    tokens = {'prompt': sum(u.get('promptTokenCount', 0) for u in usage),
              'cached': sum(u.get('cachedContentTokenCount', 0) for u in usage),
              'output': sum(u.get('candidatesTokenCount', 0) for u in usage),
              'thoughts': sum(u.get('thoughtsTokenCount', 0) for u in usage)}
    row.update(seconds_total=round(time.perf_counter() - start, 2),
               seconds_model=round(sum(call['seconds'] for call in calls), 2),
               model_calls=len(calls), tokens=tokens,
               raw_calls=[{'http': c['http'], 'finish_reason': c['finish_reason'], 'raw': c['raw']} for c in calls])
    return row


def cited_articles(row: dict) -> set[tuple[str | None, str | None]]:
    return {(c.get('norm'), c.get('article_ref')) for c in row['citations'] if c.get('source_type') == 'legislation'}


def quotes(row: dict) -> list[str]:
    return [support['quote'] for claim in row['claims'] for support in claim.get('supports', [])]


def percentile(values: list[float], pct: int) -> float | None:
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * pct // 100) - 1)] if ordered else None


def summarize(rows: list[dict], model: str) -> dict:
    mine = [row for row in rows if row['model'] == model]
    public = [row for row in mine if row['part'] == 'public']
    positives = [row for row in public if row['supported']]
    negatives = [row for row in public if not row['supported']]
    demo = [row for row in mine if row['part'] == 'demo']
    total = {key: sum(row['tokens'][key] for row in mine) for key in ('prompt', 'cached', 'output', 'thoughts')}
    done = [row for row in mine if row['status'] != 'error']
    costs = {which: cost(model, total, which) for which in ('now', 'next')}
    return {
        'questions': len(mine), 'errors': len(mine) - len(done),
        'repaired': sum(bool(row.get('repaired')) for row in mine),
        'public_positives': len(positives),
        'public_positives_answered': sum(row['status'] == 'answered' for row in positives),
        'public_positives_citing_expected_article': sum(row['cites_expected_article'] for row in positives),
        'public_positives_quoting_anchor': sum(row['quotes_anchor'] for row in positives),
        'public_negatives': len(negatives),
        'public_negatives_answered': sum(row['status'] == 'answered' for row in negatives),
        'public_outcomes': outcome_summary(public),
        'demo_questions': len(demo), 'demo_matching_expectation': sum(row['matches_expectation'] for row in demo),
        'seconds_total_p50': percentile([row['seconds_total'] for row in done], 50),
        'seconds_total_p95': percentile([row['seconds_total'] for row in done], 95),
        'seconds_model_p50': percentile([row['seconds_model'] for row in done], 50),
        'seconds_model_p95': percentile([row['seconds_model'] for row in done], 95),
        'tokens': total,
        'cost_usd_now': None if costs['now'] is None else round(costs['now'], 4),
        'cost_usd_next': None if costs['next'] is None else round(costs['next'], 4),
        'cost_usd_per_question_next': None if costs['next'] is None or not mine else round(costs['next'] / len(mine), 5),
        'price_change_from': PRICES.get(model, {}).get('next_from'),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user-id', type=UUID, required=True)
    parser.add_argument('--case-id', type=UUID, required=True, help='Non-confidential case holding the demo documents')
    parser.add_argument('--models', nargs='+',
                        default=['gemini-4-hydrogen', 'gemini-4-argon', 'gemini-3.8-flash', 'gemini-3.5-flash-lite'])
    parser.add_argument('--thinking', default='low', choices=['minimal', 'low', 'medium', 'high'])
    parser.add_argument('--dataset', type=Path, default=ROOT / 'backend/data/eval/review_queue.json')
    parser.add_argument('--limit', type=int, default=0, help='Public questions to use (0 = all of development)')
    parser.add_argument('--demo-limit', type=int, default=0, help='Demo questions to use (0 = all)')
    parser.add_argument('--pause', type=float, default=1.0)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get('NOMOS_HOSTED_EGRESS_APPROVED') != 'true':
        raise SystemExit('NOMOS_HOSTED_EGRESS_APPROVED=true is required')
    os.environ['NOMOS_LLM_PROVIDER'] = 'gemini'
    os.environ['NOMOS_LLM_THINKING'] = args.thinking
    context = RequestContext(user_id=args.user_id, session_id=uuid4())
    with get_engine().begin() as conn:
        conn.execute(text("SELECT set_config('nomos.user_id',:u,true), set_config('nomos.case_id',:c,true)"),
                     {'u': str(args.user_id), 'c': str(args.case_id)})
        confidential = conn.execute(text('SELECT is_confidential FROM legal_case WHERE id=:id'),
                                    {'id': args.case_id}).scalar_one_or_none()
    if confidential is not False:
        raise SystemExit('Use an existing non-confidential case: confidential cases never call the generator')
    examples = [row for row in load_eval_examples(args.dataset, allow_draft=True) if row.split == 'development']
    examples = examples[:args.limit] if args.limit else examples
    work = [('public', row.scope, row.question, row) for row in examples] + [('demo', s, q, e) for s, q, e in (DEMO[:args.demo_limit] if args.demo_limit else DEMO)]
    rows: list[dict] = []
    failures = {model: 0 for model in args.models}
    for number, (part, scope, question, expected) in enumerate(work, 1):
        # Question-major order: models share the same minute, so provider load affects them alike.
        for model in args.models:
            if failures[model] >= 3:
                continue
            os.environ['NOMOS_LLM_MODEL'] = model
            with emptied(documents=part == 'public', laws=part == 'public'):
                row = ask(context, args.case_id, scope, question)
            row.update(model=model, part=part, scope=scope, question=question)
            cited = cited_articles(row)
            if part == 'public':
                row.update(id=expected.id, supported=expected.supported, vocabulary=expected.vocabulary,
                           partial=bool(expected.partial), outcome=outcome(expected, row['status'], cited),
                           cites_expected_article=row['status'] == 'answered' and bool(expected.gold() & cited),
                           quotes_anchor=row['status'] == 'answered' and bool(expected.evidence_anchor)
                           and any(expected.evidence_anchor in quote for quote in quotes(row)))
            else:
                answered = row['status'] == 'answered'
                match = answered == expected['answer']
                if match and 'article' in expected:
                    match = any(article == expected['article'] for _, article in cited)
                if match and 'text' in expected:
                    match = any(expected['text'] in claim['text'] for claim in row['claims'])
                row.update(id=f'demo-{DEMO.index((scope, question, expected)) + 1}', expected=expected,
                           matches_expectation=match and row['status'] != 'error')
            failures[model] = failures[model] + 1 if row['status'] == 'error' else 0
            rows.append(row)
            print(f"{number}/{len(work)} {model} {row['status']} {row['seconds_total']}s", file=sys.stderr, flush=True)
            time.sleep(args.pause)
    stopped = [model for model, count in failures.items() if count >= 3]
    report = {'data_class': 'synthetic',
              'status': 'exploratory; draft questions and a fictitious case; legal review of claims required'
                        + (f'; INCOMPLETE for {", ".join(stopped)} (3 consecutive errors)' if stopped else ''),
              'thinking': args.thinking, 'models': args.models, 'prices_usd_per_million': PRICES,
              'dataset_partition': 'development', 'rows': rows,
              'summary': {model: summarize(rows, model) for model in args.models}}
    print(json.dumps(report['summary'], indent=2))
    print(write_report(report, args.output_dir))


if __name__ == '__main__':
    main()
