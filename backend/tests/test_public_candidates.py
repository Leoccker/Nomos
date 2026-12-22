import unittest
from types import SimpleNamespace
from nomos.retrieval.public_candidates import collect_public
from nomos.retrieval.ranking import RetrievalConfig
from nomos.ingestion.norms import norms


class CollectionTests(unittest.TestCase):
    def test_filters_and_ordered_branches_share_candidate_identity(self):
        statements,searched=[],[]
        row=SimpleNamespace(id='id',source_version_id='v',content_sha256='h',text='literal',
                            urn='urn',norm_urn=norms()['cf'].urn,article_ref='5',source_url='official',similarity=.9)
        class Connection:
            def execute(self, query, params):
                statements.append(str(query)); searched.append(params['urns'])
                self.rows=[row]
                return self
            def mappings(self): return self
            def all(self): return self.rows
        result=collect_public(Connection(),'Art. 5 da CF',index_id='index',vector=[1.0],config=RetrievalConfig())
        self.assertEqual([i.id for i in result.exact],['id'])
        self.assertEqual(result.dense[0].similarity,.9)
        self.assertEqual(len(result.union()),1)
        self.assertEqual(len(statements),4)
        # The named law only: the others would crowd it out.
        self.assertCountEqual(searched[-1],[norms()['cf'].urn,norms()['adct'].urn])
        for sql in statements:
            self.assertIn('ns.active',sql)
            self.assertIn("pv.source_status='texto_consolidado'",sql)
            self.assertRegex(sql,r'ORDER BY.*pc.id LIMIT')
