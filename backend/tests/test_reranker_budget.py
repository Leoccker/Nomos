from dataclasses import replace
import os
import unittest
from unittest.mock import patch
from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import RetrievalConfig
from nomos.retrieval.reranker import rerank, Scores

TEXT = 'A educação é direito de todos e dever do Estado e da família.'


def candidates(count, article='5'):
    return [Candidate(f'{i:02}', 'legislation', 'v', 'h', TEXT + str(i), 'CF', norm='cf', article_ref=article)
            for i in range(count)]


class BudgetTests(unittest.TestCase):
    def test_budget_controls_scoring_and_identity(self):
        items = candidates(35)
        cfg = RetrievalConfig(reranker_candidate_limit=10)
        with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('m', 'r', [1] * 10)) as scorer:
            ranked = rerank('educação', items, limit=cfg.reranker_candidate_limit)
        self.assertEqual(len(ranked), 10)
        self.assertEqual(len(scorer.call_args.args[1]), 10)
        self.assertTrue(all(not item.passage_scores for item in items))
        self.assertNotEqual(cfg.identity()['sha256'], replace(cfg, reranker_candidate_limit=30).identity()['sha256'])
        for bad in (0, 11, True):
            with self.assertRaises(ValueError):
                RetrievalConfig(reranker_candidate_limit=bad)

    def test_default_fingerprint_keeps_historical_shape(self):
        identity = RetrievalConfig().identity()
        self.assertEqual(identity['reranker_candidates'], 30)
        self.assertNotIn('reranker_candidate_limit', identity)
        self.assertEqual(RetrievalConfig(reranker_candidate_limit=20).identity()['reranker_candidates'], 20)

    def test_budget_order_is_deterministic_and_drops_tail(self):
        items = candidates(25)
        with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('m', 'r', [0.5] * 20)):
            first = [item.id for item in rerank('educação', items, limit=20)]
            second = [item.id for item in rerank('educação', list(reversed(items[:20])) + items[20:], limit=20)]
        self.assertEqual(first, sorted(first))
        self.assertEqual(first, [f'{i:02}' for i in range(20)])
        self.assertEqual(second, first)

    def test_explicit_article_stays_first_inside_budget(self):
        items = [replace(candidates(1, '14')[0], id='zz')] + candidates(11)
        scores = [-5.0] + [9.0] * 9
        with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('m', 'r', scores)):
            ranked = rerank('O que diz o art. 14?', items, limit=10)
        self.assertEqual(ranked[0].id, 'zz')
        self.assertEqual(len(ranked), 10)

    def test_from_env_reads_budget(self):
        with patch.dict(os.environ, {'NOMOS_RERANKER_CANDIDATE_LIMIT': '20'}):
            self.assertEqual(RetrievalConfig.from_env().reranker_candidate_limit, 20)
        with patch.dict(os.environ, {'NOMOS_RERANKER_CANDIDATE_LIMIT': '25'}), self.assertRaises(ValueError):
            RetrievalConfig.from_env()
