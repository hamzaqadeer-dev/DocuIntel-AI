import unittest
from unittest.mock import Mock
import pymupdf
from engine import ingest_pdf, LocalIndex, ollama_answer, extractive_answer

class EngineTests(unittest.TestCase):
    def setUp(self):
        with pymupdf.open() as d:
            d.new_page().insert_text((60,60),'Annual vacation allowance is twenty days. Vacation requires approval.')
            d.new_page().insert_text((60,60),'Invoice payments are due within thirty days.')
            d.new_page()
            self.data=d.tobytes()
        self.chunks,self.warnings=ingest_pdf('test.pdf',self.data)
        self.idx=LocalIndex(self.chunks)
    def test_pages_and_warning(self):
        self.assertEqual([c.page for c in self.chunks],[1,2]); self.assertIn('page 3',self.warnings[0])
    def test_retrieval(self):
        self.assertEqual(self.idx.search('vacation allowance')[0].chunk.page,1)
        self.assertEqual(self.idx.search('invoice payments')[0].chunk.page,2)
    def test_no_match(self):
        self.assertEqual(self.idx.search('astronomy'),[])
        self.assertIn('No relevant',extractive_answer([]))
    def test_duplicate(self):
        self.assertEqual(len(LocalIndex(self.chunks+self.chunks).chunks),2)
    def test_bad_input(self):
        with self.assertRaises(ValueError): ingest_pdf('bad.pdf',b'')
    def test_valid_local_citation(self):
        sess=Mock(); sess.post.return_value.json.return_value={'message':{'content':'Twenty days [1].'}}
        a,ok=ollama_answer('vacation',self.idx.search('vacation'),'test:local',session=sess)
        self.assertTrue(ok); self.assertIn('[1]',a)
        self.assertEqual(sess.post.call_args.args[0],'http://127.0.0.1:11434/api/chat')
        self.assertFalse(sess.post.call_args.kwargs['allow_redirects'])
        self.assertFalse(sess.trust_env)
    def test_invalid_local_citation(self):
        sess=Mock(); sess.post.return_value.json.return_value={'message':{'content':'Wrong [99].'}}
        a,ok=ollama_answer('vacation',self.idx.search('vacation'),'test:local',session=sess)
        self.assertFalse(ok); self.assertIn('Relevant passages',a)
    def test_no_sources_no_api(self):
        sess=Mock(); _,ok=ollama_answer('astronomy',[],'test:local',session=sess)
        self.assertFalse(ok); sess.post.assert_not_called()

if __name__=='__main__': unittest.main()
