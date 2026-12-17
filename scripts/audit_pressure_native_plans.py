"""Supplementary read-only failure audit of the native baseline, without reruns."""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_propagation_pressure as run
from propagation_pressure_diagnostics import tasks_from_state
from reports.condition_fragments_v1.schema import required

def main():
    run.verify();qs={q['id']:q for q in run.lines(run.OUT/'inputs.jsonl')};refs={r['id']:r for r in run.lines(run.OUT/'references.jsonl')};scores={s['id']:s for s in run.lines(run.OUT/'per_system_scores.jsonl') if s['system']=='native_model_plan'};rows=[];categories=collections.Counter()
    calls=run.lines(run.OUT/'model_calls.jsonl')
    for row in run.lines(run.OUT/'predictions.jsonl'):
        state=row['native_state'];s=scores[row['id']];actual=tasks_from_state(state);guard=any('bounded_parse_failure' in c.get('issues',[]) for c in state['task_contracts'].values());reasons=state.get('planning_validation',{}).get('remaining_issues',[]);necessary=[];extra=[]
        for e in s['binding']['errors']:
            gold=refs[row['id']]['expected'][e['expected_task_index']];nf=[f for f in e['field_errors'] if f in required(gold['target']) and f in gold['scope']]
            if nf:necessary.append(dict(**e,necessary_wrong_fields=nf))
            else:extra.append(e)
        cat='native_plan_validation_guard' if guard else 'necessary_condition_error' if necessary else 'extra_scope_cleaned_by_downstream' if extra and s['business']['business_correct'] else 'no_detected_failure' if s['business']['business_correct'] else 'other_native_failure';categories[cat]+=1
        # Save the actual last native proposal for citation/relationship review.
        native_calls=[c for c in calls if c['id']==row['id'] and c['stage']=='native'];proposal=(native_calls[-1].get('tool_calls') or []) if native_calls else []
        rows.append(dict(id=row['id'],question=qs[row['id']]['question'],category=cat,guard=guard,validation_reasons=reasons,necessary_condition_errors=necessary,extra_scope_errors=extra,ordered_condition_complete=s['binding']['ordered_exact'],evidence_action_complete=s['business']['business_correct'],last_native_proposal=proposal,compiled_scopes=state['condition_scopes'],raw_plan_is_not_automatically_accepted=guard))
    run.jl(run.OUT/'native_plan_failure_audit.jsonl',rows)
    summary=dict(n=24,categories=dict(categories),guard_ids=[r['id'] for r in rows if r['guard']],guard_reason_counts=dict(collections.Counter(x for r in rows for x in r['validation_reasons'])),necessary_condition_error_ids=[r['id'] for r in rows if r['necessary_condition_errors']],extra_scope_cleaned_ids=[r['id'] for r in rows if r['category']=='extra_scope_cleaned_by_downstream'],truncated_model_responses=sum(c.get('finish_reason')=='length' for c in calls),no_new_model_calls=True,conclusion='Native baseline failures mostly end in whole-plan guard; field-chain correctness is unobservable in those guarded plans. Do not count them as established multi-task wrong-value propagation.')
    run.write(run.OUT/'native_plan_failure_audit_summary.json',summary)
    note=f'''补充核对：原生规划失败与片段分支失败（2026-12-11）

本轮24题全部保留，调用64次且全部成功，没有HTTP限额或余额错误。
原生规划：10题触发整题校验保护，4题携带专业介绍不需要的附加条件但下游已正确处理，10题原始条件及业务检查均完整。合计业务检查通过14/24。
原生保护题为{','.join(summary['guard_ids'])}。校验原因计数：{json.dumps(summary['guard_reason_counts'],ensure_ascii=False)}。这些是当前规范下的引用、继承或值落地失败，不直接判定为模型已经生成多个错误答案，也不能不经检查就删除校验。
其中8题报告inheritance_reference_not_explicit，PS013报告继承字段未确定，PS016报告取值未落地。应查看保存的原始proposal与原文，判断是引用范围过短、继承来源错误、前向引用未解决，还是规范无法表达；不能仅凭错误码断言所有校验都过严。

片段图分支：20题取得有效图；其中19题条件及业务均完整，PS002将小周的省份、科类和专业带入“只按他自己的年度”的政策任务。这个字段相关性错误没有沿共享链造成多个任务同时出错。
其余4题回退：PS003和PS022为intent_quote非原文；PS016的指代歧义被写入Unknown字段，但其引用未通过字段落地校验；PS019为重复引用定位不明确。PS022由原生规划成功接住，另外3题整体转复核。最终条件及业务检查均通过20/24。
PS016的AI参考使用两个条件片段的alternative关系，已经通过当前框架校验，因此不能据此断言系统完全不能表示该类歧义；需要区分模型选择的表示方式与框架本身的能力。

研究结论
在20个可审计的有效片段图中，没有发现满足预设条件的多任务错绑传播链。4题没有有效图，不能据此声称其内部不存在关系问题。原生保护题也不构成可直接用于传播影响训练的错误关系样本。
目前更有依据的下一步是核对并修复引用落地、歧义表示、校验失败的局部隔离，以及任务相关字段选择。先修复这些已观察到的缺口，再决定算法训练方向；本轮不启动新的传播影响训练。
本批仍为AI开发压力题与暂定参考，无新增独立人工核验，不代表真实招生咨询中的发生率。
'''
    (run.OUT/'原生规划补充核对与下一步.txt').write_text(note,encoding='utf-8');run.verify();run.write(run.OUT/'delivery_hashes_final.json',{str(p.relative_to(run.OUT)):run.sha(p) for p in run.OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes_final.json'});print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
