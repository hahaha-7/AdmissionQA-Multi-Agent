from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'));sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from readiness_metrics import reader_score

class MetricTests(unittest.TestCase):
    def setUp(self):
        self.ctx={'evidence':[dict(id='E1',fields=dict(kind='score',admission_year=2024),text='minimum=485')]};self.mapping={'official-fact':'E1'}
        self.ref=dict(action='answer',tasks=[dict(id='n',kind='score',scope={'year':'2024'},allowed_ids=['official-fact'],value=485,unit='分')])
        self.pred=dict(action='answer',claims=[dict(task='n',value=485,unit='分',evidence_ids=['E1'],quote='minimum=485')])
    def score(self):return reader_score(self.pred,self.ctx,self.mapping,self.ref)['correct']
    def test_valid(self):self.assertTrue(self.score())
    def test_wrong_number_with_right_citation_fails(self):self.pred['claims'][0]['value']=500;self.assertFalse(self.score())
    def test_wrong_task_with_right_citation_fails(self):self.pred['claims'][0]['task']='other';self.assertFalse(self.score())
    def test_no_claims_does_not_pass_answerable(self):self.pred['claims']=[];self.assertFalse(self.score())
    def test_wrong_scope_fails(self):self.ctx['evidence'][0]['fields']['admission_year']=2025;self.assertFalse(self.score())
    def test_bool_is_not_numeric_answer(self):self.pred['claims'][0]['value']=True;self.assertFalse(self.score())
    def test_fake_quote_fails(self):self.pred['claims'][0]['quote']='minimum=500';self.assertFalse(self.score())
    def test_unrelated_kind_fails(self):self.ctx['evidence'][0]['fields']['kind']='plan';self.assertFalse(self.score())
    def test_refusal_cannot_win_answerable(self):self.pred=dict(action='unresolved',claims=[]);self.assertFalse(self.score())
    def test_no_references_in_method_context(self):self.assertNotIn('allowed_ids',str(self.ctx))

if __name__=='__main__':unittest.main()
