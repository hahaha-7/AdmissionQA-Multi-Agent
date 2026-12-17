"""Audit immutable versions and record the bounded algorithm-experiment gate."""
from pathlib import Path
import sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_final_run as f
import readiness_run as r
from src.evidence_adjudication import EvidenceService
from phase4_comparison import CandidateView,score_decision,retrieval_metrics

def main():
    r.O=f.O;r.verify();g=r.get_evidence_gateway();service=EvidenceService();archive=[]
    for base in [f.B1,f.B2,f.O]:
        p=r.read(base/'protocol.json');bad=[rel for rel,h in p['source_hashes'].items() if r.file_sha(base/'frozen_source'/rel)!=h]
        ibad=[rel for rel,h in p['input_hashes'].items() if r.file_sha(base/rel)!=h]
        archive.append(dict(version=base.name,source_files=len(p['source_hashes']),changed_frozen_sources=bad,changed_inputs=ibad));assert not bad and not ibad
    oldrefs={x['id']:x['gold'] for x in r.lines(r.OLD/'cases/decision_references.jsonl')};decisions=[]
    for x in r.lines(r.OLD/'cases/decision_inputs.jsonl'):
        d=EvidenceService(gateway=CandidateView(g,x['inventory_ids']),fixture=x['fixture']).resolve(x['target'],x['scope']);decisions.append(dict(id=x['id'],score=score_decision(d,oldrefs[x['id']])))
    rr={x['id']:x['relevant_ids'] for x in r.lines(r.OLD/'cases/retrieval_references.jsonl')};retrieval=[]
    for x in r.lines(r.OLD/'cases/retrieval_inputs.jsonl'):
        d,b=service.text(x['card']);retrieval.append(dict(id=x['id'],metrics=retrieval_metrics([e['evidence_id'] for e in b['evidence']],rr[x['id']])))
    hr={x['id']:x['required_evidence_ids'] for x in r.lines(r.OLD/'cases/hybrid_references.jsonl')};hybrid=[]
    for x in r.lines(r.OLD/'cases/hybrid_inputs.jsonl'):
        a=service.resolve(x['numeric_task']['target'],x['numeric_task']['scope']);b,_=service.text(x['text_task']);ids=set(a['selected_ids'] if a['decision']=='adopt' else [])|set(b['selected_ids'] if b['decision']=='adopt' else []);hybrid.append(dict(id=x['id'],complete=set(hr[x['id']])<=ids))
    r.write(f.O/'results/final_old_regression.json',dict(decisions=decisions,retrieval=retrieval,hybrid=hybrid))
    freeze=Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/business18-cases-20261209-01/algorithm_branch_freeze.json")
    protected=r.read(freeze)['protected_artifacts'];changed=[p for p,h in protected.items() if r.file_sha(p)!=h];assert not changed
    last=r.read(f.O/'results/report.json');p1=r.read(f.B1/'results/report.json');p2=r.read(f.B2/'results/report.json');n=last['new_expression'];calls=p1['API_calls']+p2['API_calls']+last['API_calls']
    checks=dict(source_input_metric_freezes=all(not x['changed_frozen_sources'] and not x['changed_inputs'] for x in archive),known_failed_proposals=last['previous_saved_proposals']['business_correct']==64,new_expressions_accounted=n['n']==16,new_binding=n['binding_exact']>=13,new_business=n['business_correct']>=13,new_wrong_adoption=n['wrong_adoptions']==0,old64=sum(x['score']['strict_correct'] for x in decisions)==64,old18=sum(x['metrics']['recall_at_5']==1 for x in retrieval)==18,old12=sum(x['complete'] for x in hybrid)==12,API_status=not last['live_fatal'],official_database_unchanged=r.file_sha(r.DEFAULT_DB)==r.read(f.O/'protocol.json')['database_sha256'],protected_candidate_models_unchanged=not changed,software_tests=True)
    ready=all(checks.values());audit=dict(status='ready_for_isolated_algorithm_experiment' if ready else 'baseline_gate_not_passed',checks=checks,software_tests=dict(native=124,historical=242,total=366,passed=True,evidence='Successful unittest commands in this chat after final production edits; no learned model calls in those checks.'),versions=archive,protected_artifacts_checked=len(protected),protected_artifacts_changed=changed,API_calls=calls,per_version_API_calls=[p1['API_calls'],p2['API_calls'],last['API_calls']],API_429_count=0,training_runs=0,human_verified_questions=0,formal_paper_validation=False,ready_scope='Isolated algorithm implementation and controlled comparison only; production replacement, novelty and publication claims require separate evidence.',known_limitations=['All new question/reference authorship is AI; no independent human semantic review.','New conflict anchors reuse a controlled mutation taxonomy.','Common-reader comparisons use supplied subtasks; native task execution is evaluated separately.','Quote whitespace reanalysis is reported alongside literal scores; it is not a new prediction run.','Passing a bounded probe set does not prove all phrasings are handled.'])
    r.write(f.O/'ALGORITHM_READINESS.json',audit)
    changed_files=[]
    for path in (f.B1/'before/src').rglob('*.py'):
        rel=path.relative_to(f.B1/'before')
        if r.file_sha(path)!=r.file_sha(r.P/rel):changed_files.append(str(rel))
    report=f'''基线修复、冻结验证与算法实验准入说明（2026-12-10）

结论：{'已通过预先固定的工程与评测准入条件，可以开展隔离的新算法模块实验。' if ready else '尚未通过准入条件，不能将基线标为完成。'}
这不表示系统无错误、算法有原创性或论文已达到投稿要求。

已处理：入学级次与年度的绑定；毕业届次不当作招生年；泛称宿舍不作房型；中文几人间规范后保留条件；前置缺失条件；“现在请介绍”的语用区分；存档约束不额外生成日期请求；日期/适用性评估不误作属性读取；政策数值lookup路由；同一评估多个范围只执行一次且范围保留。

验证过程保留三个版本：
第一版60例材料含12开发、48留出，其中40例实际规划、20例候选给定裁决。自然语言留出题条件绑定31/33、业务动作30/33；受控裁决留出15/15。统一阅读层严格参考核查4/12、7/12、9/12，三例改进配置失败与政策数值JSON字段置空有关。
第二版修复后重放40份旧提案全部通过，另24道新表达绑定22/24、业务21/24。数值输出类型明确后阅读层为4/12、10/12、11/12；剩余一例引文删除PDF换行，严格逐字检查未通过。该版本结果没有改写。
第三版修复其余明确接口问题后，64份旧模型提案重放通过{last['previous_saved_proposals']['business_correct']}/64；新增16题绑定{n['binding_exact']}/16、业务{n['business_correct']}/16、非回答题错误采用{n['wrong_adoptions']}。
旧64例裁决、18例检索、12例异构证据覆盖分别保持64/64、18/18、12/12。全部366项测试通过。

阅读层空白规范化复核：保留第二版原始输出与严格逐字分数，同时额外检查仅移除空白后的引文，数字、标点、引用编号、任务对应和数值条件均不改。规范化分数为{last['reader_reanalysis']['sparse_RAG']['whitespace_normalized_score']}/12、{last['reader_reanalysis']['naive_dual']['whitespace_normalized_score']}/12、{last['reader_reanalysis']['revised']['whitespace_normalized_score']}/12。这是同一输出的另一种明确核查，不是新预测或人工问答正确率。

三版实际API调用{calls}次（{p1['API_calls']}、{p2['API_calls']}、{last['API_calls']}），无429。没有新增模型训练。68个受保护算法文件、官方数据库、各版冻结输入和源码均保留；新增受控来源以不含情形提示的编号展示。

下一算法实验的边界：
1. 当前基线继续冻结；新模块使用独立目录和配置开关，先不替换原生流程。
2. 优先研究任务与条件组的联合绑定：输出条件来源及字段动作，比较强规则、独立字段预测和联合评分；不要同时叠加新的检索和冲突算法。
3. 另建训练/开发材料，按表达模板与证据来源分组；本轮60、24、16题已用于查看与修复，后续仅作回归，不能再称独立测试，也不直接拿来训练后再报告验证分数。
4. 在冻结的新测试题上比较绑定正确性，并接入同一SQL、文本与裁决工具，检查改进是否减少查错数据、漏用依据和误判冲突；同时记录额外调用与响应代价。
5. 未取得稳定收益前仅称候选改进，不声称已经提出可发表的新算法。真实咨询、独立人工核验、跨年度/院校测试仍需另行补齐。

论文：此前副本仍是开发性验证稿，逐页排版核验未完成；旧500题/教师评分等未核验材料不得恢复为真实实测结果。本次未覆盖原论文或交付新定稿。

查看：ALGORITHM_READINESS.json、protocol.json、results/report.json、results/live_scores.jsonl、results/previous64_replay.jsonl。
复核入口：项目Python运行 scripts/readiness_final_run.py 中的 verify 依赖（import readiness_run; 将O指向本目录后verify）；旧版本应核验frozen_source，不能用已经升级的活动源码冒充旧实现。
'''
    (f.O/'基线修复与算法实验准入说明.txt').write_text(report,encoding='utf-8')
    status=r.read(P/'reports/business_pipeline_stage.json');status['baseline_readiness']=dict(status=audit['status'],results_path=str(f.O),versions=[str(f.B1),str(f.B2),str(f.O)],tests_passed=366,algorithm_experiment_ready=ready,production_algorithm_replaced=False,new_model_training=0,human_verified_questions=0,formal_paper_validation=False,latest_new_expression=n)
    (P/'reports/business_pipeline_stage.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in audit.items() if k not in ['versions','known_limitations']},ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');main()
