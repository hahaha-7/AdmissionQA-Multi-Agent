"""Replay frozen planner cards through actual nodes; no LLM/answer evaluation."""
from pathlib import Path
import sys,json,argparse,io,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import active_card
from src.nodes.router import task_router
from src.nodes.data_analyst import sql_generator_node,sql_executor_node
from src.nodes.rag_expert import rag_expert_node
from src.nodes.contract_guard import contract_guard_node
from src.evidence_gateway import DEFAULT_DB,file_sha

def run(batch):
    protocol=json.loads((batch/'pilot_protocol.json').read_text(encoding='utf-8'))
    if not all(file_sha(Path(p))==h for p,h in protocol['source_sha256'].items()):raise ValueError('planner source changed before replay')
    before=file_sha(DEFAULT_DB);results=[]
    with (batch/'tool_replay.jsonl').open('x',encoding='utf-8') as output:
        for line in (batch/'planner_runs.jsonl').read_text(encoding='utf-8').splitlines():
            row=json.loads(line);state=dict(row,past_steps=[],tool_evidence=[],contract_outcomes=[]);trace=[]
            while state['plan']:
                if len(trace)>=60:raise ValueError('unexpected contract loop')
                card=active_card(state);route=task_router(state)
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if route=='data_analyst':
                        state.update(sql_generator_node(state));update=sql_executor_node(state)
                    elif route=='rag_agent':update=rag_expert_node(state)
                    elif route=='contract_guard':update=contract_guard_node(state)
                    else:raise ValueError('unexpected non-business route '+route)
                entry=dict(contract_id=card['id'],target=card['target'],role=card['role'],route=route,
                    scope=card['scope'],contract_status=card['status'],missing_fields=card['missing_fields'],issues=card['issues'],
                    tool_executed=bool(update.get('tool_evidence')))
                if update.get('tool_evidence'):
                    bundle=update['tool_evidence'][0]
                    entry.update(tool_status=bundle['status'],records=bundle['records'],evidence_ids=[e['evidence_id'] for e in bundle['evidence']])
                    if route=='data_analyst':
                        for record in bundle['records']:
                            assert str(record['admission_year'])==card['scope']['year']
                            assert record['province']==card['scope']['province']
                            assert record['subject_track']==card['scope']['subject_track'].removesuffix('类')
                            assert record['major_norm']==card['scope']['major']
                else:entry['node_outcome']=update['contract_outcomes'][0]
                for key,value in update.items():
                    if key in {'past_steps','tool_evidence','contract_outcomes'}:state[key].extend(value)
                    else:state[key]=value
                trace.append(entry)
            result=dict(id=row['id'],trace=trace,remaining_tasks=len(state['plan']))
            output.write(json.dumps(result,ensure_ascii=False)+'\n');results.append(result)
    assert file_sha(DEFAULT_DB)==before
    report=dict(cases=len(results),LLM_calls=0,answer_accuracy_evaluated=False,controlled_overlays_applied=False,
        SQL_requests=sum(t['route']=='data_analyst' for r in results for t in r['trace']),
        actual_SQL_tasks=sum(t['route']=='data_analyst' and t['tool_executed'] for r in results for t in r['trace']),
        reused_SQL_tasks=sum(t.get('node_outcome',{}).get('action')=='evidence_reused' for r in results for t in r['trace']),
        actual_text_retrievals=sum(t['route']=='rag_agent' for r in results for t in r['trace']),
        guard_tasks=sum(t['route']=='contract_guard' for r in results for t in r['trace']),
        empty_SQL_tasks=[dict(id=r['id'],contract_id=t['contract_id'],scope=t['scope']) for r in results for t in r['trace'] if t['route']=='data_analyst' and t.get('tool_status')=='no_records'],
        snapshot_sha256=before,snapshot_unchanged=True,SQL_returned_scope_assertions_passed=True,
        limitation='Text retrieval returns candidates only; semantic applicability and conflict adjudication remain phase 3. This replay uses AI development cases, not independent human evaluation.')
    with (batch/'tool_replay_report.json').open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('--batch',type=Path,required=True);run(p.parse_args().batch.resolve())
