"""Old wordings of the Constitution, rebuilt from the struck text of the pinned page."""
from dataclasses import replace
from datetime import date, timedelta
import json
from pathlib import Path
import re
import unittest

from nomos.ingestion.cli import _periods, _versions
from nomos.ingestion.history import epochs, load_amendments
from nomos.ingestion.parser import parse_page

DATA = Path(__file__).resolve().parents[1] / "data"


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((DATA / "manifests/constitution.json").read_text(encoding="utf-8"))
        cls.history = load_amendments(DATA, "constitution")
        cls.articles = {(norm, item.ref): item for norm, items in
                        parse_page((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest).items() for item in items}
        cls.epochs = {key: epochs(item, key[0], cls.history) for key, item in cls.articles.items()}

    def on(self, ref, day, norm="cf"):
        return next((item for item in self.epochs[norm, ref] if item.valid_from <= date.fromisoformat(day)
                     and (item.valid_to is None or date.fromisoformat(day) < item.valid_to)), None)

    def test_periods_follow_each_other_and_end_in_the_current_text(self):
        for key, periods in self.epochs.items():
            self.assertEqual(periods[-1].text, self.articles[key].text, key)
            self.assertIsNone(periods[-1].valid_to, key)
            for item, following in zip(periods, periods[1:]):
                self.assertEqual(item.valid_to, following.valid_from, key)
                self.assertLess(item.valid_from, item.valid_to, key)
            for item in periods:
                self.assertEqual(bool(item.text), item.legal_status != "sem_vigencia", key)

    def test_most_of_the_past_is_settled(self):
        today = date(2027, 1, 2)
        days = {True: timedelta(), False: timedelta()}
        for item in (item for periods in self.epochs.values() for item in periods):
            days[item.legal_status == "sem_vigencia"] += (item.valid_to or max(today, item.valid_from)) - item.valid_from
        self.assertLess(days[True] / (days[True] + days[False]), .02)

    def test_known_wordings(self):
        for day, has, lacks in (("1995-01-01", "a saúde, o trabalho", "moradia"), ("2005-01-01", "a moradia", "alimentação"),
                                ("2012-01-01", "a alimentação", "o transporte"), ("2020-01-01", "o transporte", "@")):
            text = self.on("6", day).text
            self.assertIn(has, text, day)
            self.assertNotIn(lacks, text, day)
        # XXIX had items a and b until the EC 28, published on 2000-05-26.
        self.assertIn("até dois anos após a extinção do contrato, para o trabalhador rural", self.on("7", "2000-05-25").text)
        self.assertNotIn("para o trabalhador rural;\nb)", self.on("7", "2000-05-26").text)
        self.assertEqual(self.on("7", "2000-05-26").fonte_alteracao, "EC 28/2000")
        # Item IV of art. 36, revoked by the EC 45.
        self.assertIn("no caso de recusa à execução de lei federal", self.on("36", "2004-12-01").text)
        self.assertIsNone(self.on("103-A", "2000-01-01"))

    def test_lists_end_with_the_provision_that_introduced_them(self):
        self.assertNotIn("dezessete togados", self.on("111", "2002-01-01").text)
        self.assertIn("a) vinte e um inteiros", self.on("159", "2000-01-01").text)
        # The page lost the items of "só poderão ser feitas:".
        self.assertEqual(self.on("169", "1990-01-01").legal_status, "sem_vigencia")
        # Two wordings struck in one paragraph, and an item Planalto credits to the wrong amendment.
        old = self.on("156", "1997-01-01").text
        self.assertNotIn("não exclui a incidência do imposto estadual", old)
        self.assertNotIn("regular a forma e as condições", old)

    def test_unsettled_days_are_never_quoted(self):
        # EC 141 changed art. 7 at once and by stages: before its first stage no wording is offered.
        self.assertEqual(self.on("7", "2026-11-01").legal_status, "sem_vigencia")

    def test_unknown_amendment_only_costs_the_history_of_its_article(self):
        article = self.articles["cf", "6"]
        note = "(Redação dada pela Emenda Constitucional nº 999, de 2030)"
        changed = replace(article, paragraphs=[(f"{whole} {note}", f"{current} {note}") for whole, current in article.paragraphs])
        with self.assertRaisesRegex(ValueError, "EC 999"):
            epochs(changed, "cf", self.history)
        self.assertEqual(_periods("cf", changed, self.history), [])
        [row] = _versions(changed, [])
        self.assertEqual((row["text"], row["valid_from"], row["source_status"]), (article.text, None, "texto_consolidado"))

    def test_rows_keep_the_current_article_as_it_is_today(self):
        article = self.articles["cf", "6"]
        *old, current = _versions(article, self.epochs["cf", "6"])
        self.assertTrue(old)
        self.assertEqual({row["source_status"] for row in old}, {"historico"})
        self.assertEqual((current["content_sha256"], current["source_status"], current["legal_status"]),
                         (article.content_sha256, "texto_consolidado", "vigente"))

    def test_every_amendment_of_the_page_is_dated(self):
        for name, item in self.history["amendments"].items():
            self.assertRegex(name, r"^ECR? \d+$")
            self.assertLessEqual(item["signed_on"], item["published_on"], name)
            self.assertTrue(re.fullmatch(r"\d{4}-\d\d-\d\d", item["published_on"]), name)


if __name__ == "__main__":
    unittest.main()
