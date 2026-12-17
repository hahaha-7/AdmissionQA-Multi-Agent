import unittest
from unittest.mock import patch
from reports.condition_fragments_v2.schema import capability_reason,validate,review_hints
from reports.condition_fragments_v2.evaluation import score,normalize_sibling_duplicates
from reports.condition_fragments_v1.core import infer

Q='英语最低分和计划都查2024年，省份还没定，科类已确定历史类。'
def raw():
    return dict(fragments=[dict(id='f',quote='英语最低分和计划都查2024年',values=dict(year='2024',major='英语')),dict(id='s',quote='科类已确定历史类',values={'subject_track':'历史'})],tasks=[dict(id='t',quote='英语最低分和计划都查2024年',intent_quote='最低分',role='requested',target='admission_min')],attachments=[dict(id='a',quote=Q,task_id='t',fragment_ids=['f','s'])],shares=[],unknowns=[dict(id='u',quote='省份还没定',task_id='t',fields=['province'])])

class RepairTests(unittest.TestCase):
    def test_known_fields_preserved_when_only_province_unknown(self):
        p=infer(validate(Q,raw()));self.assertEqual(p['tasks'][0]['scope'],dict(year='2024',subject_track='历史',major='英语'));self.assertEqual(p['tasks'][0]['missing_fields'],['province'])
    def test_uncertainty_cannot_expand_to_known_subject(self):
        b=raw();b['unknowns'][0]['fields'].append('subject_track')
        with self.assertRaisesRegex(ValueError,'uncertainty_expanded'):validate(Q,b)
    def test_missing_field_is_not_unsupported(self):
        b=raw();b['unsupported_reason']='省份未定'
        with self.assertRaisesRegex(ValueError,'unsupported_is_not'):validate(Q,b)
    def test_negated_effectiveness_inference_does_not_gate(self):
        self.assertIsNone(capability_reason('介绍专业存档，别把查分年度当介绍生效期。'))
        self.assertIsNotNone(capability_reason('判断该政策何时生效。'))
    def test_actual_extra_dimensions_still_gate(self):
        for q in ['本科批最低分','五人间住宿费','历史+不限的计划','目前最新有效的专业介绍']:self.assertIsNotNone(capability_reason(q))
    def test_plan_type_mismatch_detected(self):
        b=raw();b['tasks'][0]['intent_quote']='计划'
        with self.assertRaisesRegex(ValueError,'intent_target_mismatch'):validate(Q,b)
    def test_unlinked_postposed_scope_triggers_review_not_silent_binding(self):
        b=raw();b['attachments'][0]['fragment_ids']=['f'];g=validate(Q,b);h=review_hints(Q,g);self.assertTrue(any(x.get('field')=='subject_track' for x in h));self.assertNotIn('subject_track',infer(g)['tasks'][0]['scope'])
    def test_possible_omitted_plan_is_advisory(self):
        h=review_hints(Q,validate(Q,raw()));self.assertTrue(any(x.get('target')=='planned_count' for x in h))
    def test_default_graph_identity(self):
        from src.fragment_repair_graph import build_app
        from src.graph import app
        self.assertIs(build_app(),app)
    def duplicate_case(self):
        cards={i:dict(id=i,parent_task_id='p',role='requested',target='policy',operation='explain',scope=scope,status='ready',source_text='按2026年章程解释五人间住宿费') for i,scope in [('p:1',{'year':'2026'}),('p:2',{'year':'2026','room_type':'5人间'})]}
        ds=[dict(contract_id=i,decision='adopt',selected_ids=['fee'],query_scope=c['scope']) for i,c in cards.items()]
        ref=dict(tasks=[dict(target='policy',scope=dict(year='2026',room_type='5人间'),action='adopt',required_ids=['fee'],missing_fields=[],attributes={})]);return {'task_contracts':cards},dict(trace=[],decisions=ds),ref
    def test_equivalent_siblings_business_pass_strict_retained(self):
        r=score(*self.duplicate_case());self.assertTrue(r['business_correct']);self.assertFalse(r['original_business_correct']);self.assertEqual(len(r['removed_equivalent_siblings']),1)
    def test_different_source_adoption_never_hidden(self):
        s,e,r=self.duplicate_case();e['decisions'][0]['selected_ids']=['wrong'];self.assertFalse(score(s,e,r)['business_correct'])
    def test_different_parent_or_conflicting_scope_not_collapsed(self):
        s,e,r=self.duplicate_case();s['task_contracts']['p:2']['parent_task_id']='other';self.assertEqual(normalize_sibling_duplicates(s,e)[1],[])
        s,e,r=self.duplicate_case();e['decisions'][0]['query_scope']['year']='2025';self.assertEqual(normalize_sibling_duplicates(s,e)[1],[])
    def test_429_does_not_trigger_native_fallback(self):
        from reports.condition_fragments_v2.adapter import plan
        class Limit(Exception):status_code=429
        with patch('reports.condition_fragments_v2.adapter.extract',side_effect=Limit()),patch('reports.condition_fragments_v2.adapter.native_plan') as fallback:
            with self.assertRaises(Limit):plan(Q)
            fallback.assert_not_called()
    def test_bounded_extract_repairs_incorrect_unsupported(self):
        from reports.condition_fragments_v2 import upstream
        from reports.condition_fragments_v2.schema import Frame
        bad=raw();bad['unsupported_reason']='省份未定';good=raw();fake=type('Fake',(),{})();responses=iter([dict(parsed=Frame.model_validate(bad)),dict(parsed=Frame.model_validate(good))]);fake.invoke=lambda args:next(responses)
        with patch.object(upstream,'CHAIN',fake):result=upstream.extract(Q)
        self.assertTrue(result['audit']['repair_attempted'])
    def test_live_optional_graph_uses_native_sql(self):
        from src.fragment_repair_graph import build_app
        from langchain_core.messages import HumanMessage
        from reports.condition_fragments_v1.adapter import to_contracts
        b=raw();b['fragments'].append(dict(id='p',quote='省份还没定',values={}))
        q='查2024年安徽历史类英语最低分。';b=dict(fragments=[dict(id='f',quote='2024年安徽历史类英语',values=dict(year='2024',province='安徽',subject_track='历史',major='英语'))],tasks=[dict(id='t',quote=q,role='requested',target='admission_min')],attachments=[dict(id='a',quote=q,task_id='t',fragment_ids=['f'])],shares=[],unknowns=[]);g=validate(q,b);state=to_contracts(g,infer(g))
        with patch('reports.condition_fragments_v2.adapter.plan',return_value=dict(state=state,diagnostics={'fallback':False})):
            result=build_app(True).invoke(dict(messages=[HumanMessage(content=q)]))
        self.assertIn('485',result['messages'][-1].content)

if __name__=='__main__':unittest.main()
