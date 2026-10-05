"""Opt-in evaluation trace. The serialized form contains identities, never source text."""
from dataclasses import dataclass, field
from nomos.retrieval.models import Candidate


@dataclass
class RetrievalTrace:
    stages: dict[str, list[Candidate]] = field(default_factory=dict, repr=False)
    menus: dict[str, list[str]] = field(default_factory=dict, repr=False)
    timings: dict[str, float] = field(default_factory=dict)
    decision: dict = field(default_factory=dict)

    def record(self, stage: str, items: list[Candidate]) -> None:
        self.stages[stage] = list({item.id: item for item in items}.values())

    def record_menu(self, items: list[Candidate], menus: dict[str, list[str]]) -> None:
        self.record('menu', items)
        self.menus = menus

    def first_loss(self, norm: str, article: str, anchor: str | None, *, approved: bool) -> str | None:
        if not anchor:
            return None
        for stage in ('initial', 'reranker_input', 'top5', 'menu'):
            matches = [item for item in self.stages.get(stage, []) if item.norm == norm and item.article_ref == article]
            if stage == 'menu':
                hit = any(anchor in quote for item in matches for quote in self.menus.get(item.id, []))
            else:
                hit = any(anchor in item.citable_text() for item in matches)
            if not hit:
                return stage
        return None if approved else 'gate'

    def to_dict(self) -> dict:
        return {'stages': {name: [{'id': item.id, 'sha256': item.content_sha256,
                                  'version': item.source_version_id} for item in items]
                           for name, items in self.stages.items()},
                'timings_seconds': self.timings, 'decision': self.decision}
