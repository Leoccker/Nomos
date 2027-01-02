from datetime import date
import unittest
from unittest.mock import patch

from nomos.retrieval.models import Candidate
from nomos.retrieval.query import article_reference, coverage, named_laws, old_wording_day, past_dates


class PastDatesTests(unittest.TestCase):
    def test_dates_written_in_the_question(self):
        with patch("nomos.retrieval.query.date", wraps=date) as today:
            today.today.return_value = date(2027, 1, 2)
            for question, expected in (
                ("Qual era a pena do furto em 1995?", ["1995"]),
                ("Qual a pena do furto em 01/06/1995?", ["01/06/1995"]),
                ("E em 1.6.1995 ou 01/06/95?", ["01/06/1995"]),
                ("Qual a pena do furto em 1º de junho de 1995?", ["01/06/1995"]),
                ("O que dizia o Código Penal em março de 1995?", ["março de 1995"]),
                ("Contrato assinado em 10/2015, qual o prazo?", ["outubro de 2015"]),
                ("O que mudou entre 1990 e 1995 no CP?", ["1990", "1995"]),
                ("O que dizia a Lei 8.078/1990 em 2001?", ["2001"]),
                ("O contrato de 2026 segue qual lei?", ["2026"]),
                ("Qual a redação do CP de 01/06/1995?", ["01/06/1995"]),
                ("Qual a redação do Código Penal de 1º de junho de 1995?", ["01/06/1995"]),
                ("Qual era a redação do CP de 1995?", ["1995"]),
                ("Um processo de 2015 ainda está no prazo?", ["2015"]),
                ("E em 1995-06-01 ou 01-06-95?", ["01/06/1995"]),
                # Not a past date: today, the future, the name of a law, an article, an amount, a case number.
                ("Qual a pena do furto?", []), ("Qual o salário mínimo em 2027?", []),
                ("E em 02/01/2027, janeiro de 2027 ou 2030?", []),
                ("O que diz a Lei nº 8.078, de 11 de setembro de 1990?", []),
                ("O Código Civil de 2002 e a Constituição Federal de 1988 tratam disso?", []),
                ("O CPC de 2015, a Lei 9.099/95, a EC 6/2019 e a CF/1988?", []),
                ("A Lei 8.078 de 11/09/1990, o CC de 1916 e a Emenda Constitucional 20 de 1998?", []),
                ("O que dizem os arts. 1990 e 2000 do CC?", []), ("Uma multa de 2000 reais é abusiva?", []),
                ("O processo 0001234-12.2019.5.02.0011 prescreveu?", []), ("E em 31/02/1995?", []),
            ):
                with self.subTest(question=question):
                    self.assertEqual(list(past_dates(question)), expected)

    def test_day_of_the_old_wording_asked_for(self):
        year = date(1999, 12, 31)
        for question, expected in (
            ("Quais eram os direitos sociais em 1999?", year), ("O que a Constituição dizia sobre moradia em 1999?", year),
            ("O que dizia o art. 6º da Constituição em 1999?", year), ("Qual a redação do art. 6º da CF em 1999?", year),
            ("A moradia estava no art. 6º da Constituição em 1999?", year), ("A Constituição exigia separação em 1999?", year),
            ("Qual era o prazo em fevereiro de 2000?", date(2000, 2, 29)), ("O que previa a CF em 01/06/1999?", date(1999, 6, 1)),
            # The date of a fact, of a law or of a paper, today's law, and more than one date: not guessed.
            ("Fui demitido em 1999. Qual o prazo para entrar com a ação?", None),
            ("Comprei uma geladeira em 2019 e o CDC dá garantia de quanto tempo?", None),
            ("Qual era o valor do contrato de 1999?", None), ("O que diz a lei de 1999 sobre isso?", None),
            ("O que dizia o acórdão de 1999?", None), ("O que dizia a notificacao de 1999?", None),
            ("O que dizia a Lei 8.078 de 1990?", None), ("Qual a redação atual do art. 6º, alterado em 2000?", None),
            ("Quais eram os direitos sociais em 1999 e em 2005?", None), ("O que dizia a Constituição?", None),
        ):
            with self.subTest(question=question):
                self.assertEqual(old_wording_day(question), expected)


class QueryReferenceTests(unittest.TestCase):
    def source(self, norm, article, text):
        return Candidate(id=f"{norm}-{article}", source_type="legislation", source_version_id="1",
                         content_sha256="a" * 64, text=text, label=f"{norm}, Art. {article}",
                         norm=norm, article_ref=article)

    def test_explicit_short_article_has_coverage_only_for_matching_norm(self):
        cf = self.source("cf", "5", "CF/1988, Art. 5 — Todos são iguais perante a lei.")
        adct = self.source("adct", "5", "ADCT, Art. 5 — Regras transitórias.")
        query = "O que diz o artigo 5 da Constituição?"
        self.assertEqual(coverage(query, [cf]), 1.0)
        self.assertEqual(coverage(query, [adct]), 0.0)
        self.assertEqual(coverage(query, []), 0.0)

    def test_article_number_does_not_hide_missing_topic(self):
        cf = self.source("cf", "205", "CF/1988, Art. 205 — A educação é direito de todos.")
        self.assertLess(coverage("O artigo 205 da CF/1988 trata de homicídio?", [cf]), 0.60)

    def test_article_in_case_document_keeps_lexical_coverage(self):
        document = Candidate(id="private", source_type="case_document", source_version_id="1",
                             content_sha256="b" * 64, text="O contrato prevê entrega no artigo 5.",
                             label="Contrato do caso")
        self.assertGreaterEqual(coverage("O que diz o artigo 5 do contrato?", [document]), 0.60)

    def test_reference_keeps_suffix_and_norm(self):
        self.assertEqual(article_reference("Art. 5-A do ADCT"), ("5-A", "adct"))
        self.assertEqual(article_reference("Art. 5º da CF/1988"), ("5", "cf"))

    def test_law_is_recognised_by_any_alias_near_the_article(self):
        for question, expected in (
            ("O que diz o art. 57 do CDC?", ("57", "cdc")),
            ("art. 49 do Código de Defesa do Consumidor", ("49", "cdc")),
            ("art. 57, § 1º, da Lei nº 8.078/90", ("57", "cdc")),
            ("Pela Lei 8.078, o art. 6 garante o quê?", ("6", "cdc")),
            ("Na Constituição, art. 5 do ADCT", ("5", "adct")),
            ("art. 5º, XI, da Constituição Federal", ("5", "cf")),
            ("No CDC, art. 57 prevalece sobre a CF?", ("57", "cdc")),
            ("art. 1.638 do Código Civil", ("1638", "cc")),
            ("art. 1638 do CC/2002", ("1638", "cc")),
            ("art. 359-M-A do CP", ("359-M-A", "cp")),
            ("art. 300 do Código de Processo Civil", ("300", "cpc")),
            ("art. 477, § 8º, da CLT", ("477", "clt")),
            ("art. 121 do Decreto-Lei nº 2.848/1940", ("121", "cp")),
            ("art. 312 do CPP", ("312", "cpp")),
            ("art. 28-A do Código de Processo Penal", ("28-A", "cpp")),
            ("art. 18 da LGPD", ("18", "lgpd")),
            ("art. 20 da Lei 8.742/93", ("20", "loas")),
            ("art. 16 da Lei nº 8.213/1991", ("16", "l8213")),
            ("art. 3º do Decreto-Lei nº 911/1969", ("3", "dl911")),
            ("art. 3º do DL 911/69", ("3", "dl911")),
            ("art. 26 da Lei 9.514/97", ("26", "l9514")),
            ("art. 61 da Lei 9.099/95", ("61", "l9099")),
            ("art. 59 da Lei do Inquilinato", ("59", "l8245")),
            ("art. 24-A da Lei Maria da Penha", ("24-A", "l11340")),
            ("art. 121 do ECA", ("121", "eca")),
            ("art. 19 da Lei de Alimentos", ("19", "l5478")),
            ("art. 15 do Estatuto do Idoso", ("15", "l10741")),
            ("art. 174 do CTN", ("174", "ctn")),
            ("art. 40 da LEF", ("40", "l6830")),
            ("art. 33 da Lei nº 11.343/2006", ("33", "l11343")),
            ("art. 112 da LEP", ("112", "lep")),
            ("art. 2º-A da Lei 7.716/89", ("2-A", "l7716")),
            ("art. 49 da Lei 11.101/2005", ("49", "l11101")),
            ("art. 6o-A da Lei 11.101/2005", ("6-A", "l11101")),
            ("art. 5o da CF", ("5", "cf")),
            ("art. 10-O do CP", ("10-O", "cp")),
            ("art. 57 do contrato", ("57", None)),
            ("O que diz a Súmula Vinculante 11?", ("11", "sv")),
            ("sumula vinculante nº 11", ("11", "sv")),
            ("SV 11", ("11", "sv")),
            ("Explique a Súmula Vinculante 11.", ("11", "sv")),
            ("SV 11.5", None),
            ("A Súmula Vinculante 10 e o art. 97 da CF", ("97", "cf")),
            ("Pela súmula vinculante 9, art. 127 da LEP", ("127", "lep")),
            ("A Súmula 7 do STJ impede o recurso?", ("7", "stj")),
            ("Súmula nº 7/STJ", ("7", "stj")),
            ("STJ, Súmula 7.", ("7", "stj")),
            ("Aplicam-se as Súmulas 5 e 7 do Superior Tribunal de Justiça", ("5", "stj")),
            ("A Súmula 83 do STJ e a Súmula Vinculante 10", ("83", "stj")),
            ("Súmula 7 do Superior Tribunal de Justica", ("7", "stj")),
            ("Súmula 279 do STF", None),
            ("Súmula 331 do TST", None),
            ("A Súmula 7 impede o recurso?", None)):
            self.assertEqual(article_reference(question), expected, question)

    def test_named_law_without_an_article(self):
        for question, expected in (
            ("Como a Constituição protege a família?", {"cf", "adct"}),
            ("O que a Constituição da República diz sobre greve?", {"cf", "adct"}),
            ("O Código Civil e o CDC tratam de vício do produto?", {"cc", "cdc"}),
            ("Quando ocorre a constituição em mora do devedor?", set()),
            ("Requisitos da constituição de usufruto no Código Civil", {"cc"}),
            ("O CPP e o CPC tratam de prazo; e o Código Penal?", {"cpp", "cpc", "cp"}),
            ("Devo R$ 911 de aluguel", set()),
            ("A Lei de Execução Penal e a Lei de Execução Fiscal", {"lep", "l6830"}),
            ("Maria da Penha Souza pede pensão", set()),
            ("Qual súmula vinculante trata de algemas?", {"sv"}),
            ("Qual a pena para feminicídio?", set())):
            self.assertEqual(named_laws(question), expected, question)

    def test_law_number_is_not_a_missing_topic(self):
        cdc = self.source("cdc", "49", "CDC, Art. 49 — O consumidor pode desistir do contrato.")
        self.assertEqual(coverage("O art. 49 da Lei 8.078/1990 permite desistir do contrato?", [cdc]),
                         coverage("O art. 49 do CDC permite desistir do contrato?", [cdc]))

    def test_non_reference_question_still_requires_textual_overlap(self):
        cf = self.source("cf", "5", "Todos são iguais perante a lei.")
        self.assertEqual(coverage("Qual a pena por homicídio?", [cf]), 0.0)


if __name__ == "__main__":
    unittest.main()
