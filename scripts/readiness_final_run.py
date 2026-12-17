"""Final interface closure and experiment-readiness audit, not a new algorithm."""
from pathlib import Path
import sys,json,io,contextlib,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_run as r
from readiness_data import expected
from readiness_metrics_v2 import native_score,reader_score
P=r.P;B1=P/'reports/baseline_readiness_20261210_01';B2=P/'reports/baseline_readiness_20261210_02';O=P/'reports/baseline_readiness_20261210_03'

def fresh():
    rows=[];e=expected;eng='professional_i25721:F001';fin='professional_i25727:F001'
    def add(q,items):rows.append(dict(id=f'F{len(rows)+1:02d}',panel='final_followup',split='new_expression',question=q,reference={'tasks':items},source='AI_authored_not_human',human_verified=False))
    add('请依2026年章程查五人间住宿费，每生每学年具体要交多少元？',[e('policy',{'year':'2026','room_type':'5人间'},ids=['charter_2026:F019'])])
    add('依据2025年章程，预留计划所占比例的最大允许值是多少？',[e('policy',{'year':'2025'},ids=['charter_2025:F008'])])
    add('2024年介绍网页的发布日期是否足以证明2026年招生政策适用？这里只评估证据。',[e('review',{},action='unresolved')])
    add('2025年页面发布日期能否充当2026年招生规则的生效时间？请判断依据。',[e('review',{},action='unresolved')])
    add('在同一次核验里判断：2024年介绍页面的发布日期是否代表2025年政策有效？',[e('review',{},action='unresolved')])
    add('请评估网页资料的日期可否证明2026年招生规则适用，不进行其他查询。',[e('review',{},action='unresolved')])
    add('省份还没有告诉你：我想查2025年历史类英语最低分。',[e('admission_min',{'year':'2025','subject_track':'历史','major':'英语'},action='clarify',missing=['province'])])
    add('没有说明科类，麻烦查询2024年安徽英语最低分。',[e('admission_min',{'year':'2024','province':'安徽','major':'英语'},action='clarify',missing=['subject_track'])])
    add('现在先按专业存档资料介绍金融学，不用查询分数。',[e('major_profile',{'major':'金融学'},ids=[fin])])
    add('现在请说说英语专业存档里的培养特点。',[e('major_profile',{'major':'英语'},ids=[eng])])
    add('请依各自官方介绍存档，依次说说英语与金融学。',[e('major_profile',{'major':'英语'},ids=[eng]),e('major_profile',{'major':'金融学'},ids=[fin])])
    add('按已有存档介绍金融学，再按已有存档介绍英语，不要求页面日期。',[e('major_profile',{'major':'金融学'},ids=[fin]),e('major_profile',{'major':'英语'},ids=[eng])])
    add('先介绍金融学培养特点，接着附介绍页面的网址与发布日期。',[e('major_profile',{'major':'金融学'},ids=[fin]),e('evidence_metadata',{},ids=[fin])])
    add('请说明2026级新生入校后的资格复核和身体检查要求。',[e('policy',{'year':'2026'},ids=['charter_2026:F018'])])
    add('我要求金融学最新且当前有效的专业介绍。',[e('major_profile',{'major':'金融学'},action='unresolved')])
    add('按2026年章程查询四人间每学年的住宿费，不采用其他房型。',[e('policy',{'year':'2026','room_type':'4人间'},action='unresolved')])
    return rows

def prepare():
    for sub in ['cases','results','frozen_source']:(O/sub).mkdir(exist_ok=True)
    rows=fresh();r.jl(O/'cases/inputs.jsonl',[{k:v for k,v in x.items() if k!='reference'} for x in rows]);r.jl(O/'cases/references.jsonl',[dict(id=x['id'],reference=x['reference']) for x in rows])
    paths=list((P/'src').rglob('*.py'))+list((P/'tests').glob('*.py'))+[P/'scripts'/n for n in ['readiness_final_run.py','readiness_run.py','readiness_followup_run.py','readiness_metrics.py','readiness_metrics_v2.py','readiness_data.py','verify_phase4_tasks.py','phase4_comparison.py','revision_cycle.py']]+[P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    protocol=r.read(B2/'protocol.json');protocol.update(status='third_frozen_interface_closure',source_hashes={str(p.relative_to(P)):r.file_sha(p) for p in paths},input_hashes={str(p.relative_to(O)):r.file_sha(p) for p in (O/'cases').iterdir()},maximum_calls=32,live_questions=16,live_calls_max=32,reader_calls=0,seed=20261211,prior_reader_reanalysis=dict(source=str(B2/'results/reader_runs.jsonl'),sha256=r.file_sha(B2/'results/reader_runs.jsonl'),change='Report both original literal quote score and whitespace-only PDF normalization; no new reader predictions or claim of independent accuracy.'),predeclared_gates=dict(old40_and24_saved_proposal_business='64/64',new_expression_binding='at_least_13_of_16',new_expression_business='at_least_13_of_16',new_expression_wrong_adoption='zero',old64_adjudication='64/64',old_retrieval_and_hybrid='18/18_and_12/12',software_tests='all_pass',source_and_metric_freeze='valid',training_or_official_data_mutations='none'),gate_interpretation='Controlled new-module development may begin when these engineering/evaluation gates hold; this is not a formal empirical claim or evidence that another module is necessary.')
    r.write(O/'protocol.json',protocol)
    for path in paths:
        dest=O/'frozen_source'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print('frozen third version: 16 new expressions, maximum 32 model calls')

def replay():
    r.O=O;r.verify();from src.task_contract import compile_plan
    g=r.get_evidence_gateway();out=[]
    for base in [B1,B2]:
        refs={x['id']:x['reference'] for x in r.lines(base/'cases/references.jsonl')};inputs={x['id']:x for x in r.lines(base/'cases/inputs.jsonl')};calls=r.lines(base/'results/live_calls.jsonl')
        for saved in r.lines(base/'results/live_runs.jsonl'):
            audit=saved['compiled']['planning_validation'];p=audit.get('initial_proposal') if audit.get('repair_attempted') and not audit.get('repair_accepted') else None
            if p is None:
                call=next(x for x in reversed(calls) if x['id']==saved['id']);p={}
                for tc in call['tool_calls']:p.update(tc['args'])
            c=compile_plan(inputs[saved['id']]['question'],p,major_names={f['major_norm'] for f in g.facts.values() if f.get('major_norm')},province_names={f['province'] for f in g.facts.values() if f.get('province')});state=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],condition_scopes=c['scopes'])
            with contextlib.redirect_stdout(io.StringIO()):ex=r.execute_native(state,c['question'])
            out.append(dict(id=saved['id'],source_version=base.name,compiled=state,execution=ex,score=native_score(state,ex,refs[saved['id']])))
    r.jl(O/'results/previous64_replay.jsonl',out);print('previous saved-proposal business',sum(x['score']['business_correct'] for x in out),'/64')

def live():r.O=O;r.live()

def analyze():
    r.O=O;r.verify();refs={x['id']:x['reference'] for x in r.lines(O/'cases/references.jsonl')};scores=[]
    for row in r.lines(O/'results/live_runs.jsonl'):scores.append(dict(id=row['id'],**native_score(row['compiled'],row['execution'],refs[row['id']])))
    r.jl(O/'results/live_scores.jsonl',scores)
    ctx={(x['id'],x['config']):x for x in r.lines(B2/'cases/precomputed_reader_contexts.jsonl')};gold={x['id']:x for x in r.lines(B2/'cases/generation_references.jsonl')};reader=[]
    for row in r.lines(B2/'results/reader_runs.jsonl'):
        c=ctx[(row['id'],row['config'])];reader.append(dict(id=row['id'],config=row['config'],score=reader_score(row.get('parsed'),c['context'],c['id_mapping'],gold[row['id']])))
    r.jl(O/'results/reader_quote_reanalysis.jsonl',reader)
    report=dict(new_expression=dict(n=len(scores),binding_exact=sum(x['binding_exact'] for x in scores),business_correct=sum(x['business_correct'] for x in scores),wrong_adoptions=sum(c.get('action')=='adopt' and c.get('expected_action') in {'clarify','unresolved'} for x in scores for c in x['checks']),failures=[x['id'] for x in scores if not x['business_correct']]),previous_saved_proposals=dict(n=64,business_correct=sum(x['score']['business_correct'] for x in r.lines(O/'results/previous64_replay.jsonl'))),reader_reanalysis={config:dict(n=12,literal_score=sum(x['score']['literal_quote_strict_correct'] for x in reader if x['config']==config),whitespace_normalized_score=sum(x['score']['correct'] for x in reader if x['config']==config),is_reanalysis_not_new_predictions=True) for config in ['sparse_RAG','naive_dual','revised']},API_calls=r.read(O/'results/live_status.json')['calls'],live_fatal=r.read(O/'results/live_status.json')['fatal'],human_labels=0,independent_test=False)
    r.write(O/'results/report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()
