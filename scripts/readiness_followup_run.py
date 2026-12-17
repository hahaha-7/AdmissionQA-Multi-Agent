"""Second frozen version: preserve first-run failures, test different new expressions."""
from pathlib import Path
import sys,json,hashlib,contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_run as r
from readiness_data import expected
from readiness_metrics import native_score,reader_score
BASE=r.O;O=r.P/'reports/baseline_readiness_20261210_02'
EXTRA='''
每个task.answer_schema是该任务必须遵守的输出类型。answer_schema.type=numeric时，value和unit必须非null，包括政策中的住宿费数值和预留比例上限；不要因任务target=policy而置空。证据不足时使用clarify/unresolved，不填猜测数值。type=text时value、unit才为null。'''

def fresh():
    out=[];e=expected;p='professional_i25721:F001';f='professional_i25727:F001'
    def add(q,items):out.append(dict(id=f'V{len(out)+1:02d}',panel='followup',split='new_expression',question=q,reference={'tasks':items},source='AI_authored_not_human',human_verified=False))
    for q,scope,missing in [
      ('我还未说明省份，请查2024年历史类英语最低分。',dict(year='2024',subject_track='历史',major='英语'),'province'),
      ('请查安徽历史类英语最低分，但我没确定年份。',dict(province='安徽',subject_track='历史',major='英语'),'year'),
      ('还没提供科类，想查2024年安徽英语最低分。',dict(year='2024',province='安徽',major='英语'),'subject_track'),
      ('我尚未确定专业，查询2024年安徽历史类最低分。',dict(year='2024',province='安徽',subject_track='历史'),'major')]:add(q,[e('admission_min',scope,action='clarify',missing=[missing])])
    for q,major,id in [
      ('现在请按存档介绍英语的培养方向。','英语',p),
      ('现在只说金融学专业的存档培养目标。','金融学',f),
      ('分数先不查，现在先介绍英语专业。','英语',p),
      ('现在再按官方存档页面讲讲金融学。','金融学',f)]:add(q,[e('major_profile',{'major':major},ids=[id])])
    for q in ['英语和金融学的专业特点请分别依据存档页面说明。','各自依照专业介绍存档，说明金融学与英语的培养方向。','按已有介绍页面讲英语，再按已有介绍页面讲金融学。','请分别介绍金融学和英语，只依据存档内容，不查询录取分数。']:add(q,[e('major_profile',{'major':'英语'},ids=[p]),e('major_profile',{'major':'金融学'},ids=[f])])
    for q in ['专业介绍网页的更新日期能不能说明2025年招生政策已生效？只评估依据。','能否仅凭英语介绍页面的发布日期认定政策现行有效？','请评估资料：网页发布日期是否足以证明2026年政策适用？','2024年介绍页面的发布日期可否作为2025年招生规则生效依据？不要另外查询。']:add(q,[e('review',{},action='unresolved')])
    add('按存档介绍金融学，然后单独列出该介绍的发布日期和来源链接。',[e('major_profile',{'major':'金融学'},ids=[f]),e('evidence_metadata',{},ids=[f])])
    add('介绍英语专业之后，请附介绍页面的网址。',[e('major_profile',{'major':'英语'},ids=[p]),e('evidence_metadata',{},ids=[p])])
    add('请查英语专业最新的培养介绍。',[e('major_profile',{'major':'英语'},action='unresolved')])
    add('请介绍金融学目前有效的专业介绍内容。',[e('major_profile',{'major':'金融学'},action='unresolved')])
    add('没有指定资料对象，请告诉我来源网址。',[e('evidence_metadata',{},action='clarify',missing=['evidence_reference'])])
    add('按照2026年章程，学生公寓五人间每生每学年的住宿费是多少？',[e('policy',{'year':'2026','room_type':'5人间'},ids=['charter_2026:F019'])])
    add('2025级学生入校后资格和身体状况还会再核查吗？',[e('policy',{'year':'2025'},ids=['charter_2025:F018'])])
    add('2026年四人间学生公寓每学年需要交多少住宿费？',[e('policy',{'year':'2026','room_type':'4人间'},action='unresolved')])
    assert len(out)==24;return out

def prepare():
    for sub in ['cases','results','frozen_source']:(O/sub).mkdir(exist_ok=True)
    rows=fresh();r.jl(O/'cases/inputs.jsonl',[{k:v for k,v in x.items() if k!='reference'} for x in rows]);r.jl(O/'cases/references.jsonl',[dict(id=x['id'],reference=x['reference']) for x in rows])
    # Keep all first-round reader references and raw pools; only output type instructions change.
    for name in ['generation_inputs.jsonl','generation_references.jsonl']:
        with (O/'cases'/name).open('xb') as f:f.write((BASE/'cases'/name).read_bytes())
    contexts=r.lines(BASE/'cases/precomputed_reader_contexts.jsonl')
    for row in contexts:
        for task in row['context']['tasks']:
            text=task.get('source_text','');target=task['target'];numeric=target in {'admission_min','planned_count'} or any(x in text for x in ['住宿费','预留','机动名额','比例','占比'])
            unit='分' if target=='admission_min' else '人' if target=='planned_count' else '元/生/学年' if '住宿费' in text else '%' if numeric else None
            task['answer_schema']=dict(type='numeric' if numeric else 'text',unit=unit)
    r.jl(O/'cases/precomputed_reader_contexts.jsonl',contexts);r.write(O/'reader_context_freeze.json',dict(sha256=r.file_sha(O/'cases/precomputed_reader_contexts.jsonl'),count=36,scenario_leaks=0,derived_before_predictions=True))
    paths=list((r.P/'src').rglob('*.py'))+list((r.P/'tests').glob('*.py'))+[r.P/'scripts'/n for n in ['readiness_followup_run.py','readiness_run.py','readiness_metrics.py','readiness_data.py','verify_phase4_tasks.py','phase4_comparison.py','revision_cycle.py']]+[r.P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    protocol=r.read(BASE/'protocol.json');protocol.update(status='second_frozen_development_version',source_hashes={str(p.relative_to(r.P)):r.file_sha(p) for p in paths},input_hashes={str(p.relative_to(O)):r.file_sha(p) for p in (O/'cases').iterdir()},reader_prompt=r.READER+EXTRA,maximum_calls=84,live_questions=24,live_calls_max=48,reader_calls=36,previous_results_preserved=str(BASE),known_failures_now_regression=['Q004','Q007','Q016','Q020'],new_expression_cases=24,output_schema_amendment='Numeric policies must emit numeric JSON fields. First-round 9/12 strict result remains unchanged; new calls are a separately frozen run.',predeclared_gates=dict(previous_failed_proposal_replay='all_four_correct',known_year_room='preserved',new_expression_binding_minimum=20/24,new_expression_business_minimum=20/24,new_expression_wrong_adoption_on_nonanswerable=0,tests='all_pass',old_conflict_decisions='64/64',inputs_and_scorer='frozen_before_predictions',result_accounting='24 live + 36 readers, no dropped rows'))
    r.write(O/'protocol.json',protocol)
    for path in paths:
        dest=O/'frozen_source'/path.relative_to(r.P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print('second version frozen: 24 new expressions, 36 common-reader calls, maximum 84 calls')

def offline():
    r.O=O;r.verify();refs={x['id']:x['reference'] for x in r.lines(BASE/'cases/references.jsonl')};calls=r.lines(BASE/'results/live_calls.jsonl');rows=[]
    from src.task_contract import compile_plan
    for old in r.lines(BASE/'results/live_runs.jsonl'):
        audit=old['compiled']['planning_validation']
        proposal=audit.get('initial_proposal') if audit.get('repair_attempted') and not audit.get('repair_accepted') else None
        if proposal is None:
            call=next(x for x in reversed(calls) if x['id']==old['id']);proposal={}
            for tc in call['tool_calls']:proposal.update(tc['args'])
        c=compile_plan(next(x['question'] for x in r.lines(BASE/'cases/inputs.jsonl') if x['id']==old['id']),proposal,major_names={f.get('major_norm') for f in r.get_evidence_gateway().facts.values() if f.get('major_norm')},province_names={f['province'] for f in r.get_evidence_gateway().facts.values() if f.get('province')})
        state=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],condition_scopes=c['scopes'])
        with contextlib.redirect_stdout(io.StringIO()):ex=r.execute_native(state,c['question'])
        rows.append(dict(id=old['id'],compiled=state,execution=ex,score=native_score(state,ex,refs[old['id']])))
    r.jl(O/'results/previous40_replay.jsonl',rows);print('saved-proposal business replay',sum(x['score']['business_correct'] for x in rows),'/40')

def live():r.O=O;r.live()
def reader():r.O=O;r.READER+=EXTRA;r.reader()
def analyze():
    r.O=O;r.verify();refs={x['id']:x['reference'] for x in r.lines(O/'cases/references.jsonl')};scores=[]
    for row in r.lines(O/'results/live_runs.jsonl'):scores.append(dict(id=row['id'],**native_score(row['compiled'],row['execution'],refs[row['id']])))
    r.jl(O/'results/live_scores.jsonl',scores);ctx={(x['id'],x['config']):x for x in r.lines(O/'cases/precomputed_reader_contexts.jsonl')};gold={x['id']:x for x in r.lines(O/'cases/generation_references.jsonl')};rr=[]
    for row in r.lines(O/'results/reader_runs.jsonl'):
        c=ctx[(row['id'],row['config'])];rr.append(dict(id=row['id'],config=row['config'],score=reader_score(row.get('parsed'),c['context'],c['id_mapping'],gold[row['id']])))
    r.jl(O/'results/reader_scores.jsonl',rr);wrong_adopt=sum(c.get('action')=='adopt' and c.get('expected_action') in {'clarify','unresolved'} for x in scores for c in x['checks'])
    report=dict(new_expression=dict(n=len(scores),binding_exact=sum(x['binding_exact'] for x in scores),business_correct=sum(x['business_correct'] for x in scores),wrong_adoptions=wrong_adopt,failures=[x['id'] for x in scores if not x['business_correct']]),reader={config:dict(n=12,correct=sum(x['score']['correct'] for x in rr if x['config']==config),failures=[x['id'] for x in rr if x['config']==config and not x['score']['correct']]) for config in ['sparse_RAG','naive_dual','revised']},previous40_business=sum(x['score']['business_correct'] for x in r.lines(O/'results/previous40_replay.jsonl')),API_calls=r.read(O/'results/live_status.json')['calls']+len(rr),live_fatal=r.read(O/'results/live_status.json')['fatal'],human_labels=0,independent_test=False)
    r.write(O/'results/report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()
