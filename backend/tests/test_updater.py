"""A failed check must never replace a published law with the older snapshot inside the image."""

from unittest import TestCase, main
from unittest.mock import MagicMock, patch

from nomos.ingestion import updater
from nomos.ingestion.norms import by_hand, manifest_paths, norms

EVERY_PAGE = [path.stem for path in manifest_paths()]
BY_HAND = [path.stem for path in manifest_paths() if by_hand(path)]  # always published as the repository has them
EVERY_LAW = {norm.urn for norm in norms().values()}


class UpdaterTests(TestCase):
    senado = staticmethod(lambda urn, page: [])

    def published(self, *, refresh, before):
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        connection.execute.return_value.scalars.return_value = before
        with (patch.object(updater, "refresh", side_effect=refresh), patch.object(updater, "publish_page") as publish,
              patch.object(updater, "build_index", return_value="ok") as build, patch.object(updater, "missing_changes", side_effect=self.senado) as senado, patch("builtins.print") as log):
            self.steps = []
            publish.side_effect = lambda *args: self.steps.append("publish")
            connection.execute.side_effect = lambda query, *args: (
                self.steps.append("mark") if "coalesce(unchecked_since" in str(query) else None) or connection.execute.return_value
            updater.run_once(engine)
        build.assert_called_once_with(connection)
        self.unchecked, self.cleared = (
            {urn for call in connection.execute.call_args_list if marker in str(call.args[0]) for urn in call.args[1]["urns"]}
            for marker in ("coalesce(unchecked_since", "unchecked_since=NULL"))
        self.assertIn(norms()["cdc"].urn, [call.args[0] for call in senado.call_args_list])
        self.log = "\n".join(str(call.args[0]) for call in log.call_args_list)
        return [call.args[1].stem for call in publish.call_args_list]

    @staticmethod
    def offline(_path):
        raise OSError("offline")

    def test_checked_laws_are_published(self):
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), EVERY_PAGE)

    def test_senado_warns_and_never_blocks(self):
        self.senado = lambda urn, page: ["Lei nº 1, de 2026 (art. 2)"]
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), EVERY_PAGE)
        self.assertIn("cdc: o Senado lista uma alteração que o Planalto não mostra: Lei nº 1", self.log)
        self.senado = KeyError("vides")
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), EVERY_PAGE)

    def test_one_refused_law_does_not_hold_the_others(self):
        def refresh(path):
            if path.stem == "constitution":
                raise ValueError("Sumiram")
        self.assertEqual(self.published(refresh=refresh, before=EVERY_LAW),
                         [page for page in EVERY_PAGE if page != "constitution"])
        # Readers are told about the refused law only.
        self.assertEqual(self.unchecked, {norms()["cf"].urn, norms()["adct"].urn})
        self.assertEqual(self.cleared, EVERY_LAW - self.unchecked)

    def test_failed_publication_is_shown_to_readers(self):
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        engine.begin.return_value.__exit__.return_value = False
        with (patch.object(updater, "refresh", return_value=None), patch.object(updater, "compare_with_senado"),
              patch.object(updater, "publish_page", side_effect=RuntimeError("embeddings")), patch("builtins.print")):
            with self.assertRaisesRegex(RuntimeError, "embeddings"):
                updater.run_once(engine)
        self.assertEqual(set(connection.execute.call_args.args[1]["urns"]), EVERY_LAW)

    def test_offline_keeps_published_laws_and_fills_missing_ones(self):
        self.assertEqual(self.published(refresh=self.offline, before=EVERY_LAW), BY_HAND)
        self.assertEqual(self.published(refresh=self.offline, before=EVERY_LAW - {norms()["cdc"].urn}), ["cdc", *BY_HAND])
        self.assertEqual(self.published(refresh=self.offline, before=set()), EVERY_PAGE)
        self.assertEqual(self.unchecked, EVERY_LAW - {norms()["sv"].urn, norms()["stj"].urn})
        # On an empty database the notice only sticks if it comes after the laws exist.
        self.assertGreater(self.steps.index("mark"), self.steps.index("publish"))


if __name__ == "__main__":
    main()
