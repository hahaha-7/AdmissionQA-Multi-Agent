from pathlib import Path
import unittest,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan
from src.evidence_adjudication import EvidenceService
from src.evidence_attributes import requested_attributes

def single(q,target='policy',scope=None,**kw):
    return compile_plan(q,dict(scopes=[dict(id='s',basis=q,**(scope or {}))],tasks=[dict(id='t',source_text=q,role='requested',target=target,operation='attributes' if target=='evidence_metadata' else 'explain',scope_refs=['s'],**kw)]))

class FollowupTests(unittest.TestCase):
    def test_fronted_missing_province(self):
        q='想查2024年英语历史类最低分，我还没确定省份。'
        p=dict(scopes=[dict(id='s',basis=q,year='2024',major='英语',subject_track='历史',unknown_fields=['province'])],tasks=[dict(id='t',source_text=q,role='requested',target='admission_min',operation='lookup',scope_refs=['s'])])
        c=compile_plan(q,p)['cards']['t:1'];self.assertEqual(c['status'],'needs_clarification');self.assertEqual(c['missing_fields'],['province'])
    def test_now_only_is_a_discourse_marker(self):
        c=single('现在只介绍金融学的培养方向。','major_profile',{'major':'金融学'})['cards']['t:1'];d,_=EvidenceService().text(c);self.assertEqual(d['decision'],'adopt')
    def test_latest_remains_unverified(self):
        c=single('请提供金融学最新专业介绍。','major_profile',{'major':'金融学'})['cards']['t:1'];d,_=EvidenceService().text(c);self.assertEqual(d['status'],'current_effectiveness_unverified')
    def test_now_fee_is_current_information(self):
        c=single('2026年现在住宿费是多少？',scope={'year':'2026'})['cards']['t:1'];d,_=EvidenceService().text(c);self.assertEqual(d['status'],'current_effectiveness_unverified')
    def test_archive_is_not_a_date_request(self):
        c=single('按专业介绍存档回答。','evidence_metadata',metadata_fields=['published_date','url'])['cards']['t:1'];self.assertEqual(c['status'],'skip')
    def test_effectiveness_assessment_is_not_date_lookup(self):
        q='介绍页面发布日期是否能直接当作2025年招生政策生效依据？'
        self.assertEqual(requested_attributes(q),[]);c=single(q,'evidence_metadata',metadata_fields=['published_date'])['cards']['t:1'];self.assertEqual(c['target'],'evidence_review');self.assertEqual(c['operation'],'assess_evidence')
    def test_date_lookup_with_primary_text_remains_requested(self):
        q='介绍英语培养方向，并给出介绍页面发布日期。'
        c=single(q,'evidence_metadata',metadata_fields=['published_date'])['cards']['t:1'];self.assertEqual(c['role'],'requested');self.assertEqual(c['target'],'evidence_metadata')
    def test_missing_slot_does_not_cross_sentence(self):
        q='我还没确定省份。年份已经确定为2024年。'
        proposal=dict(scopes=[dict(id='s',basis=q,year='2024',unknown_fields=['year'])],tasks=[dict(id='t',source_text=q,role='requested',target='policy',operation='explain',scope_refs=['s'])])
        c=compile_plan(q,proposal)['cards']['t:1'];self.assertIn('unknown_field_without_quote:year',c['issues'])

if __name__=='__main__':unittest.main()
