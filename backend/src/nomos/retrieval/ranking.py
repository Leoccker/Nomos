"""Shared fusion and model-bound sufficiency for runtime and evaluation."""

from dataclasses import asdict, dataclass, field, replace
import hashlib
import json
import math
import os

from nomos.retrieval.models import Candidate
from nomos.retrieval.evidence_menu import build_menu
from nomos.retrieval.glossary import load_glossary, match_terms
from nomos.retrieval.query import article_reference, contains_expression, coverage, quoted_expressions


ALL_SCOPES = frozenset({"public", "case", "all"})
# Measured on 209 questions over the whole corpus: 92% of the answerable and 10% of the others pass (word coverage: 74%, 36%).
LAW_SIMILARITY = {"gemini-embedding-2@768d": 0.70}
# Measured on two fictitious cases (scripts/avaliar_confidencial.py): 33 of 36 answerable and no off-topic question pass.
# It does not tell apart a question about the case that its documents leave unanswered.
DOCUMENT_SIMILARITY = {"gemini-embedding-2@768d": 0.58}


@dataclass(frozen=True)
class RetrievalConfig:
    rrf_k: int = 60
    lexical_weight: float = 1.0
    vector_weight: float = 1.0
    conjunctive: bool = True
    article_limit: int = 30
    lexical_threshold: float = 0.60
    lexical_floor: float = 0.10
    semantic_thresholds: dict[str, dict[str, float]] = field(default_factory=dict)
    # Under a measured model, laws pass by similarity and case documents by similarity or word coverage, which still
    # finds a bare name or number; other models keep word coverage.
    law_similarity: dict[str, float] = field(default_factory=lambda: dict(LAW_SIMILARITY))
    document_similarity: dict[str, float] = field(default_factory=lambda: dict(DOCUMENT_SIMILARITY))
    passage_gate: bool = False
    reranker_enabled: bool = False
    # Numeric profiles serve the legacy candidate gate; the passage gate needs {"threshold", "policy"}.
    reranker_thresholds: dict[str, dict[str, float | dict]] = field(default_factory=dict)
    reranker_candidate_limit: int = 30
    reranker_reorders: bool = True
    reranker_scopes: frozenset[str] = ALL_SCOPES
    glossary_enabled: bool = False
    glossary_weight: float = 1.0
    glossary_pin: bool = False
    glossary_meaning: bool = False
    glossary_approval: bool = False
    quote_rule: bool = False

    def __post_init__(self):
        for name in ("lexical_weight", "vector_weight", "lexical_threshold", "lexical_floor", "glossary_weight"):
            object.__setattr__(self, name, float(getattr(self, name)))
        object.__setattr__(self, "reranker_scopes", frozenset(self.reranker_scopes))
        if self.rrf_k < 0 or self.article_limit < 1:
            raise ValueError("Invalid fusion limits")
        if not self.reranker_scopes <= ALL_SCOPES or not isinstance(self.reranker_reorders, bool):
            raise ValueError("Invalid reranker scopes or ordering")
        if type(self.reranker_candidate_limit) is not int or self.reranker_candidate_limit not in (10, 20, 30):
            raise ValueError("Reranker candidate limit must be 10, 20 or 30")
        if not all(isinstance(value, bool) for value in (self.glossary_enabled, self.glossary_pin,
                                                         self.glossary_meaning, self.glossary_approval, self.quote_rule)):
            raise ValueError("Glossary and quote flags must be booleans")
        if (self.glossary_pin or self.glossary_meaning or self.glossary_approval) and not self.glossary_enabled:
            raise ValueError("Glossary options require glossary_enabled")
        for value in (self.lexical_weight, self.vector_weight, self.glossary_weight):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Fusion weights must be positive and finite")
        for value in (self.lexical_threshold, self.lexical_floor):
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("Invalid lexical threshold")
        if not isinstance(self.semantic_thresholds, dict):
            raise ValueError("Semantic thresholds must be an object")
        for identity, scopes in self.semantic_thresholds.items():
            if "@" not in identity or not isinstance(scopes, dict):
                raise ValueError("Semantic thresholds require model@revision and scope")
            for scope, value in scopes.items():
                if (scope not in {"public", "case", "all"} or not isinstance(value, (int, float))
                        or not math.isfinite(value) or not -1 <= value <= 1):
                    raise ValueError("Invalid semantic threshold")
        if not isinstance(self.reranker_thresholds, dict):
            raise ValueError("Reranker thresholds must be an object")
        for identity, scopes in self.reranker_thresholds.items():
            if not isinstance(identity, str) or "@" not in identity or not isinstance(scopes, dict):
                raise ValueError("Reranker thresholds require model@revision and scope")
            for scope, value in scopes.items():
                threshold = value.get("threshold") if isinstance(value, dict) else value
                if (scope not in ALL_SCOPES or type(threshold) not in {int, float} or not math.isfinite(threshold)
                        or isinstance(value, dict) and not isinstance(value.get("policy"), str)):
                    raise ValueError("Invalid reranker threshold")

    @classmethod
    def from_env(cls):
        return cls(rrf_k=int(os.environ.get("NOMOS_RRF_K", "60")),
                   lexical_weight=float(os.environ.get("NOMOS_RRF_LEXICAL_WEIGHT", "1")),
                   vector_weight=float(os.environ.get("NOMOS_RRF_VECTOR_WEIGHT", "1")),
                   conjunctive=os.environ.get("NOMOS_FTS_CONJUNCTIVE", "true").lower() == "true",
                   article_limit=int(os.environ.get("NOMOS_ARTICLE_CHUNK_LIMIT", "30")),
                   lexical_threshold=float(os.environ.get("NOMOS_COVERAGE_THRESHOLD", "0.60")),
                   lexical_floor=float(os.environ.get("NOMOS_SEMANTIC_LEXICAL_FLOOR", "0.10")),
                   semantic_thresholds=json.loads(os.environ.get("NOMOS_SEMANTIC_THRESHOLDS", "{}")),
                   reranker_enabled=os.environ.get("NOMOS_RERANKER_ENABLED", "false").lower() == "true",
                   reranker_thresholds=json.loads(os.environ.get("NOMOS_RERANKER_THRESHOLDS", "{}")),
                   reranker_candidate_limit=int(os.environ.get("NOMOS_RERANKER_CANDIDATE_LIMIT", "30")),
                   passage_gate=os.environ.get("NOMOS_RERANKER_PASSAGE_GATE", "false").lower() == "true",
                   reranker_reorders=os.environ.get("NOMOS_RERANKER_REORDER", "true").lower() == "true",
                   reranker_scopes=frozenset(value.strip() for value in os.environ.get(
                       "NOMOS_RERANKER_SCOPES", "public,case,all").split(",") if value.strip()),
                   glossary_enabled=os.environ.get("NOMOS_GLOSSARY_ENABLED", "false").lower() == "true",
                   glossary_weight=float(os.environ.get("NOMOS_GLOSSARY_WEIGHT", "1")),
                   glossary_pin=os.environ.get("NOMOS_GLOSSARY_PIN", "false").lower() == "true",
                   glossary_meaning=os.environ.get("NOMOS_GLOSSARY_MEANING", "false").lower() == "true",
                   glossary_approval=os.environ.get("NOMOS_GLOSSARY_APPROVAL", "false").lower() == "true",
                   quote_rule=os.environ.get("NOMOS_QUOTE_RULE", "false").lower() == "true")

    def identity(self) -> dict:
        # The budget keeps its historical key and newer options only appear when they differ
        # from the default, so the default fingerprint stays unchanged.
        fields = asdict(self)
        if not fields.pop("reranker_reorders"):
            fields["reranker_order"] = "fusion"
        if (scopes := fields.pop("reranker_scopes")) != ALL_SCOPES:
            fields["reranker_scopes"] = sorted(scopes)
        enabled, weight = fields.pop("glossary_enabled"), fields.pop("glossary_weight")
        pin, meaning = fields.pop("glossary_pin"), fields.pop("glossary_meaning")
        approval = fields.pop("glossary_approval")
        for name in ("law_similarity", "document_similarity"):
            if not fields[name]:
                fields.pop(name)
        if fields.pop("quote_rule"):
            fields["quote_rule"] = "quoted-expression-v1"
        if enabled:
            glossary = load_glossary()
            fields["glossary"] = {"version": glossary.version, "sha256": glossary.sha256, "weight": weight, "pin": pin,
                                  "meaning": meaning, **({"approval": True} if approval else {})}
        settings = {"version": "weighted-rrf-sufficiency-v3", "evidence_limit": 5,
                    "reranker_candidates": fields.pop("reranker_candidate_limit"), "reranker_quotes_per_candidate": 6,
                    "retrieval_tiebreak": "similarity_then_chunk_id", **fields}
        fingerprint = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
        return {"sha256": fingerprint, **settings}


def gate_policy(config: RetrievalConfig) -> str:
    """Identity of the passage decision a threshold was calibrated for; thresholds never transfer across it."""
    neutral = replace(config, reranker_enabled=True, passage_gate=True, reranker_thresholds={},
                      semantic_thresholds={}, law_similarity={}, document_similarity={}, reranker_scopes=ALL_SCOPES)
    return neutral.identity()["sha256"][:16]


def passage_profile(config: RetrievalConfig, threshold: float, **metadata) -> dict:
    return {"threshold": threshold, "policy": gate_policy(config), **metadata}


def fuse(lexical: list[Candidate], dense: list[Candidate], *, exact=(), precise=(), glossary=(),
         config: RetrievalConfig | None = None, reference=None) -> list[Candidate]:
    config = config or RetrievalConfig()
    ranked: dict[str, Candidate] = {}
    for item in exact:
        ranked.setdefault(item.id, replace(item, score=0.0)).score += 1.0
    lists = [(lexical, config.lexical_weight), (dense, config.vector_weight)]
    if config.conjunctive:
        lists.append((precise, config.lexical_weight))
    if config.glossary_enabled:
        lists.append((glossary, config.glossary_weight))
    for items, weight in lists:
        ranks: dict[str, int] = {}
        for item in items:
            rank = ranks.get(item.source_type, 0) + 1
            ranks[item.source_type] = rank
            current = ranked.setdefault(item.id, replace(item, score=0.0))
            current.score += weight / (config.rrf_k + rank)
            if item.similarity is not None:
                current.similarity = item.similarity
    results = []
    counts: dict[tuple, int] = {}
    # Opposite ranks in two lists tie often, and ids are random: the vector decides before them.
    for item in sorted(ranked.values(), key=lambda value: (-value.score, -(value.similarity or 0.0), value.id)):
        if item.source_type == "legislation":
            key = (item.norm, item.article_ref, item.source_version_id)
            explicit = reference and item.article_ref == reference[0] and (
                reference[1] is None or item.norm == reference[1])
            if not explicit and counts.get(key, 0) >= config.article_limit:
                continue
            counts[key] = counts.get(key, 0) + 1
        results.append(item)
    return results


def sufficiency(query: str, candidates: list[Candidate], *, model: str, revision: str,
                scope: str, config: RetrievalConfig) -> dict:
    evidence = candidates[:5]
    reference = article_reference(query)
    required = reference is not None and (reference[1] is not None or
               any(item.source_type == "legislation" for item in evidence))
    matched = not required or any(item.source_type == "legislation" and item.article_ref == reference[0]
                                 and (reference[1] is None or item.norm == reference[1]) for item in evidence)
    if required:
        evidence = [item for item in evidence if item.source_type == "legislation"
                    and item.article_ref == reference[0] and (reference[1] is None or item.norm == reference[1])]
    lexical = coverage(query, evidence, window=5)
    if config.reranker_enabled and config.passage_gate:
        approved = {}
        values = []
        policy = gate_policy(config)
        # A quoted expression found verbatim in an option is direct evidence, whatever its score;
        # so is the statutory anchor of a glossary term the question uses, in the article the glossary names.
        expressions = quoted_expressions(query) if config.quote_rule else []
        anchors = [(provision.norm, provision.article_ref, provision.anchor)
                   for entry in match_terms(query, load_glossary()) for provision in entry.provisions
                   ] if config.glossary_approval else []
        calibrated = False
        for item in evidence:
            menu = build_menu(item)
            for passage in item.passage_scores:
                if (passage.candidate_id != item.id or not 0 <= passage.quote_index < len(menu.options)
                        or menu.options[passage.quote_index].sha256 != passage.quote_sha256
                        or not math.isfinite(passage.score)):
                    raise ValueError('Passage score does not match literal menu')
                values.append(passage.score)
                profile = config.reranker_thresholds.get(f'{passage.model}@{passage.revision}', {}).get(scope)
                # Without a profile calibrated for this exact policy, the selected scope abstains.
                if not isinstance(profile, dict) or profile['policy'] != policy:
                    continue
                calibrated = True
                option = menu.options[passage.quote_index].text
                if (passage.score >= profile['threshold'] or contains_expression(option, expressions)
                        or any(item.norm == norm and item.article_ref == ref and anchor in option
                               for norm, ref, anchor in anchors)):
                    approved.setdefault(item.id, []).append(passage.quote_index)
        return {'coverage': lexical if matched else 0.0, 'semantic_similarity': None,
                'semantic_threshold': None, 'explicit_article_match': bool(matched),
                'gate': 'reranker-passage-v2', 'gate_policy': policy, 'calibrated_profile': calibrated,
                'approved_quotes': approved,
                'reranker_score': max(values, default=None), 'sufficient': bool(matched and approved),
                'reason': 'approved_quote' if matched and approved else 'no_eligible_quote'}
    if config.reranker_enabled:
        scored = [item for item in evidence if item.rerank_score is not None and math.isfinite(item.rerank_score)]
        passed = [item for item in scored if isinstance(threshold := config.reranker_thresholds.get(
            f"{item.rerank_model}@{item.rerank_revision}", {}).get(scope), (int, float))
            and item.rerank_score >= threshold]
        return {"coverage": lexical if matched else 0.0, "semantic_similarity": None,
                "semantic_threshold": None, "explicit_article_match": bool(matched),
                "gate": "reranker-passage-v1", "reranker_score": max(
                    (item.rerank_score for item in scored), default=None),
                "sufficient": bool(matched and passed)}
    laws = [item for item in evidence if item.source_type == "legislation"]
    documents = [item for item in evidence if item.source_type != "legislation"]
    document_threshold = config.document_similarity.get(f"{model}@{revision}")
    similar_document = document_threshold is not None and any(
        item.similarity is not None and math.isfinite(item.similarity) and item.similarity >= document_threshold
        for item in documents)
    law_threshold = config.law_similarity.get(f"{model}@{revision}")
    by_similarity = law_threshold is not None and laws and not required
    similarities = [item.similarity for item in (laws if by_similarity else evidence) if item.similarity is not None
                    and math.isfinite(item.similarity)]
    similarity = max(similarities, default=None)
    if by_similarity:
        # With thousands of articles some always share words with the question, so words no longer show support.
        approved = [source for source, passed in (
            ("legislation", similarity is not None and similarity >= law_threshold),
            ("case_document", similar_document
             or documents and coverage(query, documents, window=5) >= config.lexical_threshold)) if passed]
        return {"coverage": lexical, "semantic_similarity": similarity, "semantic_threshold": law_threshold,
                "explicit_article_match": True, "approved_sources": approved, "sufficient": bool(approved)}
    threshold = config.semantic_thresholds.get(f"{model}@{revision}", {}).get(scope)
    semantic = (threshold is not None and similarity is not None and similarity >= threshold
                and lexical >= config.lexical_floor)
    return {"coverage": lexical if matched else 0.0, "semantic_similarity": similarity,
            "semantic_threshold": document_threshold if similar_document else threshold, "explicit_article_match": bool(matched),
            "sufficient": bool(evidence and matched and (lexical >= config.lexical_threshold or semantic or similar_document))}
