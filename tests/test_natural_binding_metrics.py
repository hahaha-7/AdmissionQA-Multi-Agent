from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reports.condition_graph_v1.natural.metrics import score

class NaturalMetricTests(unittest.TestCase):
    def setup_case(self,major='英语',action='adopt',missing=()):
        scope=dict(year='2024',province='安徽',subject_track='历史',major=major)
        if missing:scope={k:v for k,v in scope.items() if k not in missing}
        card=dict(id='t',target='admission_min',scope=scope,role='requested',status='ready',source_text='查最低分',operation='lookup')
        d=dict(contract_id='t',decision=action,status='resolved',selected_ids=['english' if major=='英语' else 'management'],missing_fields=list(missing))
        state={'task_contracts':{'t':card}};execution={'decisions':[d],'trace':[]}
        ref={'tasks':[dict(target='admission_min',scope=dict(year='2024',province='安徽',subject_track='历史',major='英语'),action='adopt',required_ids=['english'],missing_fields=[],attributes={})]}
        return state,execution,ref
    def test_correct_source(self):self.assertTrue(score(*self.setup_case())['business_correct'])
    def test_same_numeric_value_different_major_is_not_correct(self):
        result=score(*self.setup_case('工商管理'));self.assertFalse(result['business_correct']);self.assertEqual(result['wrong_adoptions'],1)
    def test_refusal_cannot_win_answerable_question(self):
        result=score(*self.setup_case(action='unresolved'));self.assertFalse(result['business_correct'])
    def test_overasking_is_recorded(self):
        result=score(*self.setup_case(action='clarify',missing=['province']));self.assertFalse(result['business_correct']);self.assertEqual(result['overclarifications'],1)
    def test_wrong_source_id_cannot_pass(self):
        s,e,r=self.setup_case();e['decisions'][0]['selected_ids']=['wrong'];self.assertFalse(score(s,e,r)['business_correct'])

if __name__=='__main__':unittest.main()
