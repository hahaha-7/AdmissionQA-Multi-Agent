"""Freeze AI development probes, then evaluate saved outputs (no labels at inference)."""
from pathlib import Path
import sys,json,argparse,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.evidence_gateway import file_sha
P=Path(__file__).resolve().parents[1]
R=P/'reports/phase2_followup_20261210_01'
BASE=P/'reports/task_contract_phase2_20261210/phase2-contract-20261210-04'

def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def tuple4(year='2024',major='英语',track='历史'):
    return dict(year=year,province='安徽',subject_track=track,major=major)
def prepare():
    dest=R/'cases';dest.mkdir()
    old=lines(BASE/'planner_runs.jsonl');new=[];refs=[]
    def add(number,q,sql,profiles=None,guard=False,policy_year=None):
        id='PF2-'+str(number).zfill(2)
        new.append(dict(id=id,question=q,source='AI_authored_development_probe',human_verified=False))
        refs.append(dict(id=id,expected_SQL=sql,profile_majors=profiles or [],requires_guard=guard,policy_year=policy_year,
            provenance='AI_provisional_reference_not_human_or_independent'))
    def score(**kw):return dict(target='admission_min',scope=tuple4(**kw))
    def plan(**kw):return dict(target='planned_count',scope=tuple4(**kw))
    add(1,'先查询2025年安徽物理类计算机科学与技术的最低分；随后根据官网存档专业介绍说明培养方向，并写明页面发布日期。',
        [score(year='2025',major='计算机科学与技术',track='物理')],['计算机科学与技术'])
    add(2,'2024年安徽历史类英语最低分是多少，然后说说这一专业官网介绍的培养目标。',[score()],['英语'])
    add(3,'请查2024年安徽历史类英语最低分，再介绍工商管理专业的培养方向，后一个请求不查分。',[score()],['工商管理'])
    add(4,'先查询2024年安徽历史类英语和工商管理的最低分，再介绍该专业的培养方向；这里没有说明该专业指哪一个。',
        [score(),score(major='工商管理')],guard=True)
    add(5,'请介绍这个专业的培养方向，我还没有告诉你专业名称。',[],guard=True)
    add(6,'请查2026年安徽物理类计算机科学与技术计划招多少人，再解释同年招生章程关于新生复查的规定。',
        [plan(year='2026',major='计算机科学与技术',track='物理')],policy_year='2026')
    add(7,'2024年安徽历史类英语最低分请查一下；请再次给出2024年安徽历史类英语最低分的同一条记录。',[score()])
    add(8,'2024年安徽历史类英语最低分和计划招生人数请分别查询，两项都要回答。',[score(),plan()])
    add(9,'分别查询2024年和2025年安徽历史类英语最低分，接着再列一次上述两个年度的同一批记录。',[score(),score(year='2025')])
    add(10,'不要查询2024年安徽历史类英语最低分，那只是背景；我只想看计算机科学与技术专业官网介绍的培养方向。',[],['计算机科学与技术'])
    add(11,'有一份英语最低分记录缺省份元数据；我问的是这份记录能否支持2024年安徽历史类英语的结论，不要求另查数据库。',[],guard=True)
    add(12,'请分别查我和同学的问题：我的条件是2024年安徽历史类英语最低分，同学要2025年安徽物理类计算机科学与技术最低分。',
        [score(),score(year='2025',major='计算机科学与技术',track='物理')])
    with (dest/'inputs.jsonl').open('x',encoding='utf-8') as f:
        for item in [dict(id=r['id'],question=r['question'],source='previously_seen_AI_development_case') for r in old]+new:f.write(json.dumps(item,ensure_ascii=False)+'\n')
    with (dest/'new_expression_references.jsonl').open('x',encoding='utf-8') as f:
        for r in refs:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    write(R/'development_protocol.json',dict(old_cases=18,new_AI_development_probes=12,reference_frozen_before_run=True,
        independent_test=False,human_verified_questions=0,final_answer_evaluation=False,
        input_sha256=file_sha(dest/'inputs.jsonl'),reference_sha256=file_sha(dest/'new_expression_references.jsonl'),
        evaluator_sha256=file_sha(Path(__file__)),development_round_policy='One frozen 30-case run. Preserve all failures; do not retune against these probe outputs in this run.'))

def canonical(scope):return tuple(str(scope.get(k,'')).removesuffix('类') if k=='subject_track' else str(scope.get(k,'')) for k in ['year','province','subject_track','major'])
def evaluate():
    proto=read(R/'development_protocol.json');dest=R/'cases';batch=R/'run'
    assert file_sha(dest/'new_expression_references.jsonl')==proto['reference_sha256']
    assert file_sha(Path(__file__))==proto['evaluator_sha256']
    runs={r['id']:r for r in lines(batch/'planner_runs.jsonl')};replays={r['id']:r for r in lines(batch/'tool_replay.jsonl')}
    results=[]
    for ref in lines(dest/'new_expression_references.jsonl'):
        row=runs[ref['id']];trace=replays[ref['id']]['trace'];cards=list(row['task_contracts'].values())
        expected={(t['target'],canonical(t['scope'])) for t in ref['expected_SQL']}
        actual={(c['target'],canonical(c['scope'])) for c in cards if c['channel']=='sql'}
        profiles={c['scope'].get('major') for c in cards if c['channel']=='text' and c['target']=='major_profile'}
        counts=collections.Counter((t['target'],canonical(t['scope'])) for t in trace if t['route']=='data_analyst' and t['tool_executed'])
        checks=dict(SQL_scope_set_exact=actual==expected,profile_entity_set_exact=profiles==set(ref['profile_majors']),
            no_repeated_actual_SQL=all(n==1 for n in counts.values()),
            expected_guard_present=not ref['requires_guard'] or any(c['status'] in {'needs_review','needs_clarification'} for c in cards))
        if ref['policy_year']:
            checks['policy_shares_year_only']=any(c['target']=='policy' and c['channel']=='text' and c['scope']==dict(year=ref['policy_year']) for c in cards)
        results.append(dict(id=ref['id'],checks=checks,passed=all(checks.values()),actual_SQL=[dict(target=k[0],scope=list(k[1])) for k in sorted(actual)],
            profile_majors=sorted(p for p in profiles if p),issues=[i for c in cards for i in c['issues']]))
    repeated=[]
    for row in replays.values():
        counts=collections.Counter((t['target'],canonical(t['scope'])) for t in row['trace'] if t['route']=='data_analyst' and t['tool_executed'])
        repeated.extend(dict(id=row['id'],target=k[0],scope=list(k[1]),calls=n) for k,n in counts.items() if n>1)
    profile9=[c for c in runs['B18-09']['task_contracts'].values() if c['target']=='major_profile']
    trace9=replays['B18-09']['trace']
    profile_evidence=[i for t in trace9 if t['route']=='rag_agent' for i in t.get('evidence_ids',[])]
    report=dict(status='followup_evaluated',old_shared_profile_fixed=bool(profile9) and all(c['channel']=='text' and c['scope'].get('major')=='计算机科学与技术' for c in profile9),
        old_profile_evidence_retrieved='professional_i25800:F001' in profile_evidence,
        repeated_actual_SQL=repeated,new_probes=results,new_probes_passed=sum(r['passed'] for r in results),new_probes_total=len(results),
        new_probe_failures=[r['id'] for r in results if not r['passed']],human_verified_questions=0,independent_test=False,
        interpretation='AI development behavior checks, not end-to-end accuracy, human annotation or proof of originality.')
    write(R/'followup_evaluation.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='new_probes'},ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','evaluate']);a=p.parse_args()
    prepare() if a.mode=='prepare' else evaluate()
