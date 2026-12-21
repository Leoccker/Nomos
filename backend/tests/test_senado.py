"""The Senado check must warn only about recent acts that changed the wording."""

from datetime import date
import unittest

from nomos.ingestion.senado import compare, missing_changes


def change(name, signed, *items):
    return {"nomeNormaPosterior": f"{name} de {signed}", "datAssinatura": signed,
            "itens": {"item": [{"dispositivo": place, "comentario": kind} for place, kind in items]} if items else None}


# Cut from https://legis.senado.leg.br/dadosabertos/legislacao/LEI/8078/1990.json
CDC = {"vides": {"vide": [
    change("Medida Provisória nº 333", "06/07/1993", ("Art. 57, Parágrafo Único ", "Alteração")),
    change("Lei nº 15.224", "30/09/2025", ("Art. 12 ", "Ressalva"), ("Art. 13 ", "Ressalva")),
    change("Decreto nº 13.108", "31/08/2026"),
    change("Medida Provisória nº 1.393", "25/09/2026",
           ("Art. 57, Parágrafo Único ", "Renumeração"), ("Art. 57, § 2 ", "Acréscimo")),
]}}
TODAY = date(2026, 12, 21)


class SenadoTests(unittest.TestCase):
    def test_reports_only_the_recent_change_of_wording(self):
        # Another act with the same number, and the number as an article, are not a mention.
        text = "Art. 1.393. Texto. (Redação dada pela Lei nº 1.393, de 1951)"
        self.assertEqual(compare(CDC, text, TODAY), ["Medida Provisória nº 1.393, de 2026 (art. 57)"])

    def test_accepts_the_ways_planalto_cites_an_act(self):
        for mention in ("(Incluído pela Medida Provisória nº 1.393, de 2026)",
                        "(Vide Medida Provisória n° 1.393, de 25 de setembro de 2026)"):
            self.assertEqual(compare(CDC, mention, TODAY), [])

    def test_provisional_measure_expires_before_a_law(self):
        self.assertEqual(compare(CDC, "", date(2027, 4, 1)), [])
        law = {"vides": {"vide": [change("Lei nº 15.579", "09/12/2026", ("Art. 206, § 6 ", "Acréscimo"))]}}
        self.assertEqual(compare(law, "", date(2027, 11, 1)), ["Lei nº 15.579, de 2026 (art. 206)"])

    def test_law_never_changed_and_norm_without_route(self):
        self.assertEqual(compare({"vides": None}, "", TODAY), [])
        self.assertEqual(missing_changes("urn:lex:br:federal:constituicao:1988-10-05;1988", ""), [])


if __name__ == "__main__":
    unittest.main()
