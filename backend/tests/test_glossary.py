import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nomos.ingestion.norms import norms
from nomos.ingestion.parser import parse_page
from nomos.retrieval.glossary import expand_for_scoring, load_glossary, match_terms, parse_glossary, validate_against
from nomos.retrieval.models import Candidate
from nomos.retrieval.public_candidates import collect_public
from nomos.retrieval.ranking import RetrievalConfig, fuse

ROOT = Path(__file__).resolve().parents[1]


def glossary(*entries, version='t'):
    return parse_glossary(json.dumps({'version': version, 'entries': [
        {'term': term, 'variants': variants, 'review_status': 'draft',
         'provisions': [{'norm': 'cf', 'article_ref': '60', 'anchor': 'abolir'}]}
        for term, variants in entries]}).encode())


class MatchTests(unittest.TestCase):
    def test_accent_case_and_whole_word(self):
        terms = glossary(('cláusulas pétreas', ['cláusula pétrea']), ('adi', []))
        self.assertEqual([e.term for e in match_terms('Quais as CLAUSULAS PETREAS?', terms)], ['cláusulas pétreas'])
        self.assertEqual([e.term for e in match_terms('existe cláusula pétrea implícita?', terms)], ['cláusulas pétreas'])
        self.assertEqual(match_terms('adicional de insalubridade e adiantamento', terms), [])
        self.assertEqual([e.term for e in match_terms('Cabe ADI?', terms)], ['adi'])

    def test_longest_name_wins_over_contained_term(self):
        terms = glossary(('ado', ['ação direta de inconstitucionalidade por omissão']),
                         ('ação direta de inconstitucionalidade', []))
        found = match_terms('Cabe ação direta de inconstitucionalidade por omissão?', terms)
        self.assertEqual([e.term for e in found], ['ado'])

    def test_invalid_entries_are_rejected(self):
        with self.assertRaises(ValueError):
            glossary(('licença-maternidade', ['licença maternidade']))
        with self.assertRaises(ValueError):
            parse_glossary(json.dumps({'version': 't', 'entries': [{'term': 'x', 'review_status': 'reviewed', 'source': '',
                'provisions': [{'norm': 'cf', 'article_ref': '1', 'anchor': 'a'}]}]}).encode())


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((ROOT / 'data/manifests/constitution.json').read_text())
        cls.parsed = parse_page((ROOT / 'data/raw' / manifest['source_file']).read_bytes(), manifest)

    def test_packaged_glossary_anchors_exist_in_snapshot(self):
        validate_against(load_glossary(), self.parsed)

    def test_anchor_outside_article_is_rejected(self):
        bad = parse_glossary(json.dumps({'version': 't', 'entries': [{'term': 'x', 'review_status': 'draft',
            'provisions': [{'norm': 'cf', 'article_ref': '60', 'anchor': 'texto que não existe'}]}]}).encode())
        with self.assertRaises(ValueError):
            validate_against(bad, self.parsed)


class IntegrationTests(unittest.TestCase):
    def collect(self, question, config):
        statements = []
        row = SimpleNamespace(id='g', source_version_id='v', content_sha256='h', text='literal', urn='urn',
                              norm_urn=norms()['cf'].urn, article_ref='60', source_url='official', similarity=.5,
                              valid_from=None, valid_to=None, fonte_alteracao=None)
        class Connection:
            def execute(self, query, params=None):
                if params: statements.append((str(query), params))
                return self
            def mappings(self): return self
            def all(self): return [row]
        return collect_public(Connection(), question, index_id='i', vector=[1.0], config=config), statements

    def test_disabled_or_unmatched_glossary_adds_no_query(self):
        for question, config in (('cláusulas pétreas', RetrievalConfig()),
                                 ('direito de greve', RetrievalConfig(glossary_enabled=True))):
            result, statements = self.collect(question, config)
            self.assertEqual(result.glossary, [])
            self.assertEqual(len(statements), 3)

    def test_enabled_glossary_queries_anchor_and_joins_union(self):
        result, statements = self.collect('Quais são as cláusulas pétreas?', RetrievalConfig(glossary_enabled=True))
        sql, params = statements[-1]
        self.assertIn('strpos(pc.text,:anchor)', sql)
        self.assertIn('ns.active', sql)
        self.assertEqual((params['ref'], params['norm_urn']), ('60', norms()['cf'].urn))
        self.assertEqual([item.id for item in result.glossary], ['g'])
        self.assertIn('g', [item.id for item in result.union()])

    def test_identity_and_fusion_change_only_when_enabled(self):
        default = RetrievalConfig()
        self.assertNotIn('glossary', default.identity())
        self.assertNotIn('glossary_enabled', default.identity())
        enabled = RetrievalConfig(glossary_enabled=True).identity()
        self.assertEqual(enabled['glossary']['sha256'], load_glossary().sha256)
        self.assertNotEqual(enabled['sha256'], default.identity()['sha256'])
        item = Candidate('g', 'legislation', 'v', 'h', 'texto', 'CF', norm='cf', article_ref='60')
        self.assertEqual(fuse([], [], glossary=[item], config=default), [])
        self.assertEqual([c.id for c in fuse([], [], glossary=[item], config=RetrievalConfig(glossary_enabled=True))], ['g'])
        with self.assertRaises(ValueError):
            RetrievalConfig(glossary_weight=0)
        with patch.dict('os.environ', {'NOMOS_GLOSSARY_ENABLED': 'true', 'NOMOS_GLOSSARY_WEIGHT': '0.5'}):
            self.assertEqual(RetrievalConfig.from_env().glossary_weight, 0.5)


class PinTests(unittest.TestCase):
    def test_pinned_hits_stay_ahead_of_model_scores(self):
        from nomos.retrieval.experiments import order_scored
        from nomos.retrieval.reranker import Scores, rerank
        items = [Candidate(f'{i}', 'legislation', 'v', 'h', 'A educação é direito de todos e dever do Estado.' + str(i),
                           'CF', norm='cf', article_ref='6') for i in range(6)]
        with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('m', 'r', [9, 8, 7, 6, 5, -9])):
            plain = rerank('educação', items)
            pinned = rerank('educação', items, pinned={'5'})
        self.assertEqual(plain[0].id, '0')
        self.assertEqual([c.id for c in pinned[:2]], ['5', '0'])
        self.assertEqual(order_scored('educação', plain, frozenset({'5'}))[0].id, '5')

    def test_pin_requires_glossary_and_enters_identity(self):
        with self.assertRaises(ValueError):
            RetrievalConfig(glossary_pin=True)
        pinned = RetrievalConfig(glossary_enabled=True, glossary_pin=True).identity()
        self.assertTrue(pinned['glossary']['pin'])
        self.assertNotEqual(pinned['sha256'], RetrievalConfig(glossary_enabled=True).identity()['sha256'])


class MeaningTests(unittest.TestCase):
    def test_expansion_appends_statutory_wording_only_on_match(self):
        terms = glossary(('cláusulas pétreas', []))
        self.assertEqual(expand_for_scoring('Quais são as cláusulas pétreas?', terms),
                         'Quais são as cláusulas pétreas? [cláusulas pétreas: abolir]')
        self.assertEqual(expand_for_scoring('Direito de greve', terms), 'Direito de greve')

    def test_reranker_scores_with_expanded_query_but_orders_by_original(self):
        from nomos.retrieval.reranker import Scores, rerank
        items = [Candidate('1', 'legislation', 'v', 'h', 'A educação é direito de todos e dever do Estado.',
                           'CF', norm='cf', article_ref='6')]
        with patch('nomos.retrieval.reranker.score_passages', return_value=Scores('m', 'r', [1])) as scorer:
            rerank('art. 6 educação', items, scoring_query='art. 6 educação [x: y]')
        self.assertEqual(scorer.call_args.args[0], 'art. 6 educação [x: y]')

    def test_meaning_requires_glossary_and_enters_identity(self):
        with self.assertRaises(ValueError):
            RetrievalConfig(glossary_meaning=True)
        identity = RetrievalConfig(glossary_enabled=True, glossary_meaning=True).identity()
        self.assertTrue(identity['glossary']['meaning'])
        self.assertNotEqual(identity['sha256'], RetrievalConfig(glossary_enabled=True).identity()['sha256'])


class ApprovalTests(unittest.TestCase):
    ANCHOR = 'Não será objeto de deliberação a proposta de emenda tendente a abolir'

    def decide(self, article='60', **flags):
        from nomos.retrieval.evidence_menu import PassageScore, build_menu
        from nomos.retrieval.ranking import passage_profile, sufficiency
        base = RetrievalConfig(reranker_enabled=True, passage_gate=True, **flags)
        config = RetrievalConfig(reranker_enabled=True, passage_gate=True, **flags,
                                 reranker_thresholds={'m@r': {'public': passage_profile(base, 0)}})
        item = Candidate('c', 'legislation', 'v', 'h', f'§ 4º {self.ANCHOR}: I - a forma federativa de Estado;',
                         'CF/1988, Art. 60', norm='cf', article_ref=article)
        item.passage_scores = tuple(PassageScore('c', option.index, option.sha256, -5.0, 'm', 'r')
                                    for option in build_menu(item).options)
        return sufficiency('Quais são as cláusulas pétreas?', [item], model='', revision='', scope='public', config=config)

    def test_anchor_of_a_matched_term_approves_only_in_the_named_article(self):
        self.assertTrue(self.decide(glossary_enabled=True, glossary_approval=True)['sufficient'])
        self.assertFalse(self.decide('61', glossary_enabled=True, glossary_approval=True)['sufficient'])
        self.assertFalse(self.decide(glossary_enabled=True)['sufficient'])

    def test_approval_requires_glossary_and_enters_identity(self):
        with self.assertRaises(ValueError):
            RetrievalConfig(glossary_approval=True)
        approved = RetrievalConfig(glossary_enabled=True, glossary_approval=True).identity()
        self.assertTrue(approved['glossary']['approval'])
        self.assertNotIn('approval', RetrievalConfig(glossary_enabled=True).identity()['glossary'])
