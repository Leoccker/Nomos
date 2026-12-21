"""A failed check must never replace the published law with the older snapshot inside the image."""

from unittest import TestCase, main
from unittest.mock import MagicMock, patch

from nomos.ingestion import updater


class UpdaterTests(TestCase):
    def published(self, *, refresh, norms):
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        connection.execute.return_value.scalar_one.return_value = norms
        with (patch.object(updater, "refresh", **refresh), patch.object(updater, "publish") as publish,
              patch.object(updater, "build_index", return_value="ok") as build, patch("builtins.print")):
            updater.run_once(engine)
        build.assert_called_once_with(connection)
        return publish.called

    def test_checked_text_is_published(self):
        self.assertTrue(self.published(refresh={"return_value": None}, norms=2))

    def test_refused_page_keeps_the_published_text(self):
        for error in (ValueError("Sumiram"), OSError("offline")):
            self.assertFalse(self.published(refresh={"side_effect": error}, norms=2))

    def test_empty_database_gets_the_pinned_text_when_offline(self):
        self.assertTrue(self.published(refresh={"side_effect": OSError("offline")}, norms=0))


if __name__ == "__main__":
    main()
