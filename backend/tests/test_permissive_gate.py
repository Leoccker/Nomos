import math
import unittest

from nomos.retrieval.eval_dataset import EvalExample
from nomos.retrieval.evidence_menu import PassageScore, build_menu
from nomos.retrieval.experiments import ExperimentPolicy, evaluate_policy, summarize
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import contains_expression, quoted_expressions
from nomos.retrieval.ranking import RetrievalConfig, passage_profile, sufficiency
from nomos.retrieval.reranker_evaluate import topical_threshold

TEXT = ('Art. 1º A República Federativa do Brasil constitui-se em Estado Democrático de Direito.\n'
        'III - a dignidade da pessoa humana, fundamento expresso de toda a ordem constitucional.')


def scored(candidate_id='c1', score=-3.0, article='1'):
    item = Candidate(candidate_id, 'legislation', 'v', 'h', TEXT, 'CF/1988, Art. 1', norm='cf', article_ref=article)
    item.passage_scores = tuple(PassageScore(item.id, option.index, option.sha256, score, 'm', 'r')
                                for option in build_menu(item).options)
    return item


class QuoteRuleTests(unittest.TestCase):
    def test_quoted_expressions_are_normalized_and_word_bounded(self):
        question = 'Em que dispositivo aparece a expressão “Dignidade da Pessoa Humana”? E "a"?'
        self.assertEqual(quoted_expressions(question), ['dignidade da pessoa humana'])
        self.assertEqual(quoted_expressions('Sem aspas: dignidade da pessoa humana'), [])
        self.assertTrue(contains_expression('III - a dignidade da pessoa humana;', ['dignidade da pessoa humana']))
        self.assertFalse(contains_expression('plebiscitos realizados', ['plebiscito']))

    def test_quoted_expression_approves_low_scored_option_only_with_rule(self):
        question = 'Em que dispositivo aparece a expressão “dignidade da pessoa humana”?'
        base = RetrievalConfig(reranker_enabled=True, passage_gate=True)
        strict = RetrievalConfig(reranker_enabled=True, passage_gate=True,
                                 reranker_thresholds={'m@r': {'public': passage_profile(base, 0.5)}})
        ruled_base = RetrievalConfig(reranker_enabled=True, passage_gate=True, quote_rule=True)
        ruled = RetrievalConfig(reranker_enabled=True, passage_gate=True, quote_rule=True,
                                reranker_thresholds={'m@r': {'public': passage_profile(ruled_base, 0.5)}})
        self.assertFalse(sufficiency(question, [scored()], model='', revision='', scope='public', config=strict)['sufficient'])
        decision = sufficiency(question, [scored()], model='', revision='', scope='public', config=ruled)
        self.assertTrue(decision['sufficient'])
        approved = [build_menu(scored()).options[index].text for index in decision['approved_quotes']['c1']]
        self.assertTrue(all('dignidade da pessoa humana' in text for text in approved))
        unrelated = 'Em que dispositivo aparece a expressão “livre iniciativa”?'
        self.assertFalse(sufficiency(unrelated, [scored()], model='', revision='', scope='public', config=ruled)['sufficient'])

    def test_rule_enters_identity_only_when_enabled(self):
        self.assertNotIn('quote_rule', RetrievalConfig().identity())
        self.assertNotEqual(RetrievalConfig(quote_rule=True).identity()['sha256'], RetrievalConfig().identity()['sha256'])


class TopicalCalibrationTests(unittest.TestCase):
    def test_topical_cut_sits_just_above_the_highest_out_of_domain_score(self):
        cut = topical_threshold([-2.0, None, -0.9])
        self.assertGreater(cut, -0.9)
        self.assertEqual(cut, math.nextafter(-0.9, math.inf))
        with self.assertRaises(ValueError):
            topical_threshold([None])

    def test_topical_policy_is_named_and_passage_only(self):
        self.assertEqual(ExperimentPolicy('reranker', 'passage', 30, 'topical').name, 'reranker-passage-30-topical')
        with self.assertRaises(ValueError):
            ExperimentPolicy('fusion', 'lexical', 30, 'topical')

    def test_fusion_ordering_keeps_pins_and_report_splits_false_passes(self):
        example = EvalExample('x', 'development', 'pergunta', True, norm='cf', article_ref='1',
                              evidence_anchor='dignidade da pessoa humana', review_status='draft')
        items = [scored(f'c{i}') for i in range(7)]
        result = evaluate_policy(example, items, policy=ExperimentPolicy('fusion', 'passage', 30),
                                 config=RetrievalConfig(), pinned=frozenset({'c6'}))
        self.assertEqual(result['top5_ids'][0], 'c6')
        rows = [{'supported': False, 'sufficient': True, 'vocabulary': 'out_of_domain', **{k: None for k in (
                    'article_hit', 'passage_hit', 'menu_hit', 'approved_passage')}},
                {'supported': False, 'sufficient': False, 'vocabulary': 'near_negative', **{k: None for k in (
                    'article_hit', 'passage_hit', 'menu_hit', 'approved_passage')}}]
        self.assertEqual(summarize(rows)['false_passes_by_vocabulary'], {'out_of_domain': 1})


class GenerationSummaryTests(unittest.TestCase):
    def test_summary_separates_answers_from_abstentions(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
        from avaliar_geracao import summarize as generation_summary
        rows = [{'supported': True, 'status': 'answered', 'cites_expected_article': True, 'quotes_anchor': False, 'vocabulary': 'doctrinal', 'partial': False, 'outcome': 'acerto'},
                {'supported': True, 'status': 'insufficient_basis', 'cites_expected_article': False, 'quotes_anchor': False, 'vocabulary': 'literal', 'partial': False, 'outcome': 'abstencao'},
                {'supported': False, 'status': 'answered', 'cites_expected_article': False, 'quotes_anchor': False, 'vocabulary': 'missing_legislation', 'partial': True, 'outcome': 'parcial'},
                {'supported': False, 'status': 'no_supported_claims', 'cites_expected_article': False, 'quotes_anchor': False, 'vocabulary': 'near_negative', 'partial': False, 'outcome': 'abstencao'}]
        summary = generation_summary(rows)
        self.assertEqual((summary['answered'], summary['answered_citing_expected_article'], summary['negatives_answered']), (1, 1, 1))
        self.assertEqual(summary['negatives_answered_by_vocabulary'], {'missing_legislation': 1, 'near_negative': 0})
        self.assertEqual(summary['outcomes']['negativas_parciais']['parcial'], 1)
        self.assertEqual(summary['outcomes']['positivas']['taxa_abstencao'], 0.5)
