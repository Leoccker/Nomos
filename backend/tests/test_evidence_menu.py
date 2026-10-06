from dataclasses import replace
import unittest
from unittest.mock import patch
from nomos.retrieval.models import Candidate
from nomos.retrieval.evidence_menu import build_menu
from nomos.retrieval.reranker import rerank, Scores
from nomos.retrieval.ranking import RetrievalConfig, passage_profile, sufficiency
from nomos.retrieval.answer import _hosted_context, _resolve_quote_choices

FIRST='A educação é direito de todos e dever do Estado e da família.'
SECOND='A proposta será aprovada por três quintos dos membros de cada Casa.'

class MenuTests(unittest.TestCase):
    def item(self): return Candidate('a','legislation','v','h',FIRST+'\n'+SECOND,'CF',norm='cf',article_ref='60')

    def test_menu_identity_and_score_belong_to_literal_option(self):
        original=self.item()
        with patch('nomos.retrieval.reranker.score_passages',return_value=Scores('local','fixed',[1,9])):
            ranked=rerank('quórum', [original])
        self.assertIsNone(original.menu)
        self.assertEqual([p.quote_index for p in ranked[0].passage_scores],[0,1])
        config=RetrievalConfig(reranker_enabled=True,passage_gate=True)
        config=replace(config,reranker_thresholds={'local@fixed':{'public':passage_profile(config,3)}})
        decision=sufficiency('quórum',ranked,model='e5',revision='fixed',scope='public',config=config)
        self.assertEqual(decision['approved_quotes'],{'a':[1]})
        item=replace(ranked[0],approved_quote_indices=(1,))
        self.assertEqual(_hosted_context([item])[0]['quotes'],[{'index':1,'text':SECOND}])
        raw=[{'kind':'legal','text':'Claim','references':[{'evidence_id':'a','quote_index':0}]}]
        self.assertEqual(_resolve_quote_choices(raw,[item]),[])
        raw[0]['references'][0]['quote_index']=1
        self.assertEqual(_resolve_quote_choices(raw,[item])[0]['references'][0]['quote'],SECOND)

    def test_stale_menu_is_rejected(self):
        item=self.item(); menu=build_menu(item)
        for changed in (replace(item,source_version_id='other'),replace(item,text=SECOND),replace(item,id='other')):
            changed.menu=menu
            with self.assertRaises(ValueError): build_menu(changed)

    def test_menu_limits_and_short_fragment(self):
        item=self.item(); item.text='Curto.\n'+'\n'.join(f'{n}: '+FIRST for n in range(8))
        menu=build_menu(item)
        self.assertEqual(len(menu.options),6)
        self.assertEqual(menu.options[-1].index,5)
        self.assertNotIn('Curto.',[x.text for x in menu.options])
