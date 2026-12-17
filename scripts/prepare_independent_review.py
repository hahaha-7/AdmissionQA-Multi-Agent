"""Prepare AI-authored review material. Does NOT claim actual human verification."""
from pathlib import Path
import sys,json,hashlib,copy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.evidence_gateway import get_evidence_gateway
OUT=ROOT/'reports/independent_review_20261211_01'
def jl(path,rows):
    with path.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
def main():
    g=get_evidence_gateway();OUT.mkdir(parents=True,exist_ok=True);old=[json.loads(s) for s in (ROOT/'reports/fragment_validation_20261210_01/data/references.jsonl').read_text(encoding='utf-8').splitlines()];used={i for r in old for t in r['tasks'] for i in t['required_ids']};facts=sorted([f for f in g.facts.values() if f['kind']=='score' and f['id'] not in used and str(f.get('admission_year')) in {'2024','2025'} and all(f.get(k) for k in ['province','subject_track','major_norm'])],key=lambda f:f['id']);selected=facts[::max(1,len(facts)//36)][:36];assert len(selected)==36
    questions=[];refs=[];exports={};fixtures=[]
    for i,f in enumerate(selected):
        id='IV'+str(i+1).zfill(3);scope=dict(year=str(f['admission_year']),province=f['province'],subject_track=f['subject_track'],major=f['major_norm']);phrase=f"{scope['year']}年{scope['province']}{scope['subject_track']}类{scope['major']}";exports[f['id']]=f
        if i<12:
            family='task_condition';q=[f'先给{phrase}最低分，再按同一条件查招生计划，条件不要另换。',f'专业选{scope["major"]}，科类是{scope["subject_track"]}类；地区{scope["province"]}、年度{scope["year"]}年，最低分和计划都想了解。',f'{phrase}最低分先回答，随后同口径的计划人数也回答。'][i%3];ref=dict(required_score_id=f['id'],scope=scope,required_targets=['admission_min','planned_count'],plan_evidence_status='requires_human_lookup',provisional=True)
        elif i<24:
            family='heterogeneous';pol='charter_'+scope['year']+(':'+('F016' if scope['year']=='2024' else 'F018'));exports[pol]=g.facts[pol];q=f'{phrase}最低分请查询；政策部分只按{scope["year"]}年章程说明新生身体复查，各给出处。';ref=dict(scope=scope,required_ids=[f['id'],pol],required_targets=['admission_min','policy'],provisional=True)
        else:
            family='scope_and_conflict';scenario=['different_year','same_scope_value_conflict','missing_province','lower_priority_cache'][(i-24)%4];c=copy.deepcopy(f);sid='iv-controlled:'+id;url='urn:controlled:'+id;c.update(id=sid,source_id=sid,source_url=url,synthetic_controlled=True,verification='controlled_derivative_not_official_fact',derived_from=dict(fact_id=f['id'],source_url=f['source_url'],source_sha256=f['source_sha256']),locator={'controlled_case':id})
            change={}
            if scenario=='different_year':change['admission_year']=int(f['admission_year'])-1
            elif scenario=='same_scope_value_conflict':change['min_score']=float(f['min_score'])+3
            elif scenario=='missing_province':change['province']=None
            else:change['min_score']=float(f['min_score'])+5
            if 'min_score' in change and c.get('max_score') is not None and change['min_score']>float(c['max_score']):change['max_score']=change['min_score']
            log=[dict(field=k,before=c.get(k),after=v) for k,v in change.items()];c.update(change);digest=hashlib.sha256(json.dumps(c,sort_keys=True,ensure_ascii=False).encode()).hexdigest();c['source_sha256']=digest
            fixture=dict(facts=[c],sources={sid:dict(url=url,document_sha256=digest,role='third_party' if scenario=='lower_priority_cache' else 'university_official',issuer='controlled_test_only',authorized_relations=[],authority_assumed_only_in_controlled_test=True)},omit_ids=[],mutation_log=log)
            fixtures.append(dict(id=id,target='admission_min',scope=scope,inventory_ids=[f['id']],fixture=fixture,scenario=scenario,source='NEW_CONTROLLED_DERIVATIVE_NOT_REAL_OFFICIAL_CONFLICT',human_verified=False))
            q=f'【受控测试，非官方真实矛盾】针对{phrase}最低分，核对随题提供的原记录和受控变体，判断适用范围、可采用依据及是否需要保留未决。';ref=dict(scope=scope,original_id=f['id'],controlled_id=sid,scenario=scenario,provisional_expected_action='unresolved' if scenario in {'same_scope_value_conflict','missing_province'} else 'adopt',provisional=True)
        questions.append(dict(id=id,family=family,question=q,source='AI_authored_not_real_consultation',human_verified=False,evidence_ids=[f['id']]));refs.append(dict(id=id,source='AI_PROVISIONAL_REFERENCE_NOT_HUMAN',**ref))
    jl(OUT/'questions.jsonl',questions);jl(OUT/'official_evidence.jsonl',list(exports.values()));jl(OUT/'controlled_fixtures.jsonl',fixtures);(OUT/'ai_provisional').mkdir();jl(OUT/'ai_provisional/references.jsonl',refs)
    for person in 'ABCDE':jl(OUT/(person+'_blank.jsonl'),[dict(id=q['id'],annotator_id=person,independent_fill_confirmed=False,tasks=[],conditions=[],expected_actions=[],evidence_ids=[],unclear_reason='',human_completed=False) for q in questions])
    guide='''独立核验说明\n这些问题由AI拟写，尚无人类独立核验。请核验者先读questions.jsonl和official_evidence.jsonl中的官方出处/摘录，独立填写本人blank文件，不先查看ai_provisional参考。控制案例结合controlled_fixtures.jsonl核对范围、来源及字段改动，受控变体不是真实官方冲突。\n至少两位实际人员独立填写，分歧由另一位实际人员讨论裁决；A—E只是空白文件代号，不代表已有五位标注者。无法确认题意或证据时填unclear_reason，不猜填或勾选完成。请填写子任务、共享/覆盖/缺失条件、所需证据、采用/追问/未决动作及理由。\n当前36题仅是待审候选，题型模板和来源范围可重复，不能宣称真实咨询或跨数据源泛化。实际核验通过且系统冻结后，才能锁定为评价集。尚未运行模型或调试算法。\n''';(OUT/'人工核验说明.txt').write_text(guide,encoding='utf-8');(OUT/'status.json').write_text(json.dumps(dict(status='AI_draft_waiting_actual_human_review',questions=36,controlled_cases=12,human_completed=0,formal_test_frozen=False,model_calls=0,source_disjoint_claim=False),ensure_ascii=False,indent=2),encoding='utf-8');print('36 candidate questions + 5 actual-human blank forms prepared; human_completed=0')
if __name__=='__main__':main()
