import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class RerankerServiceTests(unittest.TestCase):
    def test_invalid_inputs_do_not_load_model(self):
        from nomos.retrieval.reranker_service import app
        with patch("nomos.retrieval.reranker_service.model_and_revision") as loader:
            client = TestClient(app)
            for body in ({"question": " ", "passages": ["text"]},
                         {"question": "query", "passages": []},
                         {"question": "query", "passages": ["x" * 701]}):
                self.assertEqual(client.post("/rerank", json=body).status_code, 422)
            loader.assert_not_called()

    def test_raw_scores_and_immutable_identity_are_returned(self):
        from nomos.retrieval.reranker_service import app
        with patch("nomos.retrieval.reranker_service.predict", return_value=[-2.5, 4.0]), \
             patch("nomos.retrieval.reranker_service.model_and_revision", return_value=(None, None, "fixed")):
            response = TestClient(app).post("/rerank", json={"question": "query", "passages": ["one", "two"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["scores"], [-2.5, 4.0])
        self.assertEqual(response.json()["revision"], "fixed")


if __name__ == "__main__":
    unittest.main()
