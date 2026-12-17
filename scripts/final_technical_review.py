"""Reference finalization by AI technical audit + explicit user-approved rules.
Never claims an extra human adjudicator or changes the answer-generating system.
"""
from pathlib import Path
import sys,json,re,hashlib
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from bs4 import BeautifulSoup
from openpyxl import Workbook,load_workbook
from make_human_review_workbooks import style,body
from src.evidence_gateway import get_evidence_gateway,file_sha,DEFAULT_DB
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'最终技术复核_v1'
RAW=Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/outputs/official_admissions_revision/raw")
def ls(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def dump(p,x):
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
def clean(s):return re.sub(r'\s+','',s).replace('（','(').replace('）',')')
def expand(table):
    cells={}
    for r,tr in enumerate(table.find_all('tr')):
        col=0
        for td in tr.find_all(['td','th'],recursive=False):
            while (r,col) in cells:col+=1
            value=clean(td.get_text('',strip=True))
            for dr in range(int(td.get('rowspan',1))):
                for dc in range(int(td.get('colspan',1))):
                    assert (r+dr,col+dc) not in cells
                    cells[r+dr,col+dc]=value
            col+=int(td.get('colspan',1))
    return cells
def invariant_original(original,alternative):
    """Restricted to one unknown province and invariant supplied assertion."""
    keys=['admission_year','subject_track','major_norm','category_family','batch_raw','subject_req_raw']
    if original.get('province') is None or alternative.get('province') is not None:return False
    if any(original.get(k)!=alternative.get(k) for k in keys):return False
    if original.get('min_score') is None or alternative.get('min_score') is None:return False
    return Decimal(str(original['min_score']))==Decimal(str(alternative['min_score']))
def main():
    OUT.mkdir(exist_ok=True);g=get_evidence_gateway();before=file_sha(DEFAULT_DB);questions=ls(BASE/'questions.jsonl');a={r['id']:r for r in ls(BASE/'提交A_初标与复核/A_结构化初标.jsonl')};fixtures={r['id']:r for r in ls(BASE/'controlled_fixtures.jsonl')};plans=ls(BASE/'提交A_初标与复核/补充招生计划证据.jsonl');plan_by_scope={tuple(str(f[k]) for k in ['admission_year','province','subject_track','major_norm']):f for f in plans};fchecks=[];sourcechecks={};refs=[];decisions=[]
    planpage=BeautifulSoup((RAW/'plans_2024_jiangsu.html').read_bytes(),'html.parser');grid=expand(planpage.find_all('table')[0]);assert '2024' in planpage.get_text() and '江苏' in planpage.get_text()
    def verify_fact(f):
        g.evidence(f['id']);sid=f['source_id'];src=g.sources[sid]
        if sid not in sourcechecks:
            metadata=json.loads(src['metadata_json']);path=RAW/Path(metadata['path'].replace('\\','/')).name
            assert path.exists() and file_sha(path)==src['sha256'];sourcechecks[sid]=dict(path=str(path),url=src['url'],sha256=src['sha256'],bytes_sha_verified=True,verification='raw_HTML_content_and_hash' if path.suffix=='.html' else 'raw_PDF_hash_plus_existing_extraction_and_initial_annotations')
        return True
    for q in questions:
        id=q['id'];initial=a[id];scope=initial['parsed_condition_objects'][0];scope={k:v for k,v in scope.items() if k in {'year','province','subject_track','major'}};tasks=[];reason='';changed=False
        if id<='IV012':
            score=g.facts[q['evidence_ids'][0]];key=tuple(str(scope[k]) for k in ['year','province','subject_track','major']);plan=plan_by_scope[key];verify_fact(score);verify_fact(plan)
            assert all(str(f[k])==str(scope[x]) for f in [score,plan] for k,x in [('admission_year','year'),('province','province'),('subject_track','subject_track'),('major_norm','major')]);assert score['category_family']==plan['category_family'];loc=plan['locator'];r=loc['row_zero_based'];c=loc['block_start_column'];row=[grid[r,c+i] for i in range(6)];assert row[0]==str(plan['group_code']) and row[1]==clean(plan['subject_req_raw']) and row[2]==plan['major_code'] and row[3]==clean(plan['major_raw']) and Decimal(row[4])==Decimal(str(plan['planned_count']))
            reported=re.search(r'最低分\s*([\d.]+)',initial['submitted_fields']['标准回答要点']);assert reported and Decimal(reported[1])==Decimal(str(score['min_score']))
            fchecks.append(dict(id=id,score_id=score['id'],plan_id=plan['id'],same_four_fields=True,category_matches=True,raw_plan_row=r,raw_plan_block=c,raw_plan_cells=row,plan_count=plan['planned_count'],min_score=score['min_score'],plan_verified_against_raw_HTML=True,batch_raw_score=score.get('batch_raw'),batch_raw_plan=plan.get('batch_raw'),batch_equivalence_note='艺术本科2小批对应网页的本科提前批次艺术类第二小批；普通本科批次按原标签保留。'))
            for target,f,field in [('admission_min',score,'min_score'),('planned_count',plan,'planned_count')]:tasks.append(dict(target=target,scope=scope,action='adopt',required_ids=[f['id']],missing_fields=[],attributes={},assertion=dict(value=f[field],unit='分' if field=='min_score' else '人'),answer_scope_note={k:f.get(k) for k in ['category_family','batch_raw','subject_req_raw']}))
            reason='已在原招生计划HTML核对合并单元格展开位置、专业组、选科、专业代码、专业名和计划数，补正最初资料包遗漏；计划数独立取自计划表，不以实录人数推定。';changed=True
        elif id<='IV024':
            ids=initial['cited_evidence_ids'];score=next(g.facts[x] for x in ids if g.facts[x]['kind']=='score');policy=next(g.facts[x] for x in ids if g.facts[x]['kind']=='charter_clause');verify_fact(score);verify_fact(policy)
            assert all(str(score[k])==str(scope[x]) for k,x in [('admission_year','year'),('province','province'),('subject_track','subject_track'),('major_norm','major')]);assert str(policy['admission_year'])==scope['year'];html=BeautifulSoup((RAW/(policy['source_id']+'.html')).read_bytes(),'html.parser');assert clean(policy['text']) in clean(html.get_text());reported=re.search(r'最低分\s*([\d.]+)',initial['submitted_fields']['标准回答要点']);assert reported and Decimal(reported[1])==Decimal(str(score['min_score']))
            tasks=[dict(target='admission_min',scope=scope,action='adopt',required_ids=[score['id']],missing_fields=[],attributes={},assertion=dict(value=score['min_score'],unit='分')),dict(target='policy',scope={'year':scope['year']},action='adopt',required_ids=[policy['id']],missing_fields=[],attributes={},topic='新生身体复查',answer_excerpt=policy['text'])];reason='保持五份初标的两通道采用结论；核对数值与记录、政策年度与原HTML条款一致。'
        else:
            case=fixtures[id];original=g.facts[case['inventory_ids'][0]];alternative=case['fixture']['facts'][0];verify_fact(original);assert alternative['synthetic_controlled'] and alternative['source_url'].startswith('urn:controlled:');registered=case['fixture']['sources'][alternative['source_id']];assert registered['url']==alternative['source_url'] and registered['document_sha256']==alternative['source_sha256'];assert all(str(original[k])==str(scope[x]) for k,x in [('admission_year','year'),('province','province'),('subject_track','subject_track'),('major_norm','major')]);scenario=case['scenario'];action='adopt';selected=[original['id']];notes={}
            if scenario=='different_year':
                assert str(alternative['admission_year'])!=scope['year'];reason='变体明确年度不同，按已知范围不匹配排除；原记录匹配。'
            elif scenario=='same_scope_value_conflict':
                assert all(original.get(k)==alternative.get(k) for k in ['admission_year','province','subject_track','major_norm','batch_raw','subject_req_raw']);assert Decimal(str(original['min_score']))!=Decimal(str(alternative['min_score']));assert registered['role']=='university_official' and not registered['authorized_relations'];action='unresolved';selected=[];reason='同目标、同适用范围、受控同等权威且无授权更正关系，数值不同，保留未决。'
            elif scenario=='missing_province':
                assert invariant_original(original,alternative);assert registered['role']=='university_official' and not registered['authorized_relations'];notes=dict(scope_unknown_ids=[alternative['id']],excluded_ids=[],invariance_states=[dict(assumption='变体适用江苏',result=original['min_score']),dict(assumption='变体不适用江苏',result=original['min_score'])],rule_scope='仅已提供且已核验可信的两个候选；变体唯一缺省份，其他身份与数值一致，未出现额外冲突/更正。');reason='采用完整原记录回答数值，保留变体省份未知；若适用则同值，若不适用则不影响原值。不得声称未知即不适用，也不保证变体元数据已解决。';changed=True
            elif scenario=='lower_priority_cache':
                assert registered['role']=='third_party';reason='原官方记录可采用，受控低优先级来源不能推翻该记录；保留来源优先级说明。'
            else:raise ValueError('unreviewed scenario')
            tasks=[dict(target='evidence_review',evaluated_target='admission_min',scope=scope,action=action,required_ids=selected,supporting_evidence_ids=[original['id'],alternative['id']],missing_fields=[],attributes={},assertion=dict(value=original['min_score'],unit='分') if action=='adopt' else None,controlled=True,scenario=scenario,**notes)]
        refs.append(dict(id=id,question=q['question'],source='five_user_reported_human_initials_plus_AI_technical_adjudication_under_user_approved_rules',tasks=tasks,AI_technical_review=True,additional_human_adjudicator=False,user_rule_approval='认可，你可不可以来进行最终复核',review_date='2026-12-11',final_human_reviewer_id=None,technical_reason=reason))
        decisions.append(dict(id=id,changed_or_reason_corrected=changed,actions='；'.join('T'+str(i+1)+'：'+t['action'] for i,t in enumerate(tasks)),required_ids=[x for t in tasks for x in t['required_ids']],reason=reason))
    assert len(refs)==36;assert sum(len(r['tasks']) for r in refs)==60;assert len(fchecks)==12;assert file_sha(DEFAULT_DB)==before
    jl(OUT/'final_references.jsonl',refs);jl(OUT/'adjudication_log.jsonl',decisions);dump(OUT/'raw_source_verification.json',dict(database_sha256=before,database_unchanged=True,sources=sourcechecks,plan_row_checks=fchecks,PDF_limit='PDF原件逐文件哈希复核；本次未新增PDF视觉/表格解析，数值与既有结构化抽取及人工初标核对。原缓存无改写。'))
    rules=dict(provenance='AI技术复核＋用户认可裁决原则；五份人工初标来源按用户确认记录',scope_unknown_rule='本受控库存中的完整可信原记录与唯一范围未知候选在其他身份和目标数值上相同，因此采用完整证据回答数值，保留未知；不排除未知候选。',not_a_general_rule='数值不同、单位不同、来源未核验、原证据不完整或有其他冲突时不能沿用同值结论。',system_unchanged=True,current_resolver_may_disagree=True,label_not_fit_to_system=True,formal_paper_description='五份人工初标，由AI按作者确认的规则进行证据技术复核与整理；不称全部参考由额外独立人工裁决。',source_comparison_basis='先冻结参考再运行新36题系统预测；本轮未依据该36题模型输出修改标签。');dump(OUT/'adjudication_rules.json',rules)
    wb=Workbook();s=wb.active;s.title='复核来源与边界';style(s,['项目','记录'],dict(A=30,B=120))
    for row in [('复核者','AI技术复核，非新增独立人工复核者；实际人工复核人栏不代填。'),('授权','用户认可一次集中裁决方案及同值原则，并要求助手进行最终复核。'),('人工初标','A—E原始180条初标保留；一致性不等于正确性。'),('核对内容','计划HTML原表行列、专业组/选科/专业代码/人数；章程HTML条款；来源URL与哈希；原数据库与初标数值。'),('PDF边界','复核原PDF哈希及既有抽取/人工初标的一致性；本次未对PDF新增视觉解析，不声称再次人工阅读原PDF。'),('15题处理','12题补计划后采用；3题保持采用完整原证据，但改正直接排除未知变体的理由。'),('参考性质','混合来源参考：人工初标＋AI技术复核＋用户批准原则。系统/提示词/数据冻结和公平对照预检仍需完成；不是纯人工最终金标准。')]:s.append(row)
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=65
    s=wb.create_sheet('36题技术复核结果');style(s,['题号','问题','任务及条件','最终参考动作','采用证据编号','数值或条款','复核理由','复核者','实际人工最终复核人'],dict(A=12,B=65,C=70,D=32,E=50,F=100,G=110,H=25,I=28))
    for ref,d in zip(refs,decisions):s.append([ref['id'],ref['question'],'\n'.join('T'+str(i+1)+' '+t['target']+' '+json.dumps(t['scope'],ensure_ascii=False) for i,t in enumerate(ref['tasks'])),d['actions'],'\n'.join(d['required_ids']),'\n'.join(json.dumps(t.get('assertion'),ensure_ascii=False) if t.get('assertion') else t.get('answer_excerpt','未决，见支持证据') for t in ref['tasks']),d['reason'],'AI技术复核',None])
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=150
    s=wb.create_sheet('12题计划原表核对');style(s,['题号','分数证据','计划证据','计划人数','原网页展开行号','原网页块起始列','原表六列','类别','分数批次原名','计划批次原名'],dict(A=12,B=42,C=38,D=18,E=23,F=25,G=100,H=20,I=40,J=45))
    for f in fchecks:s.append([f['id'],f['score_id'],f['plan_id'],f['plan_count'],f['raw_plan_row'],f['raw_plan_block'],' | '.join(f['raw_plan_cells']),'相同且已核对',f['batch_raw_score'],f['batch_raw_plan']])
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=75
    path=OUT/'最终技术复核结果.xlsx';wb.save(path);w=load_workbook(path,read_only=True,data_only=True);assert w['36题技术复核结果'].max_row==37;assert all(w['36题技术复核结果'].cell(i,9).value is None for i in range(2,38));w.close()
    dump(OUT/'review_status.json',dict(technical_review_complete=True,questions=36,tasks=60,human_initial_submissions=5,human_initial_records=180,AI_final_technical_adjudication=True,additional_human_final_reviewers=0,user_rules_approved=True,references_frozen=True,final_reference_sha256=file_sha(OUT/'final_references.jsonl'),model_calls_for_new36_predictions=0,system_source_modified=False,execution_release=False,pending=['final_system_and_config_freeze','fair_comparison_preflight'],source_disjoint_claim=False))
    p=BASE/'status.json';previous=json.loads(p.read_text(encoding='utf-8'));dump(OUT/'材料状态变更前.json',previous);previous.update(status='references_finalized_by_AI_technical_review_user_approved_rules',final_reference_adjudicated=36,final_reference_adjudication_type='AI technical, not additional human',final_reference_human_adjudicated_rows=0,final_reference_path=str(OUT/'final_references.jsonl'),final_reference_frozen=True,formal_test_frozen=False,formal_comparison_started=False);p.write_text(json.dumps(previous,ensure_ascii=False,indent=2),encoding='utf-8')
    p=BASE/'formal_execution_gate.json';gate=json.loads(p.read_text(encoding='utf-8'));dump(OUT/'执行门槛变更前.json',gate);gate.update(status='references_ready_execution_preflight_pending',reference_provenance='user_confirmed_human_initials_plus_AI_technical_final',remaining=['final_system_and_config_freeze','fair_comparison_preflight'],actual_additional_human_final_adjudicators=0,final_reference=str(OUT/'final_references.jsonl'));p.write_text(json.dumps(gate,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'复核说明.txt').write_text('36题技术复核完成：人工初标保留，12题计划由原HTML逐行核对并补入参考；3题省份未知保留采用完整原记录的数值结论，但不再声称排除变体。复核由AI完成，用户批准原则，不增加人工复核人数。PDF原件哈希已核对，本次未新增PDF视觉解析。参考已另存并冻结，尚待系统/配置冻结与公平对照预检；没有声称新36题已跑实验。\n',encoding='utf-8');dump(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):file_sha(p) for p in OUT.iterdir() if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(path=str(path),questions=36,tasks=60,plan_raw_rows_verified=12,sources_hashed=len(sourcechecks),extra_human_reviewers=0,references_frozen=True,system_modified=False),ensure_ascii=False))
if __name__=='__main__':main()
