from pathlib import Path
import unittest,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from src.task_contract import compile_plan
from src.evidence_adjudication import EvidenceService
from readiness_metrics_v2 import reader_score

class FinalTests(unittest.TestCase):
    def test_policy_lookup_keeps_text_channel(self):
        q='2026年五人间住宿费是多少？';p=dict(scopes=[dict(id='s',basis=q,year='2026',room_type='五人间')],tasks=[dict(id='t',source_text=q,target='policy',operation='lookup',role='requested',scope_refs=['s'])])
        c=compile_plan(q,p)['cards']['t:1'];self.assertEqual(c['channel'],'text');self.assertEqual(EvidenceService().text(c)[0]['decision'],'adopt')
    def test_applicability_question_is_assessment(self):
        q='网页发布日期是否足以证明2026年政策适用？';p=dict(scopes=[],tasks=[dict(id='t',source_text=q,target='evidence_metadata',operation='attributes',role='requested',metadata_fields=['published_date'])])
        c=compile_plan(q,p)['cards']['t:1'];self.assertEqual(c['target'],'evidence_review')
    def test_multi_scope_assessment_keeps_all_conditions_and_one_request(self):
        q='2024年资料可以作为2025年政策依据吗？';p=dict(scopes=[dict(id='a',basis=q,year='2024'),dict(id='b',basis=q,year='2025')],tasks=[dict(id='t',source_text=q,target='evidence_review',operation='assess_evidence',role='requested',scope_refs=['a','b'])])
        c=compile_plan(q,p);self.assertEqual(sum(x['role']=='requested' for x in c['cards'].values()),1);self.assertEqual({x['scope']['year'] for x in c['cards'].values()},{'2024','2025'});self.assertEqual(c['cards']['t:2']['assessed_by'],'t:1')
    def test_separate_assessments_not_collapsed(self):
        q='评估第一份资料；再评估第二份资料。';p=dict(scopes=[],tasks=[dict(id=str(i),source_text=t,target='evidence_review',operation='assess_evidence',role='requested') for i,t in enumerate(['评估第一份资料','再评估第二份资料'])])
        self.assertEqual(sum(x['role']=='requested' for x in compile_plan(q,p)['cards'].values()),2)
    def score(self,quote,value=1200):
        ctx={'evidence':[dict(id='E1',fields=dict(kind='charter_clause',admission_year=2026),text='住宿费为\n1200\n元/生/学年。')]}
        pred=dict(action='answer',claims=[dict(task='p',value=value,unit='元/生/学年',evidence_ids=['E1'],quote=quote)])
        ref=dict(action='answer',tasks=[dict(id='p',kind='charter_clause',scope={'year':'2026'},allowed_ids=['f'],value=1200,unit='元/生/学年')]);return reader_score(pred,ctx,{'f':'E1'},ref)
    def test_pdf_linebreak_normalization_is_reported(self):
        result=self.score('住宿费为1200元/生/学年。');self.assertTrue(result['correct']);self.assertFalse(result['literal_quote_strict_correct'])
    def test_normalization_does_not_fix_wrong_value(self):self.assertFalse(self.score('住宿费为1200元/生/学年。',1500)['correct'])
    def test_normalization_does_not_accept_fabricated_quote(self):self.assertFalse(self.score('住宿费为1500元/生/学年。')['correct'])

if __name__=='__main__':unittest.main()
