"""Development/calibration inputs only; absence of an anchor is not a passage hit."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from nomos.retrieval.models import Candidate


@dataclass(frozen=True)
class EvalExample:
    id: str
    split: str
    question: str
    supported: bool
    scope: str = 'public'
    vocabulary: str = 'unlabelled'
    group_id: str = ''
    review_status: str = 'legacy'
    norm: str | None = None
    article_ref: str | None = None
    evidence_anchor: str | None = None
    alternatives: tuple[tuple[str, str], ...] = ()  # other articles that also answer a positive
    partial: tuple[tuple[str, str], ...] = ()  # articles that answer part of a negative

    def gold(self) -> set[tuple[str, str]]:
        return {(self.norm, self.article_ref), *self.alternatives} if self.supported else set()


ABSTAINED = {'insufficient_basis', 'no_supported_claims'}


def outcome(example: EvalExample, status: str, cited: set) -> str:
    """acerto, parcial, abstencao, erro, or falha (technical failure, including the evidence-only fallback)."""
    if status != 'answered':
        return 'abstencao' if status in ABSTAINED else 'falha'
    if example.supported:
        return 'acerto' if example.gold() & cited else 'erro'
    return 'parcial' if set(example.partial) & cited else 'erro'


def outcome_summary(rows: list[dict]) -> dict:
    """Outcome counts per kind; rows carry supported, partial and outcome."""
    kinds = {}
    for row in rows:
        kind = 'positivas' if row['supported'] else 'negativas_parciais' if row['partial'] else 'negativas'
        kinds.setdefault(kind, Counter())[row['outcome']] += 1
    return {kind: {**counts, 'total': sum(counts.values()),
                   'taxa_abstencao': round(counts['abstencao'] / sum(counts.values()), 3)}
            for kind, counts in kinds.items()}


def _refs(row: dict, field: str) -> tuple[tuple[str, str], ...]:
    values = row.get(field) or []
    if not isinstance(values, list) or not all(isinstance(v, dict) and v.get('norm') and v.get('article_ref') for v in values):
        raise ValueError(f'Invalid {field}')
    return tuple((v['norm'], v['article_ref']) for v in values)


def validate_groups(rows: list[dict]) -> None:
    groups = {}
    for row in rows:
        keys = [('group', row['group_id'])] if row.get('group_id') else []
        if row.get('supported') and row.get('norm') and row.get('article_ref'):
            keys.append(('source', row['norm'], row['article_ref']))
            keys += [('source', *ref) for ref in row.get('alternatives') or _refs(row, 'alternative_refs')]
        for key in keys:
            if groups.setdefault(key, row['split']) != row['split']:
                raise ValueError(f'Evaluation group crosses partitions: {key}')


def load_eval_examples(path: Path, *, allow_draft: bool = False) -> list[EvalExample]:
    if path.suffix == '.enc' or 'final' in path.stem.lower():
        raise ValueError('Final evaluation is not available to tuning tools')
    data = json.loads(path.read_text(encoding='utf-8'))
    legacy = isinstance(data, dict) and 'examples' not in data
    if legacy:
        if set(data) - {'development', 'calibration'}:
            raise ValueError('Only development/calibration partitions are accepted')
        rows = [dict(row, split=split) for split, values in data.items() for row in values]
    else:
        rows = data.get('examples', []) if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        raise ValueError('Evaluation examples are missing')
    normalized = []
    for row in rows:
        split = row.get('split', path.stem)
        supported = row.get('supported', bool(row.get('article_ref')) if legacy else None)
        status = row.get('review_status', 'legacy' if legacy else 'draft')
        anchor = row.get('evidence_anchor') or row.get('snippet') or None
        question = row.get('question', '').strip()
        if split not in {'development', 'calibration'} or type(supported) is not bool or not question:
            raise ValueError('Invalid evaluation example or partition')
        if status not in {'approved', 'draft', 'legacy'} or (status == 'legacy' and not legacy):
            raise ValueError('Invalid review status')
        if status == 'draft' and not allow_draft:
            raise ValueError('Draft examples require --allow-draft')
        if status == 'approved' and (not row.get('reviewed_by') or not row.get('reviewed_at') or
                supported and not all((row.get('norm'), row.get('article_ref'), anchor))):
            raise ValueError('Approved examples require review identity and positive anchors')
        if not supported and any((row.get('norm'), row.get('article_ref'), anchor)):
            raise ValueError('Negative example cannot have a gold source')
        alternatives, partial = _refs(row, 'alternative_refs'), _refs(row, 'partial_refs')
        if alternatives and not supported or partial and supported:
            raise ValueError('Alternative sources belong to positives; partial sources to negatives')
        scope = row.get('scope', 'public')
        if scope not in {'public', 'case', 'all'}:
            raise ValueError('Invalid scope')
        normalized.append(EvalExample(
            id=row.get('id') or 'legacy-' + sha256(f'{split}:{question}'.encode()).hexdigest()[:16],
            split=split, question=question, supported=supported, scope=scope,
            vocabulary=row.get('vocabulary', 'unlabelled'), group_id=row.get('group_id', ''),
            review_status=status, norm=row.get('norm'), article_ref=row.get('article_ref'), evidence_anchor=anchor,
            alternatives=alternatives, partial=partial))
    if len({row.id for row in normalized}) != len(normalized):
        raise ValueError('Duplicate evaluation ID')
    validate_groups([vars(row) for row in normalized])
    return normalized


def measure_hit(example: EvalExample, candidates: list[Candidate]) -> dict:
    if not example.supported:
        return {'article_hit': None, 'passage_hit': None}
    matches = [item for item in candidates if (item.norm, item.article_ref) in example.gold()]
    return {'article_hit': bool(matches), 'passage_hit': (
        any(example.evidence_anchor in item.citable_text() for item in matches) if example.evidence_anchor else None)}
