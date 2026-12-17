"""Score a completed continuation, audit reuse, export results without changing frozen methods."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_unified_eval as run

def main():
    original=run.OUT;child=original/'continuation_01';status=run.read(child/'run_status.json')
    if status['status']!='complete':raise ValueError('continuation is incomplete; retain partial denominators')
    run.OUT=child;run.verify()
    oldrows={r['id']:r for r in run.lines(original/'predictions.jsonl')};rows=run.lines(child/'predictions.jsonl');newrows={r['id']:r for r in rows};oldcalls=run.lines(original/'model_calls.jsonl');newcalls=run.lines(child/'model_calls.jsonl')
    reused=[id for id,r in oldrows.items() if r['status']=='complete'];assert all(newrows[id]==oldrows[id] for id in reused);assert newcalls[:len(oldcalls)]==oldcalls
    assert (child/'protocol.json').read_bytes()==(original/'protocol.json').read_bytes();assert (child/'controlled_predictions.jsonl').read_bytes()==(original/'controlled_predictions.jsonl').read_bytes()
    interrupted=[id for id,r in oldrows.items() if r['status']=='failed'];assert all(newrows[id].get('resumed_saved_planning_and_tools') and newrows[id]['mechanisms']==oldrows[id]['mechanisms'] for id in interrupted)
    if not (child/'evaluation.json').exists():run.evaluate()
    else:
        evaluation=run.read(child/'evaluation.json')
        assert evaluation['run_status']==status and all(evaluation['systems'][m]['n']==24 for m in run.SYSTEMS)
    sys.path.append(r'D:\ProgramData\Anaconda3\lib\site-packages')
    import report_unified_eval as report
    report.main()
    run.write(child/'continuation_integrity.json',dict(original_completed_predictions_reused=len(reused),all_reused_predictions_identical=True,original_calls_prefix_preserved=True,old_failed_API_calls_retained=sum(c.get('success') is False for c in oldcalls),planning_reused_for_interrupted_ids=interrupted,controlled_predictions_unchanged=True,frozen_protocol_unchanged=True,actual_physical_calls=len(newcalls),successful_calls=sum(c.get('success') is True for c in newcalls),latency_note='仅完成路径计算耗时，不包含账户恢复等待；旧失败API次数单独保留。'))
    refs={r['id']:r for r in run.lines(run.FINAL/'final_references.jsonl')};diagnostics=[]
    for row in rows:
        relevant={id for t in refs[row['id']]['tasks'] for id in t['required_ids']};coverage={m:dict(required=len(relevant),present=len(relevant & {f['id'] for f in row['systems'][m]['context']['records']})) for m in run.SYSTEMS}
        a=row['systems']['strong_rule'];b=row['systems']['proposed'];same_context=json.dumps(a['context'],sort_keys=True,ensure_ascii=False)==json.dumps(b['context'],sort_keys=True,ensure_ascii=False)
        diagnostics.append(dict(id=row['id'],reader_context_reference_ID_coverage=coverage,strong_rule_and_proposed_reader_input_identical=same_context,reader_output_exactly_equal=a['answer']==b['answer']))
    aggregate={m:dict(required=sum(r['reader_context_reference_ID_coverage'][m]['required'] for r in diagnostics),present=sum(r['reader_context_reference_ID_coverage'][m]['present'] for r in diagnostics)) for m in run.SYSTEMS}
    run.write(child/'evidence_and_reader_diagnostics.json',dict(coverage=aggregate,identical_strong_rule_proposed_inputs=sum(r['strong_rule_and_proposed_reader_input_identical'] for r in diagnostics),n=24,interpretation='参考证据ID在最终reader上下文中的覆盖。不同配置的检索/工具路径不同，不作为公平同配置Recall@5或MRR对比；相同输入下的reader差异不归因于条件算法。',per_question=diagnostics))
    run.write(child/'delivery_hashes_final.json',{str(p.relative_to(child)):run.sha(p) for p in child.rglob('*') if p.is_file() and p.name!='delivery_hashes_final.json'})
    print(json.dumps(dict(completed=24,physical_calls=len(newcalls),reused_questions=len(reused),reference_evidence_coverage=aggregate,output=str(child)),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
