import json
from pathlib import Path
import tempfile
import unittest

from nomos.retrieval import eval_dataset
from nomos.retrieval.models import Candidate


class DatasetTests(unittest.TestCase):
    def load(self, data, **kwargs):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'development.json'
            path.write_text(json.dumps(data))
            return eval_dataset.load_eval_examples(path, **kwargs)

    def test_legacy_has_stable_id_and_no_passage_denominator(self):
        data = {'development': [{'question': 'educação', 'norm': 'cf', 'article_ref': '6'}], 'calibration': []}
        row = self.load(data)[0]
        item = Candidate('a', 'legislation', 'v', 'h', 'educação', 'CF', norm='cf', article_ref='6')
        self.assertEqual(row.id, self.load(data)[0].id)
        self.assertEqual(eval_dataset.measure_hit(row, [item]), {'article_hit': True, 'passage_hit': None})

    def test_drafts_require_opt_in_and_new_positive_requires_anchor(self):
        row = {'id': 'a', 'split': 'development', 'question': 'educação', 'supported': True,
               'norm': 'cf', 'article_ref': '6', 'review_status': 'draft'}
        with self.assertRaises(ValueError):
            self.load({'examples': [row]})
        self.assertEqual(len(self.load({'examples': [row]}, allow_draft=True)), 1)
        row.update(review_status='approved', reviewed_by='reviewer', reviewed_at='2026-10-05')
        with self.assertRaises(ValueError):
            self.load({'examples': [row]})

    def test_alternative_gold_and_partial_outcomes(self):
        base = {'split': 'development', 'review_status': 'draft'}
        positive, negative = self.load({'examples': [
            {**base, 'id': 'p', 'question': 'manifestação', 'supported': True, 'norm': 'cf', 'article_ref': '220',
             'evidence_anchor': 'x', 'alternative_refs': [{'norm': 'cf', 'article_ref': '5'}]},
            {**base, 'id': 'n', 'question': 'salário mínimo hoje', 'supported': False,
             'partial_refs': [{'norm': 'cf', 'article_ref': '7'}]}]}, allow_draft=True)
        item = Candidate('a', 'legislation', 'v', 'h', 'x', 'CF', norm='cf', article_ref='5')
        self.assertTrue(eval_dataset.measure_hit(positive, [item])['article_hit'])
        outcome = eval_dataset.outcome
        self.assertEqual(outcome(positive, 'answered', {('cf', '5')}), 'acerto')
        self.assertEqual(outcome(positive, 'answered', {('cf', '6')}), 'erro')
        self.assertEqual(outcome(negative, 'answered', {('cf', '7')}), 'parcial')
        self.assertEqual(outcome(negative, 'answered', {('cf', '6')}), 'erro')
        self.assertEqual(outcome(negative, 'insufficient_basis', set()), 'abstencao')
        self.assertEqual(outcome(negative, 'error', set()), 'falha')
        summary = eval_dataset.outcome_summary([{'supported': False, 'partial': True, 'outcome': 'parcial'},
                                                {'supported': False, 'partial': True, 'outcome': 'abstencao'}])
        self.assertEqual(summary['negativas_parciais']['taxa_abstencao'], 0.5)
        with self.assertRaises(ValueError):
            self.load({'examples': [{**base, 'id': 'x', 'question': 'q', 'supported': False,
                                     'alternative_refs': [{'norm': 'cf', 'article_ref': '5'}]}]}, allow_draft=True)

    def test_final_is_rejected_even_with_draft_opt_in(self):
        with self.assertRaises(ValueError):
            self.load({'final_test': []}, allow_draft=True)
        with self.assertRaises(ValueError):
            self.load([{'split': 'final_test', 'question': 'private', 'supported': False}], allow_draft=True)

    def test_negative_has_no_article_credit(self):
        row = self.load({'calibration': [{'question': 'weather', 'supported': False}]})[0]
        self.assertEqual(eval_dataset.measure_hit(row, []), {'article_hit': None, 'passage_hit': None})

    def test_group_cannot_cross_splits(self):
        rows = [dict(id=str(i), split=split, question=str(i), supported=False,
                     group_id='same', review_status='draft')
                for i, split in enumerate(('development', 'calibration'))]
        with self.assertRaises(ValueError):
            self.load({'examples': rows}, allow_draft=True)
