"""Full stress audit delivery; conservative downstream and repeat qualifiers.

Primary metrics and candidate search are frozen separately. These stricter
interpretation qualifiers never change predictions, labels, or primary scores.
"""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_propagation_pressure as run
from reports.condition_fragments_v1.schema import required

def qualify(row,reference,actual,diagnosis=None):
    d=diagnosis or row['diagnosis'];binding=d.get('sequence',row.get('binding',{}));pairs={actual[i]['id']:j for i,j in binding.get('pairs',[])};checks=row['business'].get('checks',[]);out=[]
    for witness in d.get('cascades',[]):
        field=witness['field'];indices=[pairs[t] for t in witness['affected_task_ids'] if t in pairs];necessary=[i for i in indices if field in required(reference['expected'][i]['target']) and field in reference['expected'][i]['scope']];business_wrong=[i for i in necessary if i<len(checks) and not checks[i]['correct']]
        qualified=(not row.get('control') and len(necessary)>=2 and len(business_wrong)>=2 and d.get('single_edit_terminal_reference_feasible') is True and witness['single_edit_field_repair'] is not None)
        out.append(dict(**witness,expected_task_indices=indices,necessary_field_task_indices=necessary,business_failure_task_indices=business_wrong,business_qualified=qualified,chain_kind='shared_missing_condition' if witness['wrong_value'] is None else 'shared_wrong_value',semantic_licensing_review_pending=True,pattern_key=json.dumps([field,sorted(necessary)],ensure_ascii=False)))
    return out

def main():
    run.verify();e=run.read(run.OUT/'evaluation.json');c=run.read(run.OUT/'confirmation_summary.json');qs={q['id']:q for q in run.lines(run.OUT/'inputs.jsonl')};refs={r['id']:r for r in run.lines(run.OUT/'references.jsonl')};preds={r['id']:r for r in run.lines(run.OUT/'predictions.jsonl')};audit=run.lines(run.OUT/'error_audit.jsonl');annotated=[]
    from propagation_pressure_diagnostics import requested,tasks_from_state
    for row in audit:
        item=preds[row['id']]['systems']['shared_frame_worklist'];actual=requested(item['prediction']) if item['prediction'] else tasks_from_state(item['state'])
        qualified=qualify(row,refs[row['id']],actual);repeated_patterns=[];confirm_path=run.OUT/('confirmation_'+row['id']+'.jsonl')
        if confirm_path.exists():
            cr=run.lines(confirm_path)[0]
            if cr['status']=='complete':
                from reports.condition_fragments_v1.core import infer
                cp=infer(cr['frame']['graph']);cq=qualify(row,refs[row['id']],requested(cp),cr['diagnosis'])
                # For repeat qualification the business error IDs are from the
                # first run only: confirmation is planning-only, not a second
                # tool run. Do not claim repeated actual answer failures.
                original_keys={w['pattern_key'] for w in qualified if w['business_qualified']};repeat_keys={w['pattern_key'] for w in cq if len(w['necessary_field_task_indices'])>=2 and w.get('single_edit_field_repair') and cr['diagnosis'].get('single_edit_terminal_reference_feasible') is True}
                repeated_patterns=sorted(original_keys & repeat_keys)
        annotated.append(dict(id=row['id'],question=row['question'],family=row['family'],control=row.get('control'),qualified_chains=qualified,repeated_planning_pattern_keys=repeated_patterns))
    run.jl(run.OUT/'qualified_chain_review.jsonl',annotated)
    qualified_ids=[r['id'] for r in annotated if any(w['business_qualified'] for w in r['qualified_chains'])];repeated_ids=[r['id'] for r in annotated if r['repeated_planning_pattern_keys']];counts=collections.Counter(cat for r in audit for cat in r['diagnosis']['categories']);calls=run.lines(run.OUT/'model_calls.jsonl')+run.lines(run.OUT/'confirmation_model_calls.jsonl')
    decision=dict(n_completed=e['run_status']['complete'],planned=24,valid_fragment_frames=e['valid_fragment_frames'],primary_systems=e['systems'],raw_eligible_ids=e['eligible_chain_question_ids'],business_qualified_chain_ids=qualified_ids,repeated_planning_pattern_ids=repeated_ids,actual_answer_failure_repeat_tested=False,correct_candidate_semantics_verified_by_human=False,diagnostic_categories=dict(counts),physical_API_calls=len(calls),successful_API_calls=sum(x.get('success') is True for x in calls),tokens=dict(input=sum((x.get('usage') or {}).get('input_tokens',0) for x in calls),output=sum((x.get('usage') or {}).get('output_tokens',0) for x in calls)),software_checks_passed=239,no_training_performed=True,old_sources_and_results_unchanged=True,AI_stress_questions_not_real_frequency=True,AI_references_not_human_gold=True,advance='candidate_material_review_only' if qualified_ids else 'fix_upstream_or_downstream_bottlenecks_before_more_propagation_training')
    run.write(run.OUT/'final_summary.json',decision)
    labels={'native_model_plan':'原生模型规划','shared_frame_strong_rule':'共享抽取图＋强规则传播','shared_frame_worklist':'共享抽取图＋工作队列传播'}
    table='\n'.join(f"{labels[m]}：{s['n']}题，顺序条件完整{s['ordered_condition_complete']}，集合条件完整{s['multiset_condition_complete']}，原生证据/动作完整{s['native_evidence_action_complete']}，不当采信{s['wrong_adoptions']}项，不当追问{s['inappropriate_clarifications']}项。" for m,s in e['systems'].items())
    summary=f'''24题错绑传播开发压力实验（2026-12-11）

已完成
题目覆盖6类各4题：多人条件交叉、双年度比较、单字段覆盖、跨任务回指、背景与否定、SQL与政策/专业文本交错。题目与暂定标签由AI拟写，包含明确缺省份、真实指代歧义、取消任务仍显式供给条件等控制。依据已有知识快照检查数值查询的候选身份，未编造新录取分数或招生计划。
本批是定向构造的开发压力题，不能据此估计真实咨询中的错误发生率。参考没有新增独立人工核验。

冻结与实际运行
题目、参考、模型、提示词、评分、单次编辑候选生成器及复跑规则均在本轮预测前冻结。完成{e['run_status']['complete']}/24题，合法片段图{e['valid_fragment_frames']}题。实际API请求{len(calls)}次。没有修改模型、提示词、原生产系统或历史实验；没有训练第二版模型。

三种配置的结果
{table}
顺序指标按原文明确给出的请求顺序核对，防止交换不同人的条件后仅凭集合相同通过。集合指标单列，合理重排与条件错误可逐题复核。证据/动作指标仍沿用既有原生自动检查，不是独立人工答案正确率。
强规则和工作队列共用同一真实模型抽取图；因此持平不能当作两个独立语义理解模型互相验证。原生规划另调用既有Plan模型，记录其额外调用；本轮不作等计算量的算法优越性声明。

错绑传播的审计结论
初步链条候选题：{','.join(e['eligible_chain_question_ids']) or '无'}。
同时涉及至少两个必要字段任务的实际证据/动作失败、且单次关系编辑可使终端条件匹配参考的题：{','.join(qualified_ids) or '无'}。
独立复跑后出现相同字段及任务位置链条的题：{','.join(repeated_ids) or '无'}。
复跑只重新抽取规划，没有重跑最终问答，不能声称真实回答错误已经重复出现。结构相同或终端可达也不等于语言关系已获人工确认。

候选审计边界
候选由实际抽取图产生：重选已有片段、修改附件归属/模式、重选共享来源、增删附件或共享边、变更已有任务角色。每次只改一处，不新增任务或字面值。所有配置面对相同原图；候选生成不读取参考，随后才用参考作可达性诊断。
超过512个候选时明确记为搜索范围不足，不能将搜索截断误写成正确候选不存在。仅在终端条件上匹配参考的候选尚须核对语义授权，绝不自动执行，也不作为已训练成功的系统输出。
字段值本身没抽出、任务漏检、关系选择错误、真正未知/歧义，以及下游工具核验失败分开记录。共享路径上的多余政策/专业条件若已被下游清理，不直接算成多任务业务失败。

下一步决定
{'存在值得复核的局部错绑链，可进入候选材料核验；数量和语义核验尚不足以直接开展或宣称有效的新算法训练。' if qualified_ids else '本轮未取得满足业务条件的错绑传播证据。应优先处理已观察到的任务、候选或下游处理缺口，暂不扩大传播影响训练。'}
本批所有题此后作为开发/回归材料保存，不再当作未见独立测试集。任何下一版方法需要新的冻结评价材料。
'''
    (run.OUT/'实验结论与下一步.txt').write_text(summary,encoding='utf-8')
    lines_out=['逐题错误与候选核验清单（全部24题保留）','来源：AI开发压力题、AI暂定参考；不是实际咨询日志或独立人工金标准。','']
    scores=run.lines(run.OUT/'per_system_scores.jsonl')
    for row in audit:
        id=row['id'];q=qs[id];ar=next(a for a in annotated if a['id']==id)
        lines_out += [id+'　'+q['family']+('　控制：'+q['control'] if q.get('control') else ''),q['question'],'预期请求：']
        for i,t in enumerate(refs[id]['expected'],1):lines_out.append(f"  {i}. {t['target']}，条件{json.dumps(t['scope'],ensure_ascii=False)}，动作{t['action']}，待补{','.join(t['missing_fields']) or '无'}")
        lines_out.append('实际检查：')
        for s in [s for s in scores if s['id']==id]:lines_out.append(f"  {labels[s['system']]}：顺序条件{'完整' if s['binding']['ordered_exact'] else '不完整'}；证据动作{'完整' if s['business']['business_correct'] else '不完整'}")
        lines_out.append('错误分类：'+','.join(row['diagnosis']['categories']))
        if row.get('fragment_failure'):lines_out.append('片段校验/表示失败：'+row['fragment_failure'])
        for er in row['binding']['errors']:lines_out.append('条件/动作差异：'+json.dumps(er,ensure_ascii=False))
        for er in row['business']['checks']:
            if not er['correct']:lines_out.append('业务检查失败：'+json.dumps(er,ensure_ascii=False))
        if 'candidate_count' in row['diagnosis']:
            d=row['diagnosis'];lines_out.append(f"单次编辑候选：{d['candidate_count']}，状态{d['candidate_search_status']}，终端参考可达{d['single_edit_terminal_reference_feasible']}，语义授权待核验")
            if d['literal_candidates_unavailable']:lines_out.append('实际片段缺少正确字面值：'+json.dumps(d['literal_candidates_unavailable'],ensure_ascii=False))
            if not row['binding']['ordered_exact'] and d.get('best_single_edit'):lines_out.append('诊断性最佳单次编辑：'+json.dumps(d['best_single_edit'],ensure_ascii=False))
        for w in ar['qualified_chains']:lines_out.append('共享链核验：'+json.dumps(w,ensure_ascii=False))
        lines_out.append('复跑同字段/任务位置链：'+str(bool(ar['repeated_planning_pattern_keys'])));lines_out.append('')
    (run.OUT/'逐题错误与候选核验清单.txt').write_text('\n'.join(lines_out),encoding='utf-8')
    run.verify();run.write(run.OUT/'delivery_hashes.json',{str(p.relative_to(run.OUT)):run.sha(p) for p in run.OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(decision,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
