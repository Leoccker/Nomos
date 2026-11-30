"""Second gate on public questions: sends what passed a retrieval gate to the hosted generator.

Reads a comparar_reranker report, rebuilds the same top-5 evidence and approved quotes from the
database (read-only) and records whether the generator answers with validated claims or abstains.
Public CF/ADCT text and public draft questions only; never private cases or the final test.
"""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

from sqlalchemy import text
from comparar_embeddings import CASES
from nomos.db import get_engine
from nomos.retrieval.answer import EgressPolicy, hosted_claims, verified_claims
from nomos.retrieval.eval_dataset import EvalExample, load_eval_examples, outcome, outcome_summary
from nomos.retrieval.evidence_menu import build_menu
from nomos.retrieval.experiments import write_report
from nomos.retrieval.public_candidates import _public_candidate

ROOT = Path(__file__).resolve().parents[1]
FETCH = """SELECT pc.id,pc.text,pc.content_sha256,pv.id AS source_version_id,p.urn,p.article_ref,
    n.urn AS norm_urn,ns.source_url
    FROM public_chunk pc JOIN provision_version pv ON pv.id=pc.provision_version_id
    JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
    JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
    WHERE pc.index_id=CAST(:index AS uuid) AND pc.id=ANY(CAST(:ids AS uuid[]))
      AND pv.source_status='texto_consolidado'"""


def summarize(rows: list[dict]) -> dict:
    positives = [row for row in rows if row['supported']]
    negatives = [row for row in rows if not row['supported']]
    answered = lambda row: row['status'] == 'answered'
    return {'positives': len(positives), 'answered': sum(map(answered, positives)),
            'answered_citing_expected_article': sum(answered(row) and row['cites_expected_article'] for row in positives),
            'answered_quoting_anchor': sum(answered(row) and row['quotes_anchor'] for row in positives),
            'negatives': len(negatives), 'negatives_answered': sum(map(answered, negatives)),
            'negatives_answered_by_vocabulary': {vocabulary: sum(answered(row) for row in negatives if row['vocabulary'] == vocabulary)
                                                 for vocabulary in sorted({row['vocabulary'] for row in negatives})},
            'errors': sum(row['status'] == 'error' for row in rows), 'outcomes': outcome_summary(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True, help='results.json or results.json.gz from comparar_reranker')
    parser.add_argument('--policy', default='reranker-passage-30-topical')
    parser.add_argument('--partitions', nargs='+', default=['development', 'exploratory'],
                        choices=['development', 'calibration', 'exploratory'])
    parser.add_argument('--dataset', type=Path, default=ROOT/'backend/data/eval/review_queue.json')
    parser.add_argument('--allow-draft', action='store_true')
    parser.add_argument('--pause', type=float, default=4.0, help='Seconds between generator calls')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    raw = args.report.read_bytes()
    report = json.loads(gzip.decompress(raw) if args.report.suffix == '.gz' else raw)
    if report.get('data_class') != 'public':
        raise ValueError('Only public comparator reports can be sent to a hosted generator')
    examples = {row.id: row for row in load_eval_examples(args.dataset, allow_draft=args.allow_draft)}
    examples.update({f'exploratory-{n}': EvalExample(f'exploratory-{n}', 'development', question, True, norm=norm,
                                                      article_ref=article, evidence_anchor=anchor, review_status='draft')
                     for n, (question, norm, article, anchor) in enumerate(CASES, 1)})
    menus = {entry['id']: {candidate['id']: candidate['menu']['text_sha256'] for candidate in entry['candidates']}
             for entry in report['scores']}
    selected = [row for row in report['rows'] if row['policy'] == args.policy and row['partition'] in args.partitions]
    if not selected:
        raise ValueError('No rows for this policy and partitions')
    policy = EgressPolicy(confidential=False, approved=os.environ.get('NOMOS_HOSTED_EGRESS_APPROVED') == 'true')
    output = []; failures = 0; stopped = False
    with get_engine().begin() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        for number, row in enumerate(selected, 1):
            example = examples[row['id']]
            entry = {'id': row['id'], 'partition': row['partition'], 'supported': row['supported'],
                     'vocabulary': row['vocabulary'], 'retrieval_sufficient': row['sufficient'],
                     'status': 'insufficient_basis', 'claims': [], 'cites_expected_article': False, 'quotes_anchor': False}
            cited = set()
            if row['sufficient']:
                fetched = conn.execute(text(FETCH), {'index': report['index']['id'], 'ids': row['top5_ids']}).mappings().all()
                by_id = {str(item.id): _public_candidate(item) for item in fetched}
                evidence = [by_id[key] for key in row['top5_ids']]
                for item in evidence:
                    # The evidence must be the exact text the report scored, or the comparison is void.
                    if build_menu(item).text_sha256 != menus[row['id']][item.id]:
                        raise ValueError(f'{row["id"]}: evidence text changed since the report')
                    approved = row['decision'].get('approved_quotes')
                    item.approved_quote_indices = None if approved is None else tuple(approved.get(item.id, ()))
                try:
                    claims = verified_claims(hosted_claims(example.question, evidence, policy), evidence)
                    cited = {(by_id[ref['evidence_id']].norm, by_id[ref['evidence_id']].article_ref)
                             for claim in claims for ref in claim['references']}
                    entry.update(status='answered' if claims else 'no_supported_claims', claims=claims,
                                 cites_expected_article=bool(example.gold() & cited),
                                 quotes_anchor=bool(example.evidence_anchor) and any(
                                     example.evidence_anchor in ref['quote'] for claim in claims for ref in claim['references']))
                except Exception as error:
                    entry.update(status='error', error=type(error).__name__,
                                 http_status=getattr(getattr(error, 'response', None), 'status_code', None))
                failures = failures + 1 if entry['status'] == 'error' else 0
                time.sleep(args.pause)
            entry.update(partial=bool(example.partial), outcome=outcome(example, entry['status'], cited))
            output.append(entry)
            print(f'Generated {number}/{len(selected)} {entry["status"]}', file=sys.stderr, flush=True)
            if failures >= 3:
                # Free-tier quota or outage: stop instead of burning the remaining questions.
                stopped = True
                break
    result = {'data_class': 'public', 'status': 'exploratory; drafts; legal review of claims required'
              + ('; INCOMPLETE: stopped after 3 consecutive generator errors' if stopped else ''),
              'source_report_sha256': sha256(raw).hexdigest(), 'policy': args.policy,
              'generator': {'provider': os.environ.get('NOMOS_LLM_PROVIDER', ''), 'model': os.environ.get('NOMOS_LLM_MODEL', '')},
              'rows': output, 'summary': {partition: summarize([row for row in output if row['partition'] == partition])
                                          for partition in args.partitions}}
    print(write_report(result, args.output_dir))


if __name__ == '__main__':
    main()
