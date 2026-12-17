"""Bounded adjacent-absence proof check after freezing the final baseline."""
from pathlib import Path
import sys,json,contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_run as r
import readiness_missing_closure as prev
from readiness_metrics import native_score
from readiness_data import expected
P=r.P;VERSIONS=[P/f'reports/baseline_readiness_20261210_{i:02d}' for i in range(1,5)];O=P/'reports/baseline_readiness_20261210_05'

def prepare():
    for name in ['cases','results','frozen_source']:(O/name).mkdir(exist_ok=True)
    inputs=[];names={'province':'地区','year':'年份','subject_track':'科类','major':'专业'};values=dict(year='2025',province='安徽',subject_track='历史',major='英语')
    for field,name in names.items():
        scope={k:v for k,v in values.items() if k!=field};q='暂时没有提供'+name+'，想查询'+''.join(scope.values())+'最低分。';inputs.append(dict(id=f'L{len(inputs)+1:02d}',panel='absence_quote_closure',split='new_expression',question=q,reference={'tasks':[expected('admission_min',scope,action='clarify',missing=[field])]},source='AI_authored_not_human'))
    r.jl(O/'cases/inputs.jsonl',[{k:v for k,v in x.items() if k!='reference'} for x in inputs]);r.jl(O/'cases/references.jsonl',[dict(id=x['id'],reference=x['reference']) for x in inputs])
    paths=list((P/'src').rglob('*.py'))+list((P/'tests').glob('*.py'))+[P/'scripts'/n for n in ['readiness_last_check.py','readiness_missing_closure.py','readiness_run.py','readiness_metrics.py','readiness_metrics_v2.py','readiness_data.py','verify_phase4_tasks.py','phase4_comparison.py','revision_cycle.py']]+[P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    protocol=r.read(VERSIONS[-1]/'protocol.json');protocol.update(status='final_frozen_single_sentence_absence_proof',source_hashes={str(p.relative_to(P)):r.file_sha(p) for p in paths},input_hashes={str(p.relative_to(O)):r.file_sha(p) for p in (O/'cases').iterdir()},maximum_calls=8,live_questions=4,live_calls_max=8,reader_calls=0,seed=20261213,predeclared_gates=dict(saved_proposal_business='88/88',new_expression_actions='4/4',old64_adjudication='64/64',old18_retrieval='18/18',old12_hybrid='12/12',software_tests='all_pass',input_method_scorer_freeze='valid',official_data_and_old_algorithms='unchanged'))
    r.write(O/'protocol.json',protocol)
    for path in paths:
        dest=O/'frozen_source'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print('final baseline frozen: four new questions, at most eight calls')

def replay():
    r.O=O;r.verify();from src.task_contract import compile_plan
    g=r.get_evidence_gateway();out=[]
    for base in VERSIONS:
        refs={x['id']:x['reference'] for x in r.lines(base/'cases/references.jsonl')};inputs={x['id']:x for x in r.lines(base/'cases/inputs.jsonl')};calls=r.lines(base/'results/live_calls.jsonl')
        for saved in r.lines(base/'results/live_runs.jsonl'):
            audit=saved['compiled']['planning_validation'];proposal=audit.get('initial_proposal') if audit.get('repair_attempted') and not audit.get('repair_accepted') else None
            if proposal is None:
                call=next(x for x in reversed(calls) if x['id']==saved['id']);proposal={}
                for tc in call['tool_calls']:proposal.update(tc['args'])
            c=compile_plan(inputs[saved['id']]['question'],proposal,major_names={f['major_norm'] for f in g.facts.values() if f.get('major_norm')},province_names={f['province'] for f in g.facts.values() if f.get('province')});state=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'],condition_scopes=c['scopes'])
            with contextlib.redirect_stdout(io.StringIO()):ex=r.execute_native(state,c['question'])
            out.append(dict(id=saved['id'],source_version=base.name,compiled=state,execution=ex,score=native_score(state,ex,refs[saved['id']])))
    r.jl(O/'results/previous88_replay.jsonl',out);print('saved-proposal business replay',sum(x['score']['business_correct'] for x in out),'/88')

def live():r.O=O;r.live()
def analyze():
    r.O=O;r.verify();refs={x['id']:x['reference'] for x in r.lines(O/'cases/references.jsonl')};scores=[]
    for row in r.lines(O/'results/live_runs.jsonl'):scores.append(dict(id=row['id'],**native_score(row['compiled'],row['execution'],refs[row['id']])))
    r.jl(O/'results/live_scores.jsonl',scores);report=dict(new_expression=dict(n=len(scores),binding_exact=sum(x['binding_exact'] for x in scores),business_correct=sum(x['business_correct'] for x in scores),failures=[x['id'] for x in scores if not x['business_correct']]),previous_saved_proposals=dict(n=88,business_correct=sum(x['score']['business_correct'] for x in r.lines(O/'results/previous88_replay.jsonl'))),API_calls=r.read(O/'results/live_status.json')['calls'],live_fatal=r.read(O/'results/live_status.json')['fatal'],human_labels=0,independent_test=False)
    r.write(O/'results/report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()
