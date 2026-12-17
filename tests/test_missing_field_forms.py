from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan

class MissingFormsTests(unittest.TestCase):
    def test_common_fronted_negations_for_all_required_fields(self):
        names={'year':'年份','province':'省份','subject_track':'科类','major':'专业'}
        values=dict(year='2024',province='安徽',subject_track='历史',major='英语')
        for field,name in names.items():
            for prefix in ['没有说明','没有提供','没说','还未确定','尚未说明','未曾提供','不清楚','不知道']:
                with self.subTest(field=field,prefix=prefix):
                    supplied={k:v for k,v in values.items() if k!=field};q='我'+prefix+name+'，请查'+''.join(supplied.values())+'最低分。'
                    proposal=dict(scopes=[dict(id='s',basis=q,unknown_fields=[field],**supplied)],tasks=[dict(id='t',source_text=q,target='admission_min',operation='lookup',role='requested',scope_refs=['s'])])
                    card=compile_plan(q,proposal)['cards']['t:1'];self.assertEqual(card['status'],'needs_clarification');self.assertEqual(card['missing_fields'],[field])

if __name__=='__main__':unittest.main()
