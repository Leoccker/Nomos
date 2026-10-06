"""Offline ablations: ranking and gating vary independently over fixed candidates."""
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from nomos.retrieval.eval_dataset import EvalExample, measure_hit
from nomos.retrieval.evidence_menu import build_menu
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import article_reference
from nomos.retrieval.ranking import RetrievalConfig, sufficiency


@dataclass(frozen=True)
class ExperimentPolicy:
    ordering: Literal['fusion', 'reranker']
    gate: Literal['lexical', 'passage']
    candidate_limit: int = 30
    calibration: Literal['strict', 'topical'] = 'strict'

    def __post_init__(self):
        if (self.ordering not in {'fusion','reranker'} or self.gate not in {'lexical','passage'}
                or self.candidate_limit not in (10,20,30) or self.calibration not in {'strict','topical'}
                or self.calibration == 'topical' and self.gate != 'passage'):
            raise ValueError('Invalid experiment policy')

    @property
    def name(self) -> str:
        suffix = '-topical' if self.calibration == 'topical' else ''
        return f'{self.ordering}-{self.gate}-{self.candidate_limit}{suffix}'


def order_scored(question: str, candidates: list[Candidate], pinned=frozenset()) -> list[Candidate]:
    reference = article_reference(question)
    def key(item):
        exact = reference and item.source_type == 'legislation' and item.article_ref == reference[0] and (
            reference[1] is None or item.norm == reference[1])
        return (not (bool(exact) or item.id in pinned), -(item.rerank_score if item.rerank_score is not None else float('-inf')), item.id)
    return sorted(candidates, key=key)


def policy_config(policy: ExperimentPolicy, config: RetrievalConfig) -> RetrievalConfig:
    """The runtime configuration that reproduces this policy; its gate identity binds calibrated profiles."""
    passage = policy.gate == 'passage'
    return replace(config, reranker_enabled=passage, passage_gate=passage, semantic_thresholds={},
                   reranker_reorders=policy.ordering == 'reranker', reranker_candidate_limit=policy.candidate_limit)


def evaluate_policy(example: EvalExample, candidates: list[Candidate], *,
                    policy: ExperimentPolicy, config: RetrievalConfig, pinned=frozenset()) -> dict:
    selected = candidates[:policy.candidate_limit]
    if policy.ordering == 'reranker':
        selected = order_scored(example.question, selected, pinned)
    elif pinned:
        selected = sorted(selected, key=lambda item: item.id not in pinned)
    selected = selected[:5]
    cfg = policy_config(policy, config)
    decision = sufficiency(example.question, selected, model='', revision='', scope=example.scope, config=cfg)
    hit = measure_hit(example, selected)
    matching = [item for item in selected if item.norm == example.norm and item.article_ref == example.article_ref]
    menu_hit = approved = None
    if example.supported and example.evidence_anchor:
        menu_hit = any(example.evidence_anchor in option.text for item in matching for option in build_menu(item).options)
        if policy.gate == 'passage':
            approved = any(example.evidence_anchor in option.text for item in matching for option in build_menu(item).options
                           if option.index in decision['approved_quotes'].get(item.id, []))
        else:
            approved = bool(menu_hit and decision['sufficient'])
    return {'id': example.id, 'split': example.split, 'supported': example.supported,
            'review_status': example.review_status, 'vocabulary': example.vocabulary,
            'policy': policy.name, **hit, 'menu_hit': menu_hit, 'approved_passage': approved,
            'legacy_menu_and_gate': None if menu_hit is None else bool(menu_hit and decision['sufficient']),
            'sufficient': decision['sufficient'], 'decision': decision,
            'top5_ids': [item.id for item in selected]}


def summarize(rows: list[dict]) -> dict:
    def metric(key):
        values = [row[key] for row in rows if row[key] is not None]
        return {'hits': sum(values) if values else None, 'count': len(values)}
    return {**{key: metric(key) for key in ('article_hit','passage_hit','menu_hit','approved_passage')},
            'false_passes': sum(not row['supported'] and row['sufficient'] for row in rows),
            'false_passes_by_vocabulary': dict(Counter(row['vocabulary'] for row in rows
                                                       if not row['supported'] and row['sufficient'])),
            'negatives': sum(not row['supported'] for row in rows),
            'false_abstentions': sum(row['supported'] and not row['sufficient'] for row in rows),
            'positives': sum(row['supported'] for row in rows)}


def write_report(report: dict, output_dir: Path) -> Path:
    if report.get('data_class') not in {'public','synthetic'}:
        raise ValueError('Only public or synthetic evaluation artifacts may be exported')
    def canonical(value):
        if isinstance(value, dict):
            return {k: canonical(v) for k, v in value.items() if k not in {
                'timings_seconds','created_at','seconds','latency','resources','elapsed_seconds'}}
        if isinstance(value, list): return [canonical(v) for v in value]
        return value
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode()+b'\n'
    stable = json.dumps(canonical(report), ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    output_dir.mkdir(parents=True, exist_ok=False)
    path = output_dir/'results.json'
    path.write_bytes(payload)
    (output_dir/'manifest.json').write_text(json.dumps({'schema_version':1,
        'results_sha256':sha256(payload).hexdigest(), 'decisions_sha256':sha256(stable).hexdigest()},indent=2)+'\n')
    return path
