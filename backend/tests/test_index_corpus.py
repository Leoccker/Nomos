"""A law update must only send changed chunks to the paid embedding API."""

from unittest import TestCase, main
from unittest.mock import patch

from nomos.retrieval import index_corpus
from nomos.retrieval.embedding_client import Embeddings


class EmbedMissingTests(TestCase):
    def test_only_changed_chunks_are_embedded(self):
        with patch.object(index_corpus, "embed", return_value=Embeddings("m", "r", [[0.5, 1.0]])) as embed:
            vectors = index_corpus.embed_missing({"a": "igual", "b": "novo"}, {"a": "[1,0]", "z": "[9,9]"}, ("m", "r"))
        embed.assert_called_once_with(["novo"])
        self.assertEqual(vectors, {"a": "[1,0]", "b": "[0.5,1]"})

    def test_model_change_midway_is_refused(self):
        with patch.object(index_corpus, "embed", return_value=Embeddings("outro", "r", [[0.5, 1.0]])):
            with self.assertRaisesRegex(ValueError, "identity"):
                index_corpus.embed_missing({"b": "novo"}, {}, ("m", "r"))


if __name__ == "__main__":
    main()
