from pathlib import Path
import sys,unittest,io
from contextlib import redirect_stdout
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan,Plan,active_card,locate
from src.nodes.contract_guard import contract_guard_node
from src.nodes.data_analyst import sql_generator_node,sql_executor_node
from src.nodes.router import task_router

def scope(id,basis,year='2024',province='安徽',subject_track='历史',major='英语',**extra):
    return dict(id=id,basis=basis,year=year,province=province,subject_track=subject_track,major=major,**extra)
def task(id,text,refs,**extra):
    return dict(id=id,source_text=text,scope_refs=refs,role='requested',target='admission_min',operation='lookup',**extra)
def state(compiled):return dict(plan=compiled['plan'],plan_task_ids=compiled['plan_task_ids'],task_contracts=compiled['cards'])

class TaskContractTests(unittest.TestCase):
    def test_same_year_shares_only_year_with_policy_task(self):
        q='2024年安徽历史类英语最低分多少？同年章程如何规定收费？'
        ss=[scope('a','2024年安徽历史类英语'),scope('b','同年章程',year=None,province=None,subject_track=None,major=None,inherit_from='a',inherit_fields=['year'])]
        t=task('p','同年章程如何规定收费',['b']);t.update(target='policy',operation='explain')
        c=compile_plan(q,dict(scopes=ss,tasks=[task('t','2024年安徽历史类英语最低分多少',['a']),t]))
        self.assertEqual(c['cards']['p:1']['scope'],{'year':'2024'})
        self.assertEqual(c['cards']['p:1']['channel'],'text')
        ss[1]['inherit_fields']=['year','province']
        bad=compile_plan(q,dict(scopes=ss,tasks=[t]))
        self.assertIn('same_year_does_not_share_other_fields',bad['cards']['p:1']['issues'])

    def test_subject_alias_resolves_to_real_database_record_without_relaxation(self):
        q='2024年安徽历史类英语最低分多少？'
        st=state(compile_plan(q,dict(scopes=[scope('s',q,subject_track='历史类')],tasks=[task('t',q,['s'])])))
        bundle=sql_executor_node(st)['tool_evidence'][0]
        self.assertEqual(bundle['records'][0]['min_score'],485)
        self.assertEqual(bundle['original_scope']['subject_track'],'历史类')
        self.assertEqual(bundle['query_scope']['subject_track'],'历史')

    def test_disjoint_tool_fragments_merge_but_rival_plans_do_not(self):
        from src.nodes.planner import parse_plan_response
        q='2024年安徽历史类英语最低分多少？'
        ss=[scope('s',q)];ts=[task('t',q,['s'])];audit={}
        response=dict(raw=SimpleNamespace(tool_calls=[dict(name='Plan',args={'scopes':ss}),dict(name='Plan',args={'tasks':ts})]),parsed=None)
        proposal=parse_plan_response(response,audit)
        self.assertEqual(len(proposal.tasks),1);self.assertEqual(audit['disjoint_response_fragments_merged'],2)
        response['raw'].tool_calls.append(dict(name='Plan',args={'tasks':ts}))
        with self.assertRaises(ValueError):parse_plan_response(response,{})

    def test_planner_repairs_invalid_quote_once_and_records_both_attempts(self):
        from src.nodes import planner
        from langchain_core.messages import HumanMessage
        q='2024年安徽历史类和物理类英语最低分各是多少？'
        bad=dict(scopes=[scope('a',q),scope('b','2024年安徽物理类英语',subject_track='物理')],tasks=[task('t',q,['a','b'])])
        good=dict(scopes=[scope('a',q),scope('b',q,subject_track='物理')],tasks=[task('t',q,['a','b'])])
        with patch.object(planner,'planner_chain') as chain:
            chain.invoke.side_effect=[Plan.model_validate(bad),Plan.model_validate(good)]
            result=planner.planner_node(dict(messages=[HumanMessage(content=q)]))
        self.assertEqual(chain.invoke.call_count,2);self.assertTrue(result['planning_validation']['repair_accepted'])
        self.assertTrue(all(c['channel']=='sql' for c in result['task_contracts'].values()))

    def test_invalid_repair_leaves_guard_in_place_and_does_not_loop(self):
        from src.nodes import planner
        from langchain_core.messages import HumanMessage
        q='2024年安徽历史类英语最低分多少？'
        bad=Plan.model_validate(dict(scopes=[scope('s',q,year='2025')],tasks=[task('t',q,['s'])]))
        with patch.object(planner,'planner_chain') as chain:
            chain.invoke.return_value=bad
            result=planner.planner_node(dict(messages=[HumanMessage(content=q)]))
        self.assertEqual(chain.invoke.call_count,2);self.assertFalse(result['planning_validation']['repair_accepted'])
        self.assertEqual(result['task_contracts']['t:1']['channel'],'guard')

    def test_repair_cannot_drop_an_existing_ready_query_scope(self):
        from src.nodes.planner import repair_preserves_requests
        q='2024年和2025年安徽历史类英语最低分分别多少？'
        original=compile_plan(q,dict(scopes=[scope('a',q),scope('b',q,year='2025')],tasks=[task('t',q,['a','b'])]))
        candidate=compile_plan(q,dict(scopes=[scope('a',q)],tasks=[task('t',q,['a'])]))
        self.assertFalse(repair_preserves_requests(original,candidate))

    def test_nonempty_tasks_are_required_even_when_scopes_exist(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):Plan.model_validate(dict(scopes=[]))
        with self.assertRaises(ValidationError):Plan.model_validate(dict(scopes=[],tasks=[]))

    def test_subject_comparison_accepts_grounded_suffix_but_blocks_fabricated_quote(self):
        q='2024年安徽历史类和物理类英语最低分各是多少？'
        ss=[scope('a',q,subject_track='历史类'),scope('b',q,subject_track='物理类')]
        p=dict(scopes=ss,tasks=[task('t',q,['a','b'])])
        c=compile_plan(q,p)
        self.assertTrue(all(x['status']=='ready' for x in c['cards'].values()))
        ss[1]['basis']='2024年安徽物理类英语'
        c=compile_plan(q,p)
        self.assertTrue(all(x['channel']=='guard' for x in c['cards'].values()))
        self.assertIn('comparison_subject_dropped',c['cards']['t:1']['issues'])

    def test_comparison_years_preserved_as_two_actual_queries(self):
        q='2024年和2025年安徽历史类英语最低分分别是多少？'
        p=dict(scopes=[scope('a',q),scope('b',q,year='2025')],tasks=[task('t',q,['a','b'])])
        st=state(compile_plan(q,p));got=[]
        while st['plan']:
            update=sql_executor_node(st);got+=update['tool_evidence'][0]['records'];st.update(update)
        self.assertEqual([r['admission_year'] for r in got],[2024,2025]);self.assertEqual([r['min_score'] for r in got],[485,500])
    def test_short_source_quote_cannot_hide_a_dropped_year(self):
        q='2024年和2025年安徽历史类英语最低分分别是多少？'
        p=dict(scopes=[scope('a','2025年安徽历史类英语',year='2025')],tasks=[task('t','最低分',['a'])])
        cards=compile_plan(q,p)['cards'];self.assertEqual(cards['t:1']['status'],'needs_review')
        self.assertIn('comparison_year_dropped',cards['t:1']['issues'])
    def test_two_majors_preserved_and_partial_set_rejected(self):
        q='2024年安徽历史类英语和工商管理最低分各是多少？'
        ss=[scope('a',q),scope('b',q,major='工商管理')]
        ok=compile_plan(q,dict(scopes=ss,tasks=[task('t',q,['a','b'])]),['英语','工商管理'])
        self.assertEqual({c['scope']['major'] for c in ok['cards'].values()},{'英语','工商管理'})
        bad=compile_plan(q,dict(scopes=ss,tasks=[task('t',q,['a'])]),['英语','工商管理'])
        self.assertIn('comparison_major_dropped',bad['cards']['t:1']['issues'])
    def test_shared_condition_scope_can_support_score_and_plan(self):
        q='2024年安徽历史类英语最低分和招生计划各是多少？'
        b=task('b',q,['s']);b['target']='planned_count'
        c=compile_plan(q,dict(scopes=[scope('s',q)],tasks=[task('a',q,['s']),b]))
        self.assertEqual(len(c['cards']),2);self.assertTrue(all(x['status']=='ready' for x in c['cards'].values()))
    def test_background_is_skipped_but_true_request_remains(self):
        q='省份缺失的英语最低分记录仅作背景。请查2024年安徽历史类英语最低分。'
        background=task('bg','省份缺失的英语最低分记录仅作背景',[]);background['role']='background'
        c=compile_plan(q,dict(scopes=[scope('s','2024年安徽历史类英语')],tasks=[background,task('t','请查2024年安徽历史类英语最低分',['s'])]))
        st=state(c);r=contract_guard_node(st);self.assertFalse(r['contract_outcomes'][0]['tool_executed']);st.update(r)
        self.assertEqual(task_router(st),'data_analyst');r=sql_executor_node(st)
        self.assertEqual(r['tool_evidence'][0]['records'][0]['province'],'安徽')
    def test_missing_province_names_precise_question_and_does_not_run_tool(self):
        q='2024年历史类英语最低分多少？';s=scope('s',q,province=None)
        st=state(compile_plan(q,dict(scopes=[s],tasks=[task('t',q,['s'])])))
        with patch('src.nodes.data_analyst.get_evidence_gateway',side_effect=AssertionError('must not query')):
            r=contract_guard_node(st)
        self.assertEqual(r['contract_outcomes'][0]['missing_fields'],['province']);self.assertIn('省份',r['contract_outcomes'][0]['message'])
    def test_evidence_metadata_unknown_is_review_not_missing_user_slot(self):
        q='这份省份缺失的英语记录能用于2024年安徽历史类英语吗？'
        t=task('t',q,[]);t.update(target='evidence_review',operation='assess_evidence')
        r=contract_guard_node(state(compile_plan(q,dict(scopes=[],tasks=[t]))))
        outcome=r['contract_outcomes'][0];self.assertEqual(outcome['action'],'review');self.assertEqual(outcome['missing_fields'],[])
    def test_evidence_scope_cannot_be_borrowed_by_numeric_query(self):
        q='2024年安徽历史类英语最低分多少？';s=scope('s',q,kind='evidence_description')
        c=compile_plan(q,dict(scopes=[s],tasks=[task('t',q,['s'])]))
        self.assertEqual(c['cards']['t:1']['status'],'needs_review')
    def test_forged_year_or_source_span_blocks_execution(self):
        q='2024年安徽历史类英语最低分多少？'
        s=scope('s',q,year='2025');c=compile_plan(q,dict(scopes=[s],tasks=[task('t',q,['s'])]))
        self.assertIn('ungrounded_value:year',c['cards']['t:1']['issues'])
        self.assertEqual(c['cards']['t:1']['channel'],'guard')
        with self.assertRaises(ValueError):locate(q,'不存在的原文')
    def test_duplicate_ids_and_queue_mismatch_are_rejected(self):
        q='查分';t=task('a',q,[])
        with self.assertRaises(ValueError):compile_plan(q,dict(scopes=[],tasks=[t,t]))
        c=compile_plan(q,dict(scopes=[],tasks=[t]));st=state(c);st['plan_task_ids']=[]
        with self.assertRaises(ValueError):active_card(st)
    def test_inheritance_retains_unchanged_fields_and_can_clear_unknown(self):
        q='2024年安徽历史类英语；沿用前述，只改年度为2025年；沿用前述，省份未知。查最低分。'
        ss=[scope('a','2024年安徽历史类英语'),scope('b','沿用前述，只改年度为2025年',year='2025',province=None,subject_track=None,major=None,inherit_from='a'),
            scope('c','沿用前述，省份未知',year=None,province=None,subject_track=None,major=None,inherit_from='b',unknown_fields=['province'])]
        c=compile_plan(q,dict(scopes=ss,tasks=[task('t','查最低分',['c'])]))
        self.assertEqual(c['cards']['t:1']['scope'],dict(year='2025',subject_track='历史',major='英语'))
        self.assertEqual(c['cards']['t:1']['missing_fields'],['province'])
    def test_mixed_groups_cannot_form_a_cross_tuple(self):
        q='2024年安徽历史类英语；2025年江苏物理类工商管理。最低分多少？'
        s=scope('s',q,year='2024',province='江苏')
        c=compile_plan(q,dict(scopes=[s],tasks=[task('t','最低分多少',['s'])]),province_names=['安徽','江苏'])
        self.assertIn('cross_group_tuple_not_supported',c['cards']['t:1']['issues'])
    def test_plan_mechanism_goes_to_text_even_with_plan_keyword(self):
        q='2026年招生计划如何确定？';t=task('t',q,[]);t.update(target='policy',operation='explain')
        self.assertEqual(task_router(state(compile_plan(q,dict(scopes=[],tasks=[t])))),'rag_agent')
    def test_typed_numeric_path_does_not_call_sql_model(self):
        q='2024年安徽历史类英语最低分多少？';st=state(compile_plan(q,dict(scopes=[scope('s',q)],tasks=[task('t',q,['s'])])))
        with patch('src.nodes.data_analyst.llm',side_effect=AssertionError('no SQL model needed')):
            self.assertIsNone(sql_generator_node(st)['current_sql'])

    def test_greeting_cannot_terminate_compound_business_request(self):
        q='你好。2024年安徽历史类英语最低分多少？'
        greeting=task('hi','你好',[]);greeting.update(target='chat',operation='chat')
        c=compile_plan(q,dict(scopes=[scope('s','2024年安徽历史类英语')],tasks=[greeting,task('q','2024年安徽历史类英语最低分多少',['s'])]))
        st=state(c);self.assertEqual(task_router(st),'contract_guard');st.update(contract_guard_node(st))
        self.assertEqual(task_router(st),'data_analyst')

    def test_pure_clarification_reaches_user_without_model_rewriting(self):
        from src.nodes.synthesizer import synthesizer_node
        q='2024年历史类英语最低分多少？'
        st=state(compile_plan(q,dict(scopes=[scope('s',q,province=None)],tasks=[task('t',q,['s'])])))
        st.update(contract_guard_node(st))
        with patch('src.nodes.synthesizer.llm',side_effect=AssertionError('clarification must not be rewritten')):
            result=synthesizer_node(st)
        self.assertIn('省份',result['messages'][0].content)

if __name__=='__main__':unittest.main()
