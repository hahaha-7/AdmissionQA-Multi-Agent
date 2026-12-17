"""Final bounded check of common missing-field forms; previous scores stay intact."""
from pathlib import Path
import sys,json,contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_run as r
from readiness_metrics import native_score
from readiness_data import expected
P=r.P;B1=P/'reports/baseline_readiness_20261210_01';B2=P/'reports/baseline_readiness_20261210_02';B3=P/'reports/baseline_readiness_20261210_03';O=P/'reports/baseline_readiness_20261210_04'

def prepare():
    for sub in ['cases','results','frozen_source']:(O/sub).mkdir(exist_ok=True)
    rows=[];names={'year':'年份','province':'省份','subject_track':'科类','major':'专业'};allvalues=dict(year='2024',province='安徽',subject_track='历史',major='英语')
    for field,name in names.items():
        for prefix in ['没有提供','不清楚']:
            scope={k:v for k,v in allvalues.items() if k!=field};q='我'+prefix+name+'，请查询'+''.join(scope.values())+'最低分。';rows.append(dict(id=f'M{len(rows)+1:02d}',panel='missing_field_closure',split='new_expression',question=q,source='AI_authored_not_human',reference={'tasks':[expected('admission_min',scope,action='clarify',missing=[field])]}))
    r.jl(O/'cases/inputs.jsonl',[{k:v for k,v in x.items() if k!='reference'} for x in rows]);r.jl(O/'cases/references.jsonl',[dict(id=x['id'],reference=x['reference']) for x in rows])
    paths=list((P/'src').rglob('*.py'))+list((P/'tests').glob('*.py'))+[P/'scripts'/name for name in ['readiness_missing_closure.py','readiness_metrics.py','readiness_metrics_v2.py','readiness_run.py','readiness_data.py','verify_phase4_tasks.py','phase4_comparison.py','revision_cycle.py']]+[P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    protocol=r.read(B3/'protocol.json');protocol.update(status='fourth_frozen_missing_condition_closure',source_hashes={str(p.relative_to(P)):r.file_sha(p) for p in paths},input_hashes={str(p.relative_to(O)):r.file_sha(p) for p in (O/'cases').iterdir()},maximum_calls=16,live_questions=8,live_calls_max=16,reader_calls=0,seed=20261212,predeclared_gates=dict(saved_proposal_regressions='80/80',new_missing_condition_actions='8/8',old64_adjudication='64/64',old18_retrieval='18/18',old12_hybrid='12/12',tests='all_pass',data_metrics_and_source='frozen_before_predictions',official_database_and_protected_algorithms='unchanged'),independent_test=False,human_verified_questions=0)
    r.write(O/'protocol.json',protocol)
    for path in paths:
        dest=O/'frozen_source'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print('frozen missing-condition closure: 8 new expressions, maximum 16 calls')

def replay():
    r.O=O;r.verify();from src.task_contract import compile_plan
    g=r.get_evidence_gateway();out=[]
    for base in [B1,B2,B3]:
        refs={x['id']:x['reference'] for x in r.lines(base/'cases/references.jsonl')};inputs={x['id']:x for x in r.lines(base/'cases/inputs.jsonl')};calls=r.lines(base/'results/live_calls.jsonl')
        for saved in r.lines(base/'results/live_runs.jsonl'):
            audit=saved['compiled']['planning_validation'];proposal=audit.get('initial_proposal') if audit.get('repair_attempted') and not audit.get('repair_accepted') else None
            if proposal is None:
                call=next(x for x in reversed(calls) if x['id']==saved['id']);proposal={}
                for tc in call['tool_calls']:proposal.update(tc['args'])
            c=compile_plan(inputs[saved['id']]['question'],proposal,major_names={f['major_norm'] for f in g.facts.values() if f.get('major_norm')},province_names={f['province'] for f in g.facts.values() if f.get('province')});state=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],condition_scopes=c['scopes'])
            with contextlib.redirect_stdout(io.StringIO()):ex=r.execute_native(state,c['question'])
            out.append(dict(id=saved['id'],source_version=base.name,compiled=state,execution=ex,score=native_score(state,ex,refs[saved['id']])))
    r.jl(O/'results/previous80_replay.jsonl',out);print('saved-proposal business replay',sum(x['score']['business_correct'] for x in out),'/80')

def live():r.O=O;r.live()
def analyze():
    r.O=O;r.verify();refs={x['id']:x['reference'] for x in r.lines(O/'cases/references.jsonl')};scores=[]
    for row in r.lines(O/'results/live_runs.jsonl'):scores.append(dict(id=row['id'],**native_score(row['compiled'],row['execution'],refs[row['id']])))
    r.jl(O/'results/live_scores.jsonl',scores);report=dict(new_expression=dict(n=len(scores),binding_exact=sum(x['binding_exact'] for x in scores),business_correct=sum(x['business_correct'] for x in scores),failures=[x['id'] for x in scores if not x['business_correct']]),previous_saved_proposals=dict(n=80,business_correct=sum(x['score']['business_correct'] for x in r.lines(O/'results/previous80_replay.jsonl'))),API_calls=r.read(O/'results/live_status.json')['calls'],live_fatal=r.read(O/'results/live_status.json')['fatal'],human_labels=0,independent_test=False)
    r.write(O/'results/report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()
