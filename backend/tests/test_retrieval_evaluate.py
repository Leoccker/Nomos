from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch
from uuid import UUID

from nomos.retrieval.evaluate import compare_fusion
from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import sufficiency
from nomos.security.context import RequestContext


class ComparisonTests(unittest.TestCase):
    def test_historical_variants_do_not_inherit_runtime_reranker(self):
        from nomos.retrieval.ranking import RetrievalConfig
        captured = []
        def retrieve(context, case_id, question, scope, *, config):
            captured.append(config)
            return [], {"sufficient": False}
        dataset = {"development": [{"question": "query", "norm": "cf", "article_ref": "1"}], "calibration": []}
        current = RetrievalConfig(reranker_enabled=True, reranker_thresholds={"local@fixed": {"public": 3}})
        with patch("nomos.retrieval.evaluate.RetrievalConfig.from_env", return_value=current), \
             patch("nomos.retrieval.evaluate.retrieve", retrieve), redirect_stdout(StringIO()):
            compare_fusion(dataset, RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2))
        self.assertFalse(captured[0].reranker_enabled)
        self.assertEqual(captured[0].reranker_thresholds, {})
        self.assertTrue(captured[1].reranker_enabled)
        self.assertTrue(all(not config.reranker_enabled for config in captured[2:]))

    def test_calibration_reports_false_passes_separately_from_false_abstentions(self):
        dataset = {
            "development": [{"question": "quórum", "norm": "cf", "article_ref": "60", "vocabulary": "doctrinal"}],
            "calibration": [{"question": "quórum requisitos", "supported": True},
                            {"question": "quórum clima", "supported": False}],
            "final": None,
        }

        def retrieve(context, case_id, question, scope, *, config):
            item = Candidate(id="one", source_type="legislation", source_version_id="60",
                             content_sha256="a" * 64, text="quórum", label="CF, Art. 60", norm="cf",
                             article_ref="60", similarity=0.8 if "clima" in question else 0.9)
            return [item], {"embedding_model": "e5", "embedding_revision": "fixed",
                            **sufficiency(question, [item], model="e5", revision="fixed", scope=scope, config=config)}

        output = StringIO()
        with patch("nomos.retrieval.evaluate.retrieve", retrieve), redirect_stdout(output):
            compare_fusion(dataset, RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2))
        rows = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        unsafe = next(row for row in rows if row["configuration"] == "weighted-10"
                      and row.get("semantic_threshold") == 0.8)
        safe = next(row for row in rows if row["configuration"] == "weighted-10"
                    and row.get("semantic_threshold") == 0.9)
        self.assertEqual(unsafe["unsupported_questions_passing_gate"], 1)
        self.assertEqual(safe["unsupported_questions_passing_gate"], 0)
        self.assertEqual(safe["false_abstentions"], 0)
        self.assertNotEqual(unsafe["settings"]["sha256"], safe["settings"]["sha256"])
        self.assertEqual(safe["embedding_model"], "e5")
        self.assertEqual(safe["embedding_revision"], "fixed")
        self.assertEqual(safe["scope"], "public")
        development = next(row for row in rows if row["configuration"] == "weighted-10" and "vocabulary" in row)
        self.assertEqual(development["vocabulary"]["doctrinal"]["hits"], 1)

    def test_default_runtime_and_historical_baseline_have_distinct_gate_measurements(self):
        dataset = {"development": [{"question": "educação acesso", "norm": "cf", "article_ref": "60"}],
                   "calibration": [{"question": "irrelevante", "supported": False}]}

        def retrieve(context, case_id, question, scope, *, config):
            found = [Candidate(id=str(number), source_type="legislation", source_version_id="1",
                               content_sha256="a" * 64, text="A liberdade religiosa é garantida pelo Estado.",
                               label="CF", norm="cf", article_ref="5") for number in range(3)]
            found.append(Candidate(id="correct", source_type="legislation", source_version_id="60",
                                   content_sha256="b" * 64,
                                   text="A educação e o acesso às instituições públicas serão assegurados a todos.",
                                   label="CF", norm="cf", article_ref="60"))
            return found, {"embedding_model": "e5", "embedding_revision": "fixed",
                           **sufficiency(question, found, model="e5", revision="fixed", scope=scope, config=config)}

        output = StringIO()
        with patch("nomos.retrieval.evaluate.retrieve", retrieve), redirect_stdout(output):
            compare_fusion(dataset, RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2))
        rows = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        before = next(row for row in rows if row["configuration"] == "baseline" and "vocabulary" in row)
        after = next(row for row in rows if row["configuration"] == "default-runtime" and "vocabulary" in row)
        self.assertEqual(before["evidence_reaches_generator"], 0)
        self.assertEqual(after["evidence_reaches_generator"], 1)

    def test_passage_outside_quote_menu_is_not_counted_as_delivered(self):
        snippet = "A educação respeitará a autonomia das instituições e dos seus professores."
        body = "\n".join(f"A educação pública será assegurada com recursos suficientes no município {number}."
                         for number in range(6)) + "\n" + snippet
        dataset = {"development": [{"question": "educação", "norm": "cf", "article_ref": "60", "snippet": snippet}],
                   "calibration": [{"question": "irrelevante", "supported": False}]}

        def retrieve(context, case_id, question, scope, *, config):
            item = Candidate(id="one", source_type="legislation", source_version_id="60",
                             content_sha256="a" * 64, text=body, label="CF", norm="cf", article_ref="60")
            return [item], {"embedding_model": "e5", "embedding_revision": "fixed",
                           **sufficiency(question, [item], model="e5", revision="fixed", scope=scope, config=config)}

        output = StringIO()
        with patch("nomos.retrieval.evaluate.retrieve", retrieve), redirect_stdout(output):
            compare_fusion(dataset, RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2))
        rows = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        result = next(row for row in rows if row["configuration"] == "weighted-10" and "vocabulary" in row)
        self.assertEqual(result["recall_at_5_hits"], 1)
        self.assertEqual(result["evidence_reaches_generator"], 0)


if __name__ == "__main__":
    unittest.main()
