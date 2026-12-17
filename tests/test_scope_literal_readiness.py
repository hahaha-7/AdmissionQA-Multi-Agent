from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan
from src.evidence_adjudication import EvidenceService

def policy(q,scope):
    p=dict(scopes=[dict(id='s',basis=q,**scope)],tasks=[dict(id='t',source_text=q,role='requested',target='policy',operation='explain',scope_refs=['s'])])
    return compile_plan(q,p)['cards']['t:1']

class LiteralTests(unittest.TestCase):
    def test_cohort_is_local_and_has_a_real_span(self):
        q='2025级被录取的新同学进校后还要重新体检和资格检查吗？';c=policy(q,{})
        self.assertEqual(c['scope']['year'],'2025');b=c['literal_bindings'][0]
        self.assertEqual(q[slice(*b['source_span'])],b['quote']);d,_=EvidenceService().text(c);self.assertEqual(d['decision'],'adopt')
    def test_generic_dorm_is_not_a_room_constraint(self):
        c=policy('2026年的宿舍每生每学年收多少住宿费？',{'year':'2026','room_type':'宿舍'})
        self.assertNotIn('room_type',c['scope']);d,_=EvidenceService().text(c)
        self.assertEqual(d['resolution']['assertion']['value'],'1200')
    def test_chinese_room_number_preserved_and_canonicalized(self):
        c=policy('2026年五人间住宿费多少？',{'year':'2026','room_type':'五人间'})
        self.assertEqual(c['scope']['room_type'],'5人间');d,_=EvidenceService().text(c);self.assertEqual(d['decision'],'adopt')
    def test_unknown_specific_room_never_falls_back_to_known_room(self):
        c=policy('2026年四人间住宿费多少？',{'year':'2026','room_type':'四人间'})
        d,_=EvidenceService().text(c);self.assertNotEqual(d['decision'],'adopt')
    def test_graduation_year_is_not_admission_year(self):
        c=policy('2025届毕业生的入学复查是如何规定的？',{'year':'2025'})
        self.assertEqual(c['status'],'needs_review');self.assertIn('graduation_year_not_admission_year',c['issues'])
    def test_no_grade_or_year_does_not_gain_a_year(self):
        c=policy('新生入校要检查什么？',{})
        self.assertNotIn('year',c['scope']);d,_=EvidenceService().text(c);self.assertEqual(d['decision'],'clarify')
    def test_background_cohort_does_not_fill_different_policy_request(self):
        q='我是2025级学生；请说明住宿费。'
        p=dict(scopes=[],tasks=[dict(id='b',source_text='我是2025级学生',role='background',target='policy',operation='explain'),dict(id='t',source_text='请说明住宿费',role='requested',target='policy',operation='explain')])
        c=compile_plan(q,p)['cards']['t:1'];self.assertNotIn('year',c['scope'])
    def test_two_cohorts_do_not_choose_the_last(self):
        c=policy('2024级与2025级新生的复查要求有何不同？',{})
        self.assertNotIn('year',c['scope'])
    def test_two_explicit_rooms_are_not_dropped_as_generic(self):
        c=policy('2026年四人间和五人间宿舍住宿费各多少？',{'year':'2026','room_type':'宿舍'})
        self.assertIn('ambiguous_specific_room_type',c['issues']);self.assertEqual(c['status'],'needs_review')
    def test_unrecognized_specific_room_is_reviewed(self):
        c=policy('2026年豪华间住宿费多少？',{'year':'2026','room_type':'豪华间'})
        self.assertIn('unsupported_specific_room_type',c['issues'])

if __name__=='__main__':unittest.main()
