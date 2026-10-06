import unittest
from nomos.retrieval.models import Candidate
from nomos.retrieval.trace import RetrievalTrace


class TraceTests(unittest.TestCase):
    def test_classifies_first_loss_without_exporting_text(self):
        item = Candidate('a','legislation','v','hash','A proteção da educação é dever do Estado e da família.','CF',norm='cf',article_ref='6')
        for missing in ('initial', 'reranker_input', 'top5', 'menu', 'gate'):
            trace = RetrievalTrace()
            for stage in ('initial','reranker_input','top5'):
                trace.record(stage, [] if missing == stage else [item])
            trace.record_menu([item], {'a': [] if missing=='menu' else [item.text]})
            self.assertEqual(trace.first_loss('cf','6','educação', approved=missing!='gate'), missing)
            self.assertNotIn(item.text, str(trace.to_dict()))
        self.assertIsNone(trace.first_loss('cf','6',None,approved=True))
