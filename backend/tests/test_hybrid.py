from contextlib import contextmanager, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

from nomos.ingestion.norms import norms
from nomos.retrieval import embedding_client
from nomos.retrieval.embedding_client import Embeddings
from nomos.retrieval.hybrid import retrieve
from nomos.retrieval.ranking import RetrievalConfig
from nomos.security.context import RequestContext


class Result:
    def __init__(self, rows=()):
        self.rows = rows

    def scalar_one_or_none(self):
        return "index"

    def scalar_one(self):
        return "index"

    def mappings(self):
        return self

    def all(self):
        return self.rows


class PublicRetrievalTests(unittest.TestCase):
    def test_public_and_private_queries_break_ranking_ties_before_limit(self):
        for scope in ("public", "case", "all"):
            statements = []

            class Connection:
                def execute(self, statement, params=None):
                    statements.append(str(statement))
                    return Result()

            @contextmanager
            def transaction(**kwargs):
                yield Connection()

            with self.subTest(scope=scope), patch("nomos.retrieval.hybrid.transaction", transaction), \
                 patch("nomos.retrieval.hybrid.require_case"), \
                 patch("nomos.retrieval.hybrid._ensure_private_vectors"), \
                 patch("nomos.retrieval.hybrid.embed", return_value=Embeddings("e5", "fixed", [[1.0]])):
                retrieve(RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2),
                         "O que diz o art. 5 da CF?", scope=scope, config=RetrievalConfig())
                searches = [sql for sql in statements if "ORDER BY" in sql]
                self.assertTrue(searches)
                for sql in searches:
                    self.assertRegex(sql, r"ORDER BY.*?,\s*pc\.id\s+LIMIT", msg=sql)

    def test_runtime_preserves_similarity_and_uses_configured_gate(self):
        row = SimpleNamespace(id="quorum", source_version_id="60", content_sha256="a" * 64,
                              text="A proposta será aprovada por três quintos dos membros.", urn="cf:60",
                              article_ref="60", norm_urn=norms()['cf'].urn, source_url="official", similarity=0.91,
                              valid_from=None, valid_to=None, fonte_alteracao=None)

        class Connection:
            def execute(self, statement, params=None):
                sql = str(statement)
                if "FROM retrieval_index WHERE active" in sql:
                    return Result()
                if ":conjunctive" in sql:
                    raise AssertionError("Conjunctive search must be disabled")
                if "<=>" in sql:
                    return Result([row])
                return Result([])

        @contextmanager
        def transaction(**kwargs):
            yield Connection()

        config = RetrievalConfig(vector_weight=3, conjunctive=False,
                                 semantic_thresholds={"e5@fixed": {"public": 0.90}}, lexical_floor=0)
        with patch("nomos.retrieval.hybrid.transaction", transaction), \
             patch("nomos.retrieval.hybrid.require_case"), \
             patch("nomos.retrieval.hybrid.rerank") as reranker, \
             patch("nomos.retrieval.hybrid.embed", return_value=Embeddings("e5", "fixed", [[1.0]])):
            found, meta = retrieve(RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2),
                                   "Qual o quórum de aprovação da emenda?", scope="public", config=config)
        self.assertEqual(found[0].similarity, 0.91)
        self.assertTrue(meta["sufficient"])
        self.assertEqual(meta["configuration"]["vector_weight"], 3)
        reranker.assert_not_called()

    def test_enabled_runtime_uses_local_quote_scores_and_profile(self):
        from nomos.retrieval.models import Candidate
        from nomos.retrieval.reranker import Scores
        item = Candidate("quorum", "legislation", "version", "hash",
                         "A proposta será aprovada por três quintos dos membros de cada Casa.", "CF", norm="cf", article_ref="60")
        @contextmanager
        def transaction(**kwargs):
            class Connection:
                def execute(self, statement, params=None):
                    return Result([])
            yield Connection()
        with patch("nomos.retrieval.hybrid.transaction", transaction), \
             patch("nomos.retrieval.hybrid.require_case"), \
             patch("nomos.retrieval.hybrid.embed", return_value=Embeddings("e5", "fixed", [[1.0]])), \
             patch("nomos.retrieval.hybrid.fuse", return_value=[item]), \
             patch("nomos.retrieval.reranker.score_passages", return_value=Scores("local", "fixed", [4])):
            found, meta = retrieve(RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2),
                                   "Qual o quórum da emenda?", scope="public", config=RetrievalConfig(
                                       reranker_enabled=True, reranker_thresholds={"local@fixed": {"public": 3}}))
        self.assertTrue(meta["sufficient"])
        self.assertEqual(found[0].rerank_score, 4)

    def test_unauthorized_request_does_not_reach_reranker(self):
        @contextmanager
        def transaction(**kwargs):
            yield None
        with patch("nomos.retrieval.hybrid.transaction", transaction), \
             patch("nomos.retrieval.hybrid.require_case", side_effect=PermissionError), \
             patch("nomos.retrieval.hybrid.rerank") as reranker, \
             patch("nomos.retrieval.hybrid.embed") as embedding, self.assertRaises(PermissionError):
            retrieve(RequestContext(UUID(int=1), UUID(int=0)), UUID(int=2), "query",
                     config=RetrievalConfig(reranker_enabled=True))
        reranker.assert_not_called()
        embedding.assert_not_called()


class GeminiEmbeddingTests(unittest.TestCase):
    class Client:
        sent = []

        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, headers, json):
            self.sent.append(json)
            values = [[3.0, 4.0] + [0.0] * (embedding_client.DIMENSION - 2)] * len(json["requests"])
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                                   json=lambda: {"embeddings": [{"values": value} for value in values]})

    def test_request_uses_task_type_and_returns_unit_vectors(self):
        env = {"GEMINI_API_KEY": "test", "NOMOS_HOSTED_EGRESS_APPROVED": "true", "NOMOS_EMBEDDING_URL": ""}
        with patch.dict(os.environ, env), patch.object(embedding_client.httpx, "Client", self.Client):
            result = embedding_client.embed(["a", "b"], kind="query")
        self.assertEqual({item["taskType"] for item in self.Client.sent[-1]["requests"]}, {"RETRIEVAL_QUERY"})
        self.assertEqual(result.vectors[0][:2], [0.6, 0.8])
        self.assertEqual((result.model, result.revision), ("gemini-embedding-2", "768d"))

    def test_text_never_leaves_without_egress_approval(self):
        env = {"GEMINI_API_KEY": "test", "NOMOS_HOSTED_EGRESS_APPROVED": "false", "NOMOS_EMBEDDING_URL": ""}
        with patch.dict(os.environ, env), patch.object(embedding_client.httpx, "Client") as client, \
             self.assertRaises(RuntimeError):
            embedding_client.embed(["a"])
        client.assert_not_called()


class ComparisonOrderingTests(unittest.TestCase):
    def test_quick_comparison_uses_the_same_deterministic_query_ordering(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import comparar_embeddings

        statements = []

        class Connection:
            def execute(self, statement, params=None):
                statements.append(str(statement))
                return Result()

        @contextmanager
        def begin():
            yield Connection()

        with patch.object(comparar_embeddings, "get_engine", return_value=SimpleNamespace(begin=begin)), \
             patch.object(comparar_embeddings, "embed", return_value=Embeddings("e5", "fixed", [[1.0]])), \
             patch.object(sys, "argv", ["comparar_embeddings", "--local-only"]), redirect_stdout(StringIO()):
            comparar_embeddings.main()
            comparar_embeddings.lexical(Connection(), {}, "O que diz o art. 5 da CF?")
        searches = [sql for sql in statements if "LIMIT" in sql]
        self.assertTrue(any("<=>" in sql for sql in searches))
        for sql in searches:
            self.assertRegex(sql, r"ORDER BY.*?,\s*pc\.id\s+LIMIT", msg=sql)


if __name__ == "__main__":
    unittest.main()
