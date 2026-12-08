import unittest
import pymupdf
from engine import ingest_pdf, LocalIndex
from intelligence import answer, extract_rows, chart_data, Row

class V03Tests(unittest.TestCase):
    def setUp(self):
        with pymupdf.open() as d:
            p=d.new_page()
            p.insert_text((30,30),'Products and Services Performance')
            p.insert_text((30,50),'(dollars in millions)')
            for x,y in [(280,'2024'),(390,'2023'),(500,'2022')]: p.insert_text((x,80),y)
            for i,(label,values) in enumerate([('Hardware',('400','300','250')),('Services',('600','500','450')),('Total net sales',('1,000','800','700'))]):
                yy=110+i*20;p.insert_text((30,yy),label)
                for x,v in zip((275,385,495),values):p.insert_text((x,yy),'$ '+v)
            p.insert_text((30,195),'Hardware net sales increased during 2024 compared to 2023 due to higher demand.')
            p=d.new_page();p.insert_text((30,30),'CONSOLIDATED STATEMENTS OF OPERATIONS');p.insert_text((30,50),'(In millions)')
            for x,y in [(280,'2024'),(390,'2023'),(500,'2022')]: p.insert_text((x,80),y)
            p.insert_text((30,110),'Net income')
            for x,v in zip((275,385,495),('200','180','160')):p.insert_text((x,110),'$ '+v)
            self.data=d.tobytes()
        chunks,_=ingest_pdf('other-company.pdf',self.data,chunk_words=25,overlap=6)
        self.idx=LocalIndex(chunks);self.rows=extract_rows('other-company.pdf',self.data)
    def get(self,q): return answer(q,self.idx,self.rows)
    def test_three_years_and_chart(self):
        q='Compare net income for 2022, 2023 and 2024.';a,h,l=self.get(q)
        self.assertIn('2022: $0.160 billion',a);self.assertIn('2023: $0.180 billion',a);self.assertIn('2024: $0.200 billion',a)
        self.assertEqual(chart_data(l,h,q)['values'],{2022:.16,2023:.18,2024:.2})
    def test_subset_chart(self):
        q='Compare net income for 2022 and 2024.';a,h,l=self.get(q);self.assertEqual(set(chart_data(l,h,q)['values']),{2022,2024})
    def test_unknown_comparison_period(self): self.assertIn('not found',self.get('Compare net income for 2024 and 2030.')[0])
    def test_share(self):
        a,h,l=self.get('What percentage of total revenue came from Hardware sales in 2024?');self.assertIn('40.00%',a);self.assertEqual(len(h),2)
    def test_share_unsupported(self): self.assertIn('No percentage calculated',self.get('What percentage of total revenue came from Hardware sales in 2030?')[0])
    def test_causal(self):
        a,h,l=self.get('Why did Hardware net sales increase in 2024?');self.assertIn('due to higher demand',a);self.assertEqual(h[0].chunk.page,1)
    def test_wrong_causal_year(self): self.assertNotEqual(self.get('Why did Hardware net sales increase in 2023?')[2],'Extracted causal evidence · report wording')
    def test_conflicting_rows(self):
        self.rows.append(Row('other-company.pdf',3,'Net income',{2024:'999',2023:'180',2022:'160'},'dollars millions','Other'))
        self.assertIn('not found',self.get('Compare net income for 2022, 2023 and 2024.')[0])
    def test_wrong_direction(self): self.assertNotEqual(self.get('Why did Hardware net sales decrease in 2024?')[2],'Extracted causal evidence · report wording')
if __name__=='__main__':unittest.main()
