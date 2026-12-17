"""Business regressions for shared entities and actual query reuse, without API."""
from pathlib import Path
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan
from src.evidence_gateway import get_evidence_gateway
from src.nodes.data_analyst import sql_executor_node
from src.nodes.rag_expert import rag_expert_node

def scope(id,q,year='2024',major='英语',track='历史类'):
    return dict(id=id,basis=q,year=year,province='安徽',subject_track=track,major=major)
def task(id,q,ref,target='admission_min',operation='lookup'):
    return dict(id=id,source_text=q,scope_refs=[ref],role='requested',target=target,operation=operation)
def state(c):return dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],tool_evidence=[],contract_outcomes=[],past_steps=[])
def apply(st,u):
    for k,v in u.items():
        if k in {'tool_evidence','contract_outcomes','past_steps'}:st[k].extend(v)
        else:st[k]=v

class FollowupTests(unittest.TestCase):
    def test_implicit_unique_major_passes_only_entity_and_retains_source_identity(self):
        q='2025年安徽物理类计算机科学与技术最低分是多少，再按官网存档专业介绍说明培养方向。'
        ss=[scope('a','2025年安徽物理类计算机科学与技术',year='2025',major='计算机科学与技术',track='物理类'),dict(id='b',basis='官网存档专业介绍',kind='evidence_description',major='计算机科学与技术')]
        ts=[task('n','2025年安徽物理类计算机科学与技术最低分是多少','a'),task('p','再按官网存档专业介绍说明培养方向','b','major_profile','explain')]
        c=compile_plan(q,dict(scopes=ss,tasks=ts),major_names=['计算机科学与技术'])
        profile=c['cards']['p:1'];self.assertEqual(profile['scope'],{'major':'计算机科学与技术'})
        self.assertEqual(profile['channel'],'text');self.assertEqual(profile['contextual_binding']['source_scope_id'],'a')
        self.assertEqual(q[slice(*profile['contextual_binding']['source_span'])],'2025年安徽物理类计算机科学与技术')

    def test_background_or_multiple_requested_majors_do_not_supply_implicit_entity(self):
        q='2024年安徽历史类英语最低分作为背景，再介绍培养方向。'
        n=task('n','2024年安徽历史类英语最低分作为背景','a');n['role']='background'
        p=task('p','再介绍培养方向','b','major_profile','explain')
        c=compile_plan(q,dict(scopes=[scope('a','2024年安徽历史类英语'),dict(id='b',basis='再介绍培养方向')],tasks=[n,p]),major_names=['英语'])
        self.assertEqual(c['cards']['p:1']['status'],'needs_clarification')

    def test_wrong_proposed_major_is_not_silently_overridden(self):
        q='2024年安徽历史类英语最低分多少，再介绍培养方向。'
        ss=[scope('a','2024年安徽历史类英语'),dict(id='b',basis='再介绍培养方向',major='工商管理')]
        c=compile_plan(q,dict(scopes=ss,tasks=[task('n','2024年安徽历史类英语最低分多少','a'),task('p','再介绍培养方向','b','major_profile','explain')]),major_names=['英语','工商管理'])
        self.assertEqual(c['cards']['p:1']['channel'],'guard');self.assertIsNone(c['cards']['p:1']['contextual_binding'])

    def test_repeated_identical_scope_quotes_keep_all_requested_occurrences(self):
        q='2024年安徽历史类英语最低分请查一下；请再次给出2024年安徽历史类英语最低分的同一条记录。'
        ss=[scope('s','2024年安徽历史类英语最低分')]
        ts=[task('a','2024年安徽历史类英语最低分请查一下','s'),task('b','请再次给出2024年安徽历史类英语最低分的同一条记录','s')]
        c=compile_plan(q,dict(scopes=ss,tasks=ts))
        self.assertEqual(len(c['scopes']['s']['source_spans']),2)
        st=state(c);g=get_evidence_gateway()
        with patch.object(g,'lookup',wraps=g.lookup) as lookup:
            while st['plan']:apply(st,sql_executor_node(st))
        self.assertEqual(lookup.call_count,1);self.assertEqual(len(st['contract_outcomes']),2)

    def test_repeated_negated_quote_is_not_used_as_requested_evidence(self):
        q='不要查2024年安徽历史类英语最低分；请查2024年安徽历史类英语最低分。'
        neg=task('n','不要查2024年安徽历史类英语最低分','s');neg['role']='negated'
        yes=task('y','请查2024年安徽历史类英语最低分','s')
        c=compile_plan(q,dict(scopes=[scope('s','2024年安徽历史类英语最低分')],tasks=[neg,yes]))
        spans=c['scopes']['s']['source_spans'];self.assertEqual(len(spans),1)
        self.assertGreater(spans[0][0],q.index('；'))

    def test_singular_profession_reference_after_two_majors_is_not_arbitrarily_bound(self):
        q='2024年安徽历史类英语和工商管理最低分多少，再介绍该专业培养方向。'
        ss=[scope('a',q),scope('b',q,major='工商管理')]
        numeric=task('n','2024年安徽历史类英语和工商管理最低分多少','a');numeric['scope_refs']=['a','b']
        profile=task('p','再介绍该专业培养方向','a','major_profile','explain')
        c=compile_plan(q,dict(scopes=ss,tasks=[numeric,profile]),major_names=['英语','工商管理'])
        self.assertEqual(c['cards']['p:1']['channel'],'guard')
        self.assertIn('ambiguous_shared_major_reference',c['cards']['p:1']['issues'])

    def test_repeated_lookup_retains_both_tasks_but_queries_real_tool_once(self):
        q='2024年安徽历史类英语最低分是多少？请再给出同一条记录。'
        c=compile_plan(q,dict(scopes=[scope('s',q)],tasks=[task('a',q,'s'),task('b',q,'s',operation='compare')]))
        st=state(c);g=get_evidence_gateway()
        with patch.object(g,'lookup',wraps=g.lookup) as lookup:
            apply(st,sql_executor_node(st));first=st['tool_evidence'][0]
            apply(st,sql_executor_node(st))
        self.assertEqual(lookup.call_count,1);self.assertEqual(len(st['tool_evidence']),1)
        self.assertEqual(len(st['contract_outcomes']),2);self.assertFalse(st['contract_outcomes'][1]['tool_executed'])
        self.assertEqual(st['contract_outcomes'][1]['reused_from_contract_id'],'a:1')
        self.assertEqual(first['contract_id'],'a:1');self.assertEqual(first['records'][0]['min_score'],485)
        self.assertEqual(st['plan'],[])

    def test_score_and_plan_under_same_scope_never_share_result(self):
        q='2024年安徽历史类英语最低分和招生计划分别多少？'
        c=compile_plan(q,dict(scopes=[scope('s',q)],tasks=[task('a',q,'s'),task('b',q,'s','planned_count')]))
        st=state(c);g=get_evidence_gateway()
        with patch.object(g,'lookup',wraps=g.lookup) as lookup:
            while st['plan']:apply(st,sql_executor_node(st))
        self.assertEqual(lookup.call_count,2)
        self.assertEqual([b['tool'] for b in st['tool_evidence']],['official_score','official_plan'])

    def test_other_year_and_other_question_do_not_reuse_results(self):
        q='2024年和2025年安徽历史类英语最低分分别多少？'
        c=compile_plan(q,dict(scopes=[scope('a',q),scope('b',q,year='2025')],tasks=[task('t',q,'a'),task('u',q,'b')]))
        st=state(c);g=get_evidence_gateway()
        with patch.object(g,'lookup',wraps=g.lookup) as lookup:
            while st['plan']:apply(st,sql_executor_node(st))
            q2='请重新查2024年安徽历史类英语最低分。'
            other=state(compile_plan(q2,dict(scopes=[scope('s',q2)],tasks=[task('t',q2,'s')])))
            other['tool_evidence']=st['tool_evidence'];sql_executor_node(other)
        self.assertEqual(lookup.call_count,3)

    def test_stale_snapshot_tag_is_not_reused(self):
        q='2024年安徽历史类英语最低分多少？'
        st=state(compile_plan(q,dict(scopes=[scope('s',q)],tasks=[task('t',q,'s')])))
        previous=sql_executor_node(st)['tool_evidence'][0];previous['snapshot']['sha256']='stale'
        st['tool_evidence']=[previous];g=get_evidence_gateway()
        with patch.object(g,'lookup',wraps=g.lookup) as lookup:sql_executor_node(st)
        self.assertEqual(lookup.call_count,1)

    def test_missing_major_is_clarified_instead_of_generic_profile_retrieval(self):
        q='请介绍专业的培养方向。'
        t=task('t',q,'s','major_profile','explain')
        c=compile_plan(q,dict(scopes=[dict(id='s',basis=q)],tasks=[t]))
        self.assertEqual(c['cards']['t:1']['missing_fields'],['major'])
        self.assertEqual(c['cards']['t:1']['status'],'needs_clarification')

    def test_shared_major_reaches_actual_text_query_and_correct_profile(self):
        q='查询2025年安徽物理类计算机科学与技术最低分，再介绍培养方向。'
        ss=scope('s',q,year='2025',major='计算机科学与技术',track='物理类')
        c=compile_plan(q,dict(scopes=[ss],tasks=[task('p','再介绍培养方向','s','major_profile','explain')]))
        g=get_evidence_gateway()
        with patch.object(g,'retrieve_text',wraps=g.retrieve_text) as retrieve:r=rag_expert_node(state(c))
        self.assertIn('计算机科学与技术',retrieve.call_args.args[0])
        self.assertIn('professional_i25800:F001',[e['evidence_id'] for e in r['tool_evidence'][0]['evidence']])
        self.assertFalse(any(e['verification']['current_effectiveness_verified'] for e in r['tool_evidence'][0]['evidence']))

    def test_repair_hints_offer_only_literal_basis_and_validated_scopes(self):
        from src.nodes.planner import grounded_repair_hints
        from src.task_contract import Plan
        q='2024年安徽历史类英语最低分多少？再介绍培养方向。'
        bad=dict(id='b',basis='再介绍培养方向',major='英语')
        p=Plan.model_validate(dict(scopes=[scope('a',q),bad],tasks=[task('t','再介绍培养方向','b','major_profile','explain')]))
        c=compile_plan(q,p);h=grounded_repair_hints(q,p,c)
        self.assertEqual(h[0]['longer_literal_basis_candidate'],q)
        self.assertEqual(h[0]['existing_grounded_scopes'][0]['id'],'a')
        self.assertEqual(c['cards']['t:1']['channel'],'guard')

if __name__=='__main__':unittest.main()
