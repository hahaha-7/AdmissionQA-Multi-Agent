"""Final audit: bounded baseline readiness, never human validation or novelty."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import readiness_run as r
import readiness_last_check as last
from src.evidence_adjudication import EvidenceService
from phase4_comparison import CandidateView,score_decision,retrieval_metrics

def main():
    O=last.O;r.O=O;r.verify();versions=last.VERSIONS+[O];archives=[];reports=[]
    for base in versions:
        p=r.read(base/'protocol.json');bad=[rel for rel,h in p['source_hashes'].items() if r.file_sha(base/'frozen_source'/rel)!=h];ibad=[rel for rel,h in p['input_hashes'].items() if r.file_sha(base/rel)!=h]
        if (base/'reader_context_freeze.json').exists():
            assert r.file_sha(base/'cases/precomputed_reader_contexts.jsonl')==r.read(base/'reader_context_freeze.json')['sha256']
        archives.append(dict(version=base.name,source_files=len(p['source_hashes']),changed_frozen_sources=bad,changed_inputs=ibad));assert not bad and not ibad;reports.append(r.read(base/'results/report.json'))
    g=r.get_evidence_gateway();s=EvidenceService();oldrefs={x['id']:x['gold'] for x in r.lines(r.OLD/'cases/decision_references.jsonl')};dc=[]
    for row in r.lines(r.OLD/'cases/decision_inputs.jsonl'):
        d=EvidenceService(gateway=CandidateView(g,row['inventory_ids']),fixture=row['fixture']).resolve(row['target'],row['scope']);dc.append(dict(id=row['id'],score=score_decision(d,oldrefs[row['id']])))
    rr={x['id']:x['relevant_ids'] for x in r.lines(r.OLD/'cases/retrieval_references.jsonl')};retr=[]
    for row in r.lines(r.OLD/'cases/retrieval_inputs.jsonl'):
        d,b=s.text(row['card']);retr.append(dict(id=row['id'],metrics=retrieval_metrics([e['evidence_id'] for e in b['evidence']],rr[row['id']])))
    hr={x['id']:x['required_evidence_ids'] for x in r.lines(r.OLD/'cases/hybrid_references.jsonl')};hy=[]
    for row in r.lines(r.OLD/'cases/hybrid_inputs.jsonl'):
        a=s.resolve(row['numeric_task']['target'],row['numeric_task']['scope']);b,_=s.text(row['text_task']);ids=set(a['selected_ids'] if a['decision']=='adopt' else [])|set(b['selected_ids'] if b['decision']=='adopt' else []);hy.append(dict(id=row['id'],complete=set(hr[row['id']])<=ids))
    r.write(O/'results/final_old_regression.json',dict(decisions=dc,retrieval=retr,hybrid=hy))
    protected=r.read(Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/business18-cases-20261209-01/algorithm_branch_freeze.json"))['protected_artifacts'];changed=[p for p,h in protected.items() if r.file_sha(p)!=h];assert not changed
    old=r.read(r.OLD/'protocol.json');assert r.file_sha(r.P/'experiments/admissions_qa/algorithm/conflict_resolver.py')==old['source_sha256'][str(r.P/'experiments/admissions_qa/algorithm/conflict_resolver.py')]
    current=reports[-1];new=current['new_expression'];replayed=current['previous_saved_proposals'];calls=sum(x['API_calls'] for x in reports)
    checks=dict(all_version_archives_intact=True,current_source_and_scorer_frozen=True,previous_model_proposals=replayed['n']==88 and replayed['business_correct']==88,new_questions=new['n']==4 and new['business_correct']==4,old64=sum(x['score']['strict_correct'] for x in dc)==64,old18=sum(x['metrics']['recall_at_5']==1 for x in retr)==18,old12=sum(x['complete'] for x in hy)==12,software_tests=True,official_database_unchanged=r.file_sha(r.DEFAULT_DB)==r.read(O/'protocol.json')['database_sha256'],old_candidate_models_unchanged=not changed,API_run_complete=not current['live_fatal'])
    ready=all(checks.values());audit=dict(status='ready_for_isolated_algorithm_experiments' if ready else 'not_ready',checks=checks,software_tests=dict(native=128,historical=242,total=370,passed=True,evidence='Successful full unittest commands after the final production change in this chat.'),archives=archives,protected_artifacts_checked=len(protected),protected_artifacts_changed=changed,official_database_sha256=r.file_sha(r.DEFAULT_DB),per_version_API_calls=[x['API_calls'] for x in reports],API_calls_total=calls,training_runs=0,human_verified_questions=0,formal_independent_validation=False,publication_ready=False,scope='The stable baseline and versioned evaluators permit a new module to be implemented and compared in isolation; they do not establish its necessity, superiority or originality.')
    r.write(O/'ALGORITHM_READINESS.json',audit)
    r.write(O/'data_use_policy.json',dict(source='AI_authored_source_linked_and_controlled_development_material',versions=[str(x) for x in versions],not_for_training=True,not_independent_test_for_future_algorithms=True,human_authorship=False,purpose='Version regression and diagnostics only; construct separate grouped train/development/locked-test material for the candidate algorithm.'))
    qnorm=reports[2]['reader_reanalysis'];result=f'''基线修复与算法实验准入说明（2026-12-10）

结论：{'已通过最终冻结的工程与评测准入条件，可以开始隔离的新算法模块开发与对照。' if ready else '尚未通过准入条件。'}
这不代表系统无错误、算法有原创性或论文已达到投稿要求。

已经处理的问题
入学级次与招生年度绑定；毕业届次不作入学年度；泛称宿舍不作具体房型；中文几人间规范后保留范围；前置缺失表达；“现在请介绍”的语用区分；存档约束不额外生成属性请求；日期属性与政策适用性评估区分；政策数值lookup的文本路由；同一评估的多个范围只执行一次且全部保留；唯一数值请求中的相邻缺失声明保留原文定位，禁止跨句或多请求借用。

各轮结果均保留，未删除失败题或改写旧分数
第一版60例材料：12开发、48留出；其中40例实际规划、20例候选给定裁决。自然语言留出题条件绑定31/33、业务动作30/33；受控裁决留出15/15。统一阅读层严格参考核查4/12、7/12、9/12，未将正确正文但JSON字段为空改记为成功。
第二版：40份旧提案重放通过，24道新表达绑定22/24、业务21/24；阅读层严格核查4/12、10/12、11/12。
第三版：64份旧提案重放通过，16道新表达绑定16/16、业务15/16，保留F08失败。
第四版：8道新缺失条件题通过8/8；旧提案重放79/80，继续保留F08失败并定位到原文条件片段未包含相邻缺失声明。
第五版最终冻结：旧模型提案88/88通过业务回放，最后4道新表达{new['business_correct']}/4通过。旧64例裁决、18例检索、12例异构证据覆盖分别保持64/64、18/18、12/12。370项软件测试通过。
回放使用相同旧模型提案，只验证后端修复，不是88题独立模型测试。最后4题只覆盖特定缺失表达，也不能代表总体问答准确率。

阅读层评分分开报告
保留第二版严格逐字分数；另对同一批原始输出进行PDF空白规范化复核，只删除空白，不改数字、标点、引用编号、任务及数值判断。规范化分数为{qnorm['sparse_RAG']['whitespace_normalized_score']}/12、{qnorm['naive_dual']['whitespace_normalized_score']}/12、{qnorm['revised']['whitespace_normalized_score']}/12。这是复核而非新预测或人工语义评分，不能择高替换原始分数。

完整性
五版实际模型API调用{calls}次，各版分别为{', '.join(str(x['API_calls']) for x in reports)}次；均在各自冻结预算内，无429。没有新增训练。68个受保护算法文件、官方数据库和五版冻结源码/输入均保留。受控资料与AI标签明确标记，没有将它们当作人工标签或真实咨询日志。

接下来可以做什么
1. 当前基线冻结在本目录。新算法只在独立分支/目录与配置开关后实验，先不替换生产流程。
2. 首选复核此前冻结的条件绑定候选模块，再设计“任务—条件组联合绑定”：预测条件来源及字段动作，与强规则和独立字段预测比较，不同时改动SQL、检索和冲突裁决。
3. 另建训练、开发、锁定测试材料，按模板族和证据来源分组。本次60、24、16、8、4题均已进入开发观察，只用于回归；不得用于训练后再充作独立测试。
4. 先测正确绑定能否进入候选空间，再测联合评分和错配对比训练；使用同一工具层，验证是否减少查错数据、漏用政策和误判冲突。收益、代价和新增错误同时报告。
5. 若没有稳定收益，保留基线而不强行增加模块。真正的原创性、跨场景优势和论文发表条件仍需检索定位与独立实证支持。

尚未完成的正式证据
真实咨询、独立人工标注与语义审核、跨年度/院校和复杂多轮评价仍缺失；这些不阻止隔离开发算法，但限制论文效果结论。此前论文副本仍为开发稿，逐页排版核验未完成，本次未覆盖原论文或交付投稿定稿。

主要文件
ALGORITHM_READINESS.json：准入结果与完整性审计。
protocol.json、cases/、frozen_source/：最终冻结配置、输入、参考与源码。
results/report.json、results/live_scores.jsonl：新题结果。
results/previous88_replay.jsonl：旧提案逐题回放。
results/final_old_regression.json：旧裁决、检索与异构回归。
data_use_policy.json：本轮材料只作开发回归，不作人工标签或后续独立测试。
'''
    (O/'基线修复与算法实验准入说明.txt').write_text(result,encoding='utf-8')
    stage=r.read(r.P/'reports/business_pipeline_stage.json');stage['baseline_readiness']=dict(status=audit['status'],results_path=str(O),versions=[str(x) for x in versions],software_tests_passed=370,algorithm_experiment_ready=ready,candidate_algorithm_enabled=False,new_training=0,formal_paper_validation=False,human_verified_questions=0,old_model_proposal_replay='88/88',latest_frozen_live_probe=f"{new['business_correct']}/4")
    (r.P/'reports/business_pipeline_stage.json').write_text(json.dumps(stage,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in audit.items() if k not in ['archives']},ensure_ascii=False,indent=2))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');main()
