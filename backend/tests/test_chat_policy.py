"""Stage 7: the evaluated passage policy is selected by scope and bound to its calibrated profile."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch
from uuid import UUID

from nomos.retrieval.embedding_client import Embeddings
from nomos.retrieval.hybrid import policy_name, retrieve
from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import RetrievalConfig, gate_policy, passage_profile, sufficiency
from nomos.retrieval.reranker import Scores, score_options
from nomos.security.context import RequestContext

TEXT = 'A proposta será aprovada por três quintos dos membros de cada Casa do Congresso.'


def items(count=7):
    return [Candidate(f'c{i}', 'legislation', 'v', 'h', f'{TEXT} ({i})', 'CF', norm='cf', article_ref='60')
            for i in range(count)]


def scored(score=4.0, revision='fixed'):
    with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('local', revision, [score])):
        return score_options('Qual o quórum da emenda?', items(1))


class Result:
    def scalar_one_or_none(self):
        return 'index'

    def mappings(self):
        return self

    def all(self):
        return []


@contextmanager
def transaction(**kwargs):
    class Connection:
        def execute(self, statement, params):
            return Result()
    yield Connection()


def run(config, scope='public', fused=None, score=4.0):
    with patch('nomos.retrieval.hybrid.transaction', transaction), \
         patch('nomos.retrieval.hybrid.require_case'), \
         patch('nomos.retrieval.hybrid._ensure_private_vectors'), \
         patch('nomos.retrieval.hybrid.embed', return_value=Embeddings('e5', 'fixed', [[1.0]])), \
         patch('nomos.retrieval.hybrid.fuse', return_value=fused or items()), \
         patch('nomos.retrieval.reranker.score_passages',
               side_effect=lambda question, passages: Scores('local', 'fixed', [score] * len(passages))) as scorer:
        found, meta = retrieve(RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2),
                               'Qual o quórum da emenda?', scope=scope, config=config)
    return found, meta, scorer


class ProfileBindingTests(unittest.TestCase):
    def test_only_a_profile_calibrated_for_this_policy_opens_the_gate(self):
        base = RetrievalConfig(reranker_enabled=True, passage_gate=True)
        good = RetrievalConfig(reranker_enabled=True, passage_gate=True,
                               reranker_thresholds={'local@fixed': {'public': passage_profile(base, 3)}})
        legacy = RetrievalConfig(reranker_enabled=True, passage_gate=True,
                                 reranker_thresholds={'local@fixed': {'public': 3}})
        other = RetrievalConfig(reranker_enabled=True, passage_gate=True, reranker_reorders=False)
        mismatch = RetrievalConfig(reranker_enabled=True, passage_gate=True,
                                   reranker_thresholds={'local@fixed': {'public': passage_profile(other, 3)}})
        decide = lambda config, revision='fixed': sufficiency('Qual o quórum da emenda?', scored(revision=revision),
                                                              model='', revision='', scope='public', config=config)
        self.assertTrue(decide(good)['sufficient'])
        self.assertTrue(decide(good)['calibrated_profile'])
        for config, revision in ((legacy, 'fixed'), (mismatch, 'fixed'), (good, 'other-revision')):
            decision = decide(config, revision)
            self.assertFalse(decision['sufficient'])
            self.assertFalse(decision['calibrated_profile'])

    def test_policy_identity_ignores_thresholds_and_scopes_but_not_ordering(self):
        base = RetrievalConfig()
        self.assertEqual(gate_policy(base), gate_policy(RetrievalConfig(reranker_scopes={'public'},
                                                                        reranker_thresholds={'x@y': {'public': 1}})))
        self.assertNotEqual(gate_policy(base), gate_policy(RetrievalConfig(reranker_reorders=False)))
        self.assertNotEqual(gate_policy(base), gate_policy(RetrievalConfig(quote_rule=True)))

    def test_new_options_keep_the_default_fingerprint_and_parse_from_env(self):
        self.assertNotIn('reranker_order', RetrievalConfig().identity())
        self.assertNotIn('reranker_scopes', RetrievalConfig().identity())
        self.assertEqual(RetrievalConfig(reranker_scopes=['public']).identity()['reranker_scopes'], ['public'])
        with self.assertRaises(ValueError):
            RetrievalConfig(reranker_scopes={'everything'})
        with patch.dict(os.environ, {'NOMOS_RERANKER_SCOPES': 'public', 'NOMOS_RERANKER_REORDER': 'false',
                                     'NOMOS_RERANKER_PASSAGE_GATE': 'true'}):
            config = RetrievalConfig.from_env()
        self.assertEqual((config.reranker_scopes, config.reranker_reorders, config.passage_gate),
                         (frozenset({'public'}), False, True))


class RuntimeSelectionTests(unittest.TestCase):
    def test_scope_not_selected_keeps_the_default_gate(self):
        config = RetrievalConfig(reranker_enabled=True, passage_gate=True, reranker_scopes={'public'})
        found, meta, scorer = run(config, scope='all')
        scorer.assert_not_called()
        self.assertEqual(meta['retrieval_policy'], 'lexical-semantic')
        self.assertTrue(all(item.approved_quote_indices is None for item in found))
        _, meta, scorer = run(config, scope='public')
        scorer.assert_called_once()
        self.assertEqual(meta['retrieval_policy'], 'passage-gate-reranked')
        self.assertFalse(meta['sufficient'])  # selected scope without a calibrated profile abstains

    def test_fusion_order_scores_only_the_evidence_and_restricts_generation_to_approved_quotes(self):
        base = RetrievalConfig(reranker_enabled=True, passage_gate=True, reranker_reorders=False)
        config = RetrievalConfig(reranker_enabled=True, passage_gate=True, reranker_reorders=False,
                                 reranker_thresholds={'local@fixed': {'public': passage_profile(base, 3)}})
        found, meta, scorer = run(config)
        self.assertEqual(len(scorer.call_args.args[1]), 5)
        self.assertEqual([item.id for item in found[:7]], [f'c{i}' for i in range(7)])
        self.assertEqual(meta['retrieval_policy'], 'passage-gate-fusion-order')
        self.assertTrue(meta['sufficient'])
        self.assertEqual([item.approved_quote_indices for item in found[:5]], [(0,)] * 5)
        self.assertIsNone(found[5].approved_quote_indices)
        _, low, _ = run(config, score=1.0)
        self.assertFalse(low['sufficient'])

    def test_policy_names(self):
        self.assertEqual(policy_name(RetrievalConfig()), 'lexical-semantic')
        self.assertEqual(policy_name(RetrievalConfig(reranker_enabled=True)), 'reranker-candidate')


class ContextualPathTests(unittest.TestCase):
    def test_contextual_questions_never_use_the_reranker_profile(self):
        import nomos.api.chat as chat
        meta = {'counts': {'case_document': 0}, 'embedding_model': 'e5', 'embedding_revision': 'fixed',
                'coverage': 0.0, 'retrieval_policy': 'lexical-semantic'}

        @contextmanager
        def chat_transaction(**kwargs):
            class Connection:
                def execute(self, statement, params=None):
                    class Row:
                        def scalar_one_or_none(self):
                            return False
                    return Row()
            yield Connection()

        with patch.dict(os.environ, {'NOMOS_RERANKER_ENABLED': 'true', 'NOMOS_RERANKER_PASSAGE_GATE': 'true'}), \
             patch.object(chat, 'transaction', chat_transaction), patch.object(chat, 'require_case'), \
             patch.object(chat, 'audit'), patch.object(chat, 'encrypt', return_value=b''), \
             patch.object(chat, 'case_context_intent', return_value='summary'), \
             patch.object(chat, 'retrieve', return_value=([], meta)) as retrieval:
            result = chat._ask(UUID(int=2), chat.Ask(question='Explique o caso', scope='all'),
                               RequestContext(UUID(int=1), UUID(int=0)))
        self.assertFalse(retrieval.call_args.kwargs['config'].reranker_enabled)
        self.assertEqual(result['retrieval']['retrieval_policy'], 'contextual-lexical-semantic')
