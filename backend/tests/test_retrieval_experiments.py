import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from nomos.retrieval.experiments import ExperimentPolicy, evaluate_policy, policy_config, write_report
from nomos.retrieval.eval_dataset import EvalExample
from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import RetrievalConfig, passage_profile
from nomos.retrieval.reranker import rerank, Scores

class ExperimentTests(unittest.TestCase):
    def test_order_and_gate_are_independent_and_credit_is_per_quote(self):
        text='A educação é direito de todos e dever do Estado e da família.'
        items=[Candidate(str(i),'legislation','v','h',text,'CF',norm='cf',article_ref=str(i)) for i in range(6)]
        with patch('nomos.retrieval.reranker.score_passages',return_value=Scores('m','r',[1,1,1,1,1,9])):
            scored=rerank('educação',items)
        by_id={i.id:i for i in scored}; ordered=[by_id[i.id] for i in items]
        row=EvalExample('a','development','educação',True,norm='cf',article_ref='5',evidence_anchor='educação')
        def profiled(policy):
            return RetrievalConfig(reranker_thresholds={'m@r':{'public':passage_profile(policy_config(policy,RetrievalConfig()),3)}})
        fusion_policy,ranked_policy=ExperimentPolicy('fusion','passage',30),ExperimentPolicy('reranker','passage',30)
        fusion=evaluate_policy(row,ordered,policy=fusion_policy,config=profiled(fusion_policy))
        ranked=evaluate_policy(row,ordered,policy=ranked_policy,config=profiled(ranked_policy))
        # A profile calibrated for one ordering is refused under the other.
        crossed=evaluate_policy(row,ordered,policy=fusion_policy,config=profiled(ranked_policy))
        self.assertEqual(crossed['decision']['approved_quotes'],{})
        self.assertFalse(fusion['sufficient']); self.assertFalse(fusion['menu_hit'])
        self.assertTrue(ranked['approved_passage']); self.assertEqual(ranked['top5_ids'][0],'5')

    def test_no_anchor_is_not_passage_success(self):
        row=EvalExample('a','development','q',True,norm='cf',article_ref='5')
        result=evaluate_policy(row,[],policy=ExperimentPolicy('fusion','lexical',30),config=RetrievalConfig())
        self.assertIsNone(result['approved_passage'])

    def test_report_is_immutable_and_hash_ignores_timings(self):
        with tempfile.TemporaryDirectory() as tmp:
            report={'data_class':'public','rows':[{'id':'a','timings_seconds':{'reranking':1},'sufficient':True}]}
            first=write_report(report,Path(tmp)/'one')
            report['rows'][0]['timings_seconds']['reranking']=10
            second=write_report(report,Path(tmp)/'two')
            a=json.loads((first.parent/'manifest.json').read_text())
            b=json.loads((second.parent/'manifest.json').read_text())
            self.assertEqual(a['decisions_sha256'],b['decisions_sha256'])
            with self.assertRaises(FileExistsError): write_report(report,first.parent)
            with self.assertRaises(ValueError): write_report({'data_class':'private'},Path(tmp)/'secret')
