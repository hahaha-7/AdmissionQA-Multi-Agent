from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan

class AbsenceQuoteTests(unittest.TestCase):
    def proposal(self,q,two=False):
        scopes=[dict(id='s',basis='2024年安徽英语最低分',year='2024',province='安徽',major='英语',unknown_fields=['subject_track'])]
        tasks=[dict(id='t',source_text='查询2024年安徽英语最低分',target='admission_min',operation='lookup',role='requested',scope_refs=['s'])]
        if two:
            scopes.append(dict(id='x',basis='2025年安徽英语最低分',year='2025',province='安徽',major='英语'));tasks.append(dict(id='u',source_text='查询2025年安徽英语最低分',target='admission_min',operation='lookup',role='requested',scope_refs=['x']))
        return dict(scopes=scopes,tasks=tasks)
    def test_unique_request_can_ground_an_adjacent_absence_clause(self):
        q='没有说明科类，查询2024年安徽英语最低分。';c=compile_plan(q,self.proposal(q));self.assertEqual(c['cards']['t:1']['status'],'needs_clarification')
        note=c['scopes']['s']['normalizations'][0];self.assertEqual(q[slice(*note['source_span'])],note['basis'])
    def test_two_requests_cannot_borrow_ambiguous_absence(self):
        q='没有说明科类，查询2024年安徽英语最低分，再查询2025年安徽英语最低分。';c=compile_plan(q,self.proposal(q,True));self.assertIn('unknown_field_without_quote:subject_track',c['cards']['t:1']['issues'])
    def test_absence_cannot_cross_sentence(self):
        q='没有说明科类。查询2024年安徽英语最低分。';c=compile_plan(q,self.proposal(q));self.assertIn('unknown_field_without_quote:subject_track',c['cards']['t:1']['issues'])

if __name__=='__main__':unittest.main()
