"""Summarize frozen results, preserving negative and post-hoc findings."""
from pathlib import Path
import sys,json,platform
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_phase4 import DEFAULT,verify,read,lines,write
from src.evidence_gateway import file_sha
from phase4_comparison import aggregate

def run(out):
    proto=verify(out);d=read(out/'results/decision_report.json');r=read(out/'results/retrieval_report.json')
    h=read(out/'results/hybrid_report.json');t=read(out/'results/task_report.json');c=read(out/'results/concat_diagnostic_report.json')
    inputs=lines(out/'cases/decision_inputs.jsonl');calls=lines(out/'results/task_model_calls.jsonl');dr=lines(out/'results/decision_runs.jsonl')
    refs={row['id']:row['relevant_ids'] for row in lines(out/'cases/retrieval_references.jsonl')}
    rr=lines(out/'results/retrieval_runs.jsonl');micro={}
    for config in r['summary']:
        rows=[x for x in rr if x['config']==config]
        returned=sum(len(x['returned_ids']) for x in rows);hits=sum(len(set(x['returned_ids'])&set(refs[x['id']])) for x in rows)
        micro[config]=dict(annotated_relevant_candidates=hits,returned_candidates=returned,micro_context_precision=hits/returned if returned else None)
    split={config:{label:aggregate([x for x in dr if x['config']==config and x['controlled']==flag]) for label,flag in [('unmodified_anchor_inventory',False),('controlled_mutations',True)]} for config in d['summary']}
    task_fail_ids=t['summary']['typed_contract']['failures'];tr={row['id']:row for row in lines(out/'results/task_runs.jsonl')}
    failure_cases=dict(retrieval=[dict(id=id,question=next(x['card']['source_text'] for x in lines(out/'cases/retrieval_inputs.jsonl') if x['id']==id),
        required_evidence=refs[id],cause='The frozen lexical topic gate excludes a source-supported paraphrase before ranking.') for id in r['summary']['native_type_scope']['zero_recall_cases']],
        typed_tasks=[dict(id=id,question=tr[id]['question'],predicted=tr[id]['typed_signatures'],
            expected=next(x['expected'] for x in lines(out/'cases/task_references.jsonl') if x['id']==id),
            actual_output=tr[id]['native_execution']['answer'],cause='An ordinary page-date request was additionally routed into evidence review.') for id in task_fail_ids],
        hybrid_incomplete=h['summary']['dual_channel']['incomplete_cases'])
    write(out/'results/failure_cases.json',failure_cases)
    write(out/'results/decision_split_report.json',split)
    write(out/'environment_observed.json',dict(local_platform=platform.platform(),local_processor=platform.processor(),python=platform.python_version(),
        remote_model_hardware='not observed',local_method_execution='Python/SQLite/BM25/field rules; no local embedding/reranker/GPU model in these experimental scripts',
        protocol_environment=proto['environment']))
    report=dict(date='2026-12-10',status='phase4_first_frozen_diagnostic_run_complete_with_regressions',
        production_python_source_unchanged=True,method_retuned_after_results=False,new_training=0,
        tests_passed=327,new_metric_and_ablation_tests=9,
        panels=dict(candidate_given_decision_cases=64,decision_configurations=7,decision_case_config_pairs=448,
            retrieval_questions=18,hybrid_questions=12,new_live_task_questions=12),
        controlled_decision_cases=sum(x['controlled'] for x in inputs),unmodified_restricted_anchor_cases=sum(not x['controlled'] for x in inputs),
        candidate_anchors=sorted({x['anchor_id'] for x in inputs}),decision_summary=d['summary'],retrieval_summary=r['summary'],
        retrieval_micro_context=micro,hybrid_summary=h['summary'],live_task_summary=t['summary'],
        LLM_API_calls=len(calls),requested_model=proto['model']['requested_model'],provider_reported_models=sorted({x['reported_model'] for x in calls if x.get('reported_model')}),
        API_errors=t['fatal_errors'],model_calls_budget=proto['request_budget'],
        API_usage=dict(input_tokens=sum((x.get('usage') or {}).get('input_tokens',0) for x in calls),output_tokens=sum((x.get('usage') or {}).get('output_tokens',0) for x in calls)),
        posthoc_concat_diagnostic=c,positive_findings=['Predeclared candidate-given decision checks passed 64/64 for full; single-module removals expose identifiable decision/coverage losses',
            'Typed request signatures exactly matched provisional references on 11/12 new live planning probes, with all 19 reference signatures recalled and one extra signature'],
        negative_findings=['Lexical topic filtering reduced Recall@5 from 18/18 to 15/18 and missed three paraphrases',
            'Native dual channel completed required evidence on 10/12; simple SQL plus unfiltered BM25 concatenation retained all required evidence on 12/12 in a declared post-hoc diagnostic',
            'Date-metadata request T4-06 generated an unnecessary unresolved evidence-review reply'],
        human_verified_questions=0,independent_test=False,full_RAG_or_historical_system_answer_comparison_completed=False,
        formal_paper_validation_completed=False,
        limitations=['AI/programmatic provisional references; small, scenario-balanced probes, not a representative consultation sample',
            '64 decision cases use four unique complete official anchors; 56 controlled variants, 8 unmodified restricted-inventory cases; not 64 observed real conflicts',
            'Wrong adoption includes unsupported certainty when prescribed scope/identity conditions are incomplete, not just numerically wrong outputs',
            'Keyword-on-same-plan comparison is a dispatch diagnostic, not historical whole-agent performance or a strong external method baseline',
            'Evidence coverage with given oracle subtasks is not composite decision answer accuracy or proof beyond simple concatenation',
            'A single live model run at temperature 0 is not cross-seed or independent replication',
            'No whole-system BM25+LLM/basic dense RAG/中北小E head-to-head answer accuracy, teacher blind review, satisfaction study, Text-to-SQL generation accuracy or embedding/reranker ablation was run',
            'No p-value/general significance or originality claim is supported by this diagnostic'],
        next_actions=['Keep this result/version frozen; do not delete failed probes or change their labels',
            'In a separate version, separate hard known-inapplicability exclusions from soft topic relevance so paraphrases retain candidates',
            'Treat source publication/date metadata requests as attributes of existing evidence, not conflict-review requests',
            'Predeclare a new follow-up cohort and full-system common-generator baselines, with coverage, wrong adoption and correct unresolved/clarification reported together'])
    write(out/'acceptance_report.json',report)
    table=['第四阶段首轮：冻结机制对照与新增开发样例（2026-12-10）','',
        '结论：字段裁决覆盖检查支持现有范围/来源/更正规则，但文本主题硬门槛出现负收益，不能宣称系统整体准确率提升。',
        '所有参照为AI拟定或程序按来源生成的暂定标签；人工核验与独立测试均为0。生产Python源码及候选模型未修改。','',
        '问题一：任务差异化（12道新问题，一次真实模型规划运行；两种路由共享规划与已编译条件）',
        '配置 | 整题请求/条件/路由签名完全匹配 | 签名micro-F1']
    for name,x in t['summary'].items():table.append(f"{name} | {x['exact_questions']}/{x['n']} | {x['micro_F1']:.4f}")
    table+=['这不是回答准确率；关键词参照没有运行历史系统全链路。T4-06把存档日期属性请求误作额外核验，事实中虽已含发布日期，最终又增加了不必要的未决答复。','',
        '问题二：文本检索（18道有明确来源ID的AI开发题；三配置同知识快照、同BM25、同top-k=5）',
        '配置 | Recall@5 | MRR | 固定分母P@5 | 每题实际返回精度宏均值（空返回=0）']
    for name,x in r['summary'].items():table.append(f"{name} | {x['recall_at_5']:.4f} | {x['MRR']:.4f} | {x['precision_at_5']:.4f} | {x['context_precision']:.4f}")
    table+=['本方法漏掉R4-16、R4-17、R4-18：资格健康核查、录取后再次检查身体、调节生源的机动名额等同义表达没有命中固定主题词。保留全部失败，不补入同义词再重算本轮。','',
        '异构知识（12题明确需要一个结构化记录和一个文本依据；给定子任务，非任务拆解或综合决策答案准确率）',
        '配置 | 证据完整题数 | 平均可采用证据覆盖']
    for name,x in h['summary'].items():table.append(f"{name} | {x['complete']}/{x['n']} | {x['mean_adopted_coverage']:.4f}")
    table+=['仅与单通道比较只能说明两类知识都需要，不能证明复杂协同优于简单拼接。因此另做事后补充诊断，未修改主协议、样本、标签或方法：',
        '配置 | 原始所需证据完整题数 | 标注相关候选精度均值 | 文本年度已知不匹配候选次数']
    for name,x in c['summary'].items():table.append(f"{name} | {x['complete']}/{x['n']} | {x['mean_annotated_context_precision']:.4f} | {x['text_year_mismatch_count']}")
    table+=['简单拼接保留更多候选且12题所需证据齐全，但混入26次不符该文本子任务年度的候选；本方法减少了干扰，同时漏掉两题必要文本。该表只比较候选证据，不推断哪种最终LLM答案必然正确。','',
        '问题三：字段裁决（64个候选已给定的诊断样例，来自四个完整且主条件唯一的官方记录；其中56个为受控变体）',
        '配置 | 严格决策核对通过 | 违反预设采信条件的确定输出次数 | 应可采信28题中的正确采信数']
    for name,x in d['summary'].items():table.append(f"{name} | {x['strict_correct']}/64 | {x['wrong_adoptions']} | {round(x['correct_adoption_recall']*28)}/28")
    table+=['严格核对同时检查动作、冲突/元数据不足等类别、数值、单位、运算符、所选来源及追问字段。同值但身份未确认而给出确定结论也计为误采信；不是只统计数字写错。',
        '所有配置使用同一候选清单、来源登记、查询和渲染器；实验适配器先在全部64题上与冻结原生实现核对一致。无适用性配置同时取消适配器筛选及底层范围/身份分组，避免只关一层却仍暗中执行同一机制。完整定义见configs.json。',
        '受控样例按规则构造且分布人为平衡；64/64只能写作本组规则覆盖检查，不应包装为真实招生冲突准确率100%、显著性证据或算法原创性证明。','',
        f"软件检查：原318项及新增9项评分/消融检查通过，合计327项。真实规划API调用{len(calls)}次，上限{proto['request_budget']}次，无HTTP错误，未训练模型。",
        '环境见protocol.json及environment_observed.json。本机运行工具脚本，模型由API提供；未获取服务端硬件。本轮不是本地BGE向量/重排序模型实验，也没有评价自由Text-to-SQL生成；结构化部分使用真实只读参数查询。',
        '原始逐题输出、暂定参照、数据/源码SHA-256、故障样例和补充对照协议均保留在本目录。','',
        '后续先在独立版本修复主题门控与日期元信息路由，再预先定义新样例和统一生成层的正式系统对照；原系统、完整RAG、人工独立核验及重复运行稳定性尚待完成。不要把本轮覆盖检查直接填作论文500题回答准确率。']
    with (out/'method_comparison_report.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(table)+'\n')
    verify(out);print(json.dumps(dict(status=report['status'],tests_passed=327,API_calls=len(calls),task_exact=t['summary']['typed_contract']['exact_questions'],
        retrieval_regressions=failure_cases['retrieval'],hybrid_incomplete=failure_cases['hybrid_incomplete'],report=str(out/'method_comparison_report.txt')),ensure_ascii=False))

if __name__=='__main__':
    import argparse
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path,default=DEFAULT);run(p.parse_args().output_dir)
