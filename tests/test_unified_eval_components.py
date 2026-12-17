import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from unified_eval_components import score_answer,fit_context
class UnifiedMetricTests(unittest.TestCase):
    def case(self):
        t=dict(target='planned_count',scope=dict(year='2024',province='江苏',subject_track='历史',major='英语'),action='adopt',required_ids=['plan'],assertion=dict(value=10,unit='人'));c=dict(target=t['target'],scope=t['scope'],action='adopt',value='10',unit='人',evidence_ids=['plan'],missing_fields=[],statement='计划10人');return {'claims':[c]},{'tasks':[t]},['plan']
    def test_correct_typed_claim(self):self.assertTrue(score_answer(*self.case())['typed_reference_complete'])
    def test_admitted_count_cannot_replace_plan(self):
        a,r,ids=self.case();a['claims'][0]['value']='11';self.assertFalse(score_answer(a,r,ids)['typed_reference_complete'])
    def test_same_value_wrong_scope_rejected(self):
        import copy
        a,r,ids=self.case();a=copy.deepcopy(a);a['claims'][0]['scope']['province']='安徽';self.assertFalse(score_answer(a,r,ids)['typed_reference_complete'])
    def test_citation_must_have_been_provided(self):self.assertFalse(score_answer(*self.case()[:2],[])['typed_reference_complete'])
    def test_abstaining_all_cannot_win(self):
        a,r,ids=self.case();a['claims'][0]['action']='unresolved';self.assertFalse(score_answer(a,r,ids)['typed_reference_complete'])
    def test_context_truncation_retains_valid_json(self):
        import json
        p=fit_context(dict(records=[{'text':'x'*1000}]*20,verified_tool_decisions=[]),3000);self.assertLessEqual(len(json.dumps(p,ensure_ascii=False)),3000);self.assertLess(len(p['records']),20)
if __name__=='__main__':unittest.main()
