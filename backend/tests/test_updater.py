"""A failed check must never replace a published law with the older snapshot inside the image."""

from unittest import TestCase, main
from unittest.mock import MagicMock, patch

from nomos.ingestion import updater
from nomos.ingestion.norms import norms

EVERY_LAW = {norm.urn for norm in norms().values()}


class UpdaterTests(TestCase):
    senado = staticmethod(lambda urn, page: [])

    def published(self, *, refresh, before):
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        connection.execute.return_value.scalars.return_value = before
        with (patch.object(updater, "refresh", side_effect=refresh), patch.object(updater, "publish_page") as publish,
              patch.object(updater, "build_index", return_value="ok") as build, patch.object(updater, "missing_changes", side_effect=self.senado) as senado, patch("builtins.print") as log):
            updater.run_once(engine)
        build.assert_called_once_with(connection)
        self.assertIn(norms()["cdc"].urn, [call.args[0] for call in senado.call_args_list])
        self.log = "\n".join(str(call.args[0]) for call in log.call_args_list)
        return [call.args[1].stem for call in publish.call_args_list]

    @staticmethod
    def offline(_path):
        raise OSError("offline")

    def test_checked_laws_are_published(self):
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), ["constitution", "cdc"])

    def test_senado_warns_and_never_blocks(self):
        self.senado = lambda urn, page: ["Lei nº 1, de 2026 (art. 2)"]
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), ["constitution", "cdc"])
        self.assertIn("cdc: o Senado lista uma alteração que o Planalto não mostra: Lei nº 1", self.log)
        self.senado = KeyError("vides")
        self.assertEqual(self.published(refresh=lambda path: None, before=EVERY_LAW), ["constitution", "cdc"])

    def test_one_refused_law_does_not_hold_the_others(self):
        def refresh(path):
            if path.stem == "constitution":
                raise ValueError("Sumiram")
        self.assertEqual(self.published(refresh=refresh, before=EVERY_LAW), ["cdc"])

    def test_offline_keeps_published_laws_and_fills_missing_ones(self):
        self.assertEqual(self.published(refresh=self.offline, before=EVERY_LAW), [])
        self.assertEqual(self.published(refresh=self.offline, before=EVERY_LAW - {norms()["cdc"].urn}), ["cdc"])
        self.assertEqual(self.published(refresh=self.offline, before=set()), ["constitution", "cdc"])


if __name__ == "__main__":
    main()
