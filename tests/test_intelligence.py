import unittest
import pymupdf
from engine import ingest_pdf, LocalIndex
from intelligence import extract_rows, answer

class IntelligenceTests(unittest.TestCase):
    def fixture(self):
        with pymupdf.open() as d:
            p=d.new_page()
            p.insert_text((30,30),'CONSOLIDATED STATEMENTS OF OPERATIONS')
            p.insert_text((30,50),'(In millions)')
            for x,y in [(340,'2024'),(450,'2023')]: p.insert_text((x,80),y)
            for i,(label,a,b) in enumerate([('Total net sales','1,500','1,000'),('Net income','300','250'),('Total current assets','600','500'),('Total current liabilities','400','300')]):
                y=110+i*20; p.insert_text((30,y),label);p.insert_text((330,y),'$ '+a);p.insert_text((440,y),'$ '+b)
            p=d.new_page();p.insert_text((30,40),'The monthly subscription costs PKR 400. The one-time setup fee is PKR 100.')
            p.insert_text((30,60),'The company has 17 employees.')
            return d.tobytes()
    def setUp(self):
        data=self.fixture(); chunks,_=ingest_pdf('fixture.pdf',data);self.idx=LocalIndex(chunks);self.rows=extract_rows('fixture.pdf',data)
    def check(self,q,expected):
        a,h,l=answer(q,self.idx,self.rows);self.assertIn(expected,a);return h
    def test_financial(self): self.check('What were total net sales in 2024?','1.500 billion')
    def test_unknown_year(self): self.assertFalse(self.check('Net income in 2030?','not supported'))
    def test_margin(self): self.check('Calculate net profit margin for 2024','20.00%')
    def test_ratio(self): self.check('Calculate current ratio for 2024','1.50')
    def test_comparison(self): self.check('Did net income increase or decrease compared with 2023?','0.050 billion')
    def test_fee(self): self.check('How much would I pay for three months including the setup fee?','PKR 1,300')
    def test_indirect(self): self.check('How much do I need to pay every month?','PKR 400')
    def test_roman(self): self.check('Is idaray mein kitne mulazim hain?','17 employees')
    def test_citation(self): self.assertEqual(self.check('Net income in 2024?','300 million')[0].chunk.page,1)
if __name__=='__main__':unittest.main()
