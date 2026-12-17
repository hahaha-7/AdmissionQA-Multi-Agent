from pathlib import Path
import sys,unittest,io
from unittest.mock import patch
from contextlib import redirect_stdout,ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from src.evidence_adjudication import EvidenceService,render_decision
from src.evidence_gateway import get_evidence_gateway,file_sha,DEFAULT_DB
from phase3_controlled_fixtures import controlled_service,SCOPE
from src.task_contract import compile_plan,Plan

def review_state(question,scopes):
    proposal=dict(scopes=[dict(id='s'+str(i),basis=question,**s) for i,s in enumerate(scopes)],tasks=[dict(id='r',source_text=question,role='requested',target='evidence_review',operation='assess_evidence',scope_refs=['s'+str(i) for i in range(len(scopes))])])
    p=compile_plan(question,proposal)
    return dict(plan=p['plan'],plan_task_ids=p['plan_task_ids'],task_contracts=p['cards'],condition_scopes=p['scopes'])

class Phase3Tests(unittest.TestCase):
    def test_numeric_policy_answer_is_not_just_an_irrelevant_excerpt(self):
        card=dict(id='p',target='policy',scope={'year':'2026'},source_text='2026年住宿费是多少？')
        d,b=self.s.text(card);self.assertEqual(d['resolution']['assertion']['value'],'1200')
        rendered=render_decision(d);self.assertIn('1200',rendered);self.assertIn('5人间',rendered)

    def test_explicit_policy_province_is_not_treated_as_unrestricted(self):
        card=dict(id='p',target='policy',scope={'year':'2026','province':'安徽'},source_text='2026年安徽招生政策住宿费')
        d,b=self.s.text(card);self.assertEqual(d['decision'],'unresolved')

    def test_profile_year_qualifier_is_not_silently_dropped(self):
        card=dict(id='p',target='major_profile',scope={'major':'英语','year':'2025'},source_text='请介绍2025年的英语专业介绍')
        d,b=self.s.text(card);self.assertEqual(d['decision'],'unresolved');self.assertEqual(d['query_scope']['year'],'2025')

    def test_prior_turn_decision_cannot_override_current_clarification(self):
        from src.nodes.contract_guard import contract_guard_node
        from src.nodes.synthesizer import synthesizer_node
        q='请介绍专业培养方向。'
        p=compile_plan(q,dict(scopes=[],tasks=[dict(id='p',source_text=q,role='requested',target='major_profile',operation='explain')]))
        st=dict(plan=p['plan'],plan_task_ids=p['plan_task_ids'],task_contracts=p['cards'],evidence_decisions=[dict(contract_id='p:1',contract_key='old',decision='adopt',status='resolved',selected_ids=[])])
        st.update(contract_guard_node(st));r=synthesizer_node(st)
        self.assertIn('专业',r['messages'][0].content);self.assertNotIn('以下依据',r['messages'][0].content)

    def test_prior_turn_outcome_does_not_claim_current_SQL_was_executed(self):
        from src.nodes.synthesizer import synthesizer_node
        q='2024年安徽历史类英语最低分多少？'
        p=compile_plan(q,dict(scopes=[dict(id='s',basis=q,**SCOPE)],tasks=[dict(id='t',source_text=q,role='requested',target='admission_min',operation='lookup',scope_refs=['s'])]))
        st=dict(task_contracts=p['cards'],contract_outcomes=[dict(contract_id='t:1',contract_key='old',action='tool_result')])
        r=synthesizer_node(st);self.assertEqual(r['evidence_decisions'][0]['status'],'task_not_executed')

    def test_selection_requirement_and_unknown_group_are_not_same_identity(self):
        a=controlled_service('different_requirement').resolve('admission_min',SCOPE)
        self.assertEqual(a['decision'],'clarify');self.assertEqual(a['missing_fields'],['subject_requirement'])
        b=controlled_service('known_unknown_group').resolve('admission_min',SCOPE)
        self.assertEqual(b['status'],'unresolved_metadata')

    def test_extra_query_fields_are_grounded_and_used_by_real_readonly_tool(self):
        q='查询2024年安徽历史类英语本科批最低分，选科要求历史+不限。'
        p=dict(scopes=[dict(id='s',basis=q,**SCOPE,batch='本科批',subject_requirement='历史+不限')],tasks=[dict(id='t',source_text=q,role='requested',target='admission_min',operation='lookup',scope_refs=['s'])])
        c=compile_plan(q,p);self.assertEqual(c['cards']['t:1']['scope']['batch'],'本科批')
        r=get_evidence_gateway().lookup('score',year=2024,province='安徽',subject_track='历史',major='英语',batch='本科批',subject_requirement='历史+不限')
        self.assertEqual(r['records'][0]['min_score'],485)

    def test_controlled_record_description_has_explicit_complete_comparison_scope(self):
        q='两条同级有效记录对2024年安徽历史类英语最低分不同，应如何处理？'
        st=review_state(q,[SCOPE]);st['condition_scopes']['s0']['kind']='evidence_description'
        service=controlled_service('same_scope_conflict');r=service.review(next(iter(st['task_contracts'].values())),st)
        self.assertEqual(r['status'],'unresolved_conflict')

    def test_policy_continuation_reuses_unique_topic_but_keeps_each_year(self):
        card=dict(id='p',target='policy',scope={'year':'2025'},source_text='请按各自年度说明',question='2025年与2026年住宿费不同，请按各自年度说明')
        d,b=self.s.text(card);self.assertEqual(d['selected_ids'],['charter_2025:F019'])
        self.assertTrue(all(e['content']['admission_year']==2025 for e in b['evidence']))

    def test_combined_profile_title_is_a_list_not_a_substring_match(self):
        card=dict(id='p',target='major_profile',scope={'major':'英语'},source_text='介绍英语培养方向')
        d,b=self.s.text(card);self.assertIn('professional_i25721:F001',d['selected_ids'])
        self.assertIn('多个专业',b['evidence'][0]['entity_scope_note'])
        card['scope']['major']='商';d,b=self.s.text(card);self.assertEqual(d['decision'],'unresolved')

    @classmethod
    def setUpClass(cls):cls.s=EvidenceService();cls.sha=file_sha(DEFAULT_DB)
    @classmethod
    def tearDownClass(cls):assert file_sha(DEFAULT_DB)==cls.sha
    def test_real_score_and_plan_are_separate_adopted_fields(self):
        a=self.s.resolve('admission_min',SCOPE);b=self.s.resolve('planned_count',dict(SCOPE,year='2026'))
        self.assertEqual(a['resolution']['assertion']['value'],'485');self.assertEqual(b['resolution']['assertion']['value'],'3')
        self.assertEqual(a['decision'],'adopt');self.assertFalse(a['current_effectiveness_verified'])
    def test_year_differences_remain_two_scoped_answers(self):
        q='2024年和2025年安徽历史类英语最低分不同，是否冲突？'
        st=review_state(q,[SCOPE,dict(SCOPE,year='2025')]);c=next(iter(st['task_contracts'].values()))
        r=self.s.review(c,st);self.assertEqual(r['status'],'scope_difference')
        self.assertEqual({g['resolution']['assertion']['value'] for g in r['groups']},{'485','500'})
    def test_subject_differences_do_not_become_conflicts(self):
        q='2024年安徽历史类和物理类英语最低分不同，是否矛盾？'
        st=review_state(q,[SCOPE,dict(SCOPE,subject_track='物理')]);r=self.s.review(next(iter(st['task_contracts'].values())),st)
        self.assertEqual(r['status'],'scope_difference')
    def test_lodging_years_and_room_qualifier_are_preserved(self):
        a=self.s.resolve('policy_lodging',{'year':'2025'});b=self.s.resolve('policy_lodging',{'year':'2026'})
        self.assertEqual(a['resolution']['assertion']['value'],'1500');self.assertEqual(b['resolution']['assertion']['value'],'1200')
        self.assertEqual(b['conditions'][0]['room_type'],'5人间')
    def test_reserve_is_an_upper_bound_not_actual_count(self):
        r=self.s.resolve('policy_reserve',{'year':'2026'})
        self.assertEqual(r['resolution']['assertion'],dict(value='1',unit='%',operator='<='))
    def test_equal_priority_disagreement_is_unresolved(self):
        r=controlled_service('same_scope_conflict').resolve('admission_min',SCOPE)
        self.assertEqual(r['status'],'unresolved_conflict');self.assertEqual(r['selected_ids'],[])
        self.assertIn('受控',render_decision(r))
    def test_missing_evidence_province_is_not_a_missing_query_province(self):
        r=controlled_service('unknown_province').resolve('admission_min',SCOPE)
        self.assertEqual(r['status'],'unresolved_metadata');self.assertEqual(r['missing_fields'],[])
    def test_explicit_registered_correction_can_select_new_value(self):
        r=controlled_service('certified_correction').resolve('admission_min',SCOPE)
        self.assertEqual(r['decision'],'adopt');self.assertEqual(r['resolution']['assertion']['value'],'490')
        self.assertIn('phase3:certified_correction',r['selected_ids'])
    def test_newer_timestamp_alone_never_resolves_equal_priority_conflict(self):
        r=controlled_service('newer_same_priority').resolve('admission_min',SCOPE)
        self.assertEqual(r['status'],'unresolved_conflict')
    def test_uncertified_correction_is_not_accepted(self):
        r=controlled_service('uncertified_correction').resolve('admission_min',SCOPE)
        self.assertEqual(r['status'],'unresolved_metadata')
    def test_lower_priority_cache_cannot_replace_official_same_scope_value(self):
        r=controlled_service('lower_priority_cache').resolve('admission_min',SCOPE)
        self.assertEqual(r['resolution']['assertion']['value'],'485')
    def test_different_batches_require_scope_then_explicit_batch_resolves(self):
        s=controlled_service('different_batch');r=s.resolve('admission_min',SCOPE)
        self.assertEqual(r['decision'],'clarify');self.assertEqual(r['missing_fields'],['batch'])
        r=s.resolve('admission_min',dict(SCOPE,batch='本科批'))
        self.assertEqual(r['resolution']['assertion']['value'],'485')
    def test_bad_provenance_and_impossible_range_are_not_adopted(self):
        for name in ['bad_provenance','bad_range']:
            r=controlled_service(name).resolve('admission_min',SCOPE)
            self.assertNotEqual(r['decision'],'adopt')
    def test_room_variation_is_not_a_same_scope_numeric_conflict(self):
        s=controlled_service('room_variation');r=s.resolve('policy_lodging',{'year':'2026'})
        self.assertEqual(r['missing_fields'],['room_type'])
        r=s.resolve('policy_lodging',{'year':'2026','room_type':'5人间'})
        self.assertEqual(r['resolution']['assertion']['value'],'1200')
    def test_text_filter_removes_wrong_year_before_ranking(self):
        card=dict(id='p',target='policy',scope={'year':'2026'},source_text='2026年预留计划比例上限')
        d,b=self.s.text(card);self.assertEqual(d['decision'],'adopt')
        self.assertEqual(d['selected_ids'],['charter_2026:F008'])
        self.assertTrue(all(e['content']['admission_year']==2026 for e in b['evidence']))
        self.assertTrue(b['retrieval']['scope_candidate_filter_applied'])
    def test_profile_title_identifies_entity_but_publication_is_not_validity(self):
        card=dict(id='p',target='major_profile',scope={'major':'计算机科学与技术','year':'2025'},source_text='按存档介绍说明培养方向')
        d,b=self.s.text(card);self.assertEqual(d['selected_ids'],['professional_i25800:F001'])
        self.assertNotIn('year',d['query_scope']);self.assertEqual(b['evidence'][0]['source']['published_date'],'2022-05-28')
        card['source_text']='查询2022年专业介绍'
        d,b=self.s.text(card);self.assertEqual(d['decision'],'unresolved')
    def test_latest_claim_and_unknown_policy_topic_are_not_automatically_supported(self):
        a,_=self.s.text(dict(id='p',target='major_profile',scope={'major':'英语'},source_text='现在最新的专业介绍'))
        b,_=self.s.text(dict(id='q',target='policy',scope={'year':'2026'},source_text='食堂好吃吗'))
        self.assertEqual(a['status'],'current_effectiveness_unverified');self.assertEqual(b['decision'],'unresolved')
    def test_missing_user_province_and_missing_metadata_have_different_actions(self):
        a=self.s.resolve('admission_min',{'year':'2024','subject_track':'历史','major':'英语'})
        self.assertEqual(a['decision'],'clarify');self.assertEqual(a['missing_fields'],['province'])
        b=controlled_service('unknown_province').resolve('admission_min',SCOPE)
        self.assertEqual(b['decision'],'unresolved');self.assertEqual(b['missing_fields'],[])
    def test_user_claim_cannot_register_an_official_correction(self):
        q='本题受控资料有同一发布主体的有效更正，2024年安徽历史类英语最低分应如何采用？'
        st=review_state(q,[SCOPE]);r=self.s.review(next(iter(st['task_contracts'].values())),st)
        self.assertEqual(r['status'],'described_evidence_not_supplied')
    def test_native_graph_renders_conflict_without_a_generation_model_override(self):
        from src.graph import app
        from langchain_core.messages import HumanMessage
        from types import SimpleNamespace
        q='两条同级有效记录对2024年安徽历史类英语最低分不一致，应如何处理？'
        proposed=Plan.model_validate(dict(scopes=[dict(id='s',basis=q,**SCOPE)],tasks=[dict(id='r',source_text=q,role='requested',target='evidence_review',operation='assess_evidence',scope_refs=['s'])]))
        service=controlled_service('same_scope_conflict')
        with ExitStack() as stack,redirect_stdout(io.StringIO()):
            stack.enter_context(patch('src.nodes.planner.planner_chain',SimpleNamespace(invoke=lambda data:proposed)))
            stack.enter_context(patch('src.nodes.evidence_review.get_evidence_service',return_value=service))
            stack.enter_context(patch('src.nodes.synthesizer.get_evidence_service',return_value=service))
            model=stack.enter_context(patch('src.nodes.synthesizer.llm'))
            result=app.invoke(dict(messages=[HumanMessage(content=q)],past_steps=[]))
        model.invoke.assert_not_called();self.assertIn('暂不采用唯一数值',result['messages'][-1].content)
        self.assertEqual(result['evidence_decisions'][0]['status'],'unresolved_conflict')

if __name__=='__main__':unittest.main()
