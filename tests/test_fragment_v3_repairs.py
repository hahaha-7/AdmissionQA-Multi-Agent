import unittest
from reports.condition_fragments_v3.upstream import normalize
from reports.condition_fragments_v3.fallback import normalize as normalize_plan
from reports.condition_fragments_v3.contract_compat import Plan,compile_plan
from reports.condition_fragments_v2.schema import validate
from reports.condition_fragments_v1.core import infer

class V3RepairTests(unittest.TestCase):
    def test_native_plan_model_type_boundary(self):
        from unittest.mock import patch
        from reports.condition_fragments_v3 import fallback
        from src.task_contract import Plan as NativePlan
        from langchain_core.messages import AIMessage
        q='查2024年安徽历史类英语最低分。';obj=dict(scopes=[dict(id='s',basis='2024年安徽历史类英语',year='2024',province='安徽',subject_track='历史',major='英语')],tasks=[dict(id='t',source_text=q,role='requested',target='admission_min',operation='lookup',scope_refs=['s'])]);parsed=fallback.Plan.model_validate(obj)
        fake=type('Fake',(),{'invoke':lambda self,args:dict(parsed=parsed,raw=AIMessage(content='',tool_calls=[]))})()
        with patch.object(fallback,'CHAIN',fake):result=fallback.native_plan(q)
        self.assertEqual(result['task_contracts']['t:1']['status'],'ready')
    def test_empty_packet_removal_preserves_tasks_and_unknowns(self):
        q='查2024年英语最低分，省份没定。';raw=dict(fragments=[dict(id='f',quote='2024年英语',values=dict(year='2024',major='英语')),dict(id='empty',quote='省份没定',values={})],tasks=[dict(id='t',quote=q,role='requested',target='admission_min')],attachments=[dict(id='a',quote=q,task_id='t',fragment_ids=['f','empty'])],shares=[],unknowns=[dict(id='u',quote='省份没定',task_id='t',fields=['province'])]);obj,notes=normalize(raw);g=validate(q,obj);p=infer(g);self.assertEqual(len(obj['tasks']),1);self.assertEqual(len(obj['unknowns']),1);self.assertEqual(p['tasks'][0]['scope']['year'],'2024');self.assertTrue(notes)
    def test_same_scope_marker_is_accepted(self):
        q='2025年安徽历史类英语最低分，再查相同口径的计划。';p=Plan.model_validate(dict(scopes=[dict(id='s1',basis='2025年安徽历史类英语',year='2025',province='安徽',subject_track='历史',major='英语'),dict(id='s2',basis='再查相同口径的计划',inherit_from='s1',inherit_fields=['year','province','subject_track','major'])],tasks=[dict(id='t1',source_text='2025年安徽历史类英语最低分',role='requested',target='admission_min',operation='lookup',scope_refs=['s1']),dict(id='t2',source_text='再查相同口径的计划',role='requested',target='planned_count',operation='lookup',scope_refs=['s2'])]));c=compile_plan(q,p);self.assertEqual(c['cards']['t2:1']['status'],'ready')
    def test_null_unknown_is_still_missing_not_invented(self):
        p=Plan.model_validate(dict(scopes=[dict(id='s',basis='省份没定',unknown_fields=['province'])],tasks=[dict(id='t',source_text='省份没定',role='requested',target='admission_min',operation='lookup',scope_refs=['s'])]));p,n=normalize_plan(p);self.assertIsNone(p.scopes[0].province);self.assertEqual(p.scopes[0].unknown_fields,[]);self.assertTrue(n)
    def test_no_record_instruction_not_extra_assessment(self):
        p=Plan.model_validate(dict(scopes=[],tasks=[dict(id='t',source_text='如果快照没有最低分请如实说明，别改查年份',role='requested',target='evidence_review',operation='assess_evidence')]));p,n=normalize_plan(p);self.assertEqual(p.tasks[0].role,'background')
    def test_real_assessment_not_suppressed(self):
        p=Plan.model_validate(dict(scopes=[],tasks=[dict(id='t',source_text='如果快照没有说明来源，能否采信？',role='requested',target='evidence_review',operation='assess_evidence')]));p,n=normalize_plan(p);self.assertEqual(p.tasks[0].role,'requested')

if __name__=='__main__':unittest.main()
