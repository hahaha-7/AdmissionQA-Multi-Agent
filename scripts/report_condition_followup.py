"""Read-only result synthesis, old-plan replay, and evidence-limited paper paragraphs."""
from pathlib import Path
import sys,json,contextlib,io
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_condition_followup as run

def replay_old():
    from unittest.mock import patch
    from src.evidence_adjudication import EvidenceService
    from reports.scope_invariance_v2 import ScopeInvariantEvidenceService
    from verify_phase4_tasks import execute_native
    from reports.condition_fragments_v1.data import build
    from phase4_comparison import signature
    questions={q['id']:q['question'] for q in build()[0]};jobs=[]
    earlier={r['id']:r for r in run.lines(ROOT/'reports/fragment_repairs_20261211_03/predictions.jsonl')}
    for r in run.lines(ROOT/'reports/fragment_occurrence_replay_20261211_01/predictions.jsonl'):
        source='occurrence_replay'
        if 'result' not in r:
            r=earlier[r['id']];source='earlier_v3_available_plan'
        jobs.append(dict(id=r['id'],state=r['result']['state'],question=questions[r['id']],cohort='old48_saved_plans',saved_plan_source=source))
    qs={q['id']:q['question'] for q in run.lines(run.OLD/'inputs.jsonl')}
    for r in run.lines(run.OLD/'predictions.jsonl'):jobs.append(dict(id=r['id'],state=r['mechanisms']['proposed']['state'],question=qs[r['id']],cohort='old24_saved_plans'))
    services={'original':EvidenceService(),'invariance_v2':ScopeInvariantEvidenceService()};rows=[]
    for job in jobs:
        outcomes={}
        for name,service in services.items():
            with contextlib.ExitStack() as stack,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                for module in ['synthesizer','rag_expert','evidence_review']:stack.enter_context(patch('src.nodes.'+module+'.get_evidence_service',return_value=service))
                execution=execute_native(job['state'],job['question'])
            outcomes[name]=[signature(d) for d in execution['decisions']]
        rows.append(dict(id=job['id'],cohort=job['cohort'],saved_plan_source=job.get('saved_plan_source','unified_comparison'),same_decisions=outcomes['original']==outcomes['invariance_v2'],decisions=outcomes))
    run.jl(run.OUT/'old72_replay.jsonl',rows)
    run.write(run.OUT/'old72_replay_report.json',dict(n=72,same_decisions=sum(r['same_decisions'] for r in rows),changed_ids=[r['id'] for r in rows if not r['same_decisions']],reused_saved_plans=True,earlier_plan_used_for=['FC047'],no_new_model_calls=True,not_new_generalization_test=True))
    print('old-plan replay:',sum(r['same_decisions'] for r in rows),'/72 identical decisions')

def report():
    run.verify();dev=run.read(run.OUT/'development_live/evaluation.json');fresh=run.read(run.OUT/'frozen_expression_check_live/evaluation.json');conf=run.read(run.OUT/'conflict_report.json');replay=run.read(run.OUT/'old72_replay_report.json')
    labels={'whole_group':'单片段选择且不传播','independent_fields':'字段局部读取且不传播','strong_rule':'完整强规则','proposed':'条件来源传播','no_composition':'去片段组合','no_field_uncertainty':'去字段级保留','no_propagation':'去跨任务传播'}
    def table(result):
        return '\n'.join(f"{labels[m]}：任务与条件完整 {s['exact']}/{s['n']}，原生证据/动作完整 {s['tool_evidence_action_complete']}/{s['n']}，不当采信 {s['wrong_adoptions']} 项，不当追问 {s['overclarifications']} 项。" for m,s in result['summary'].items())
    calls=[c for p in run.OUT.glob('*_live/model_calls.jsonl') for c in run.lines(p)]
    failures=[]
    for split,data in [('development',dev),('frozen_expression_check',fresh)]:
        predictions={r['id']:r for r in run.lines(run.OUT/(split+'_live/predictions.jsonl'))}
        questions={r['id']:r for r in run.lines(run.OUT/(split+'_inputs.jsonl'))}
        for s in data['per_question']:
            if s['mode']=='proposed' and (not s['binding']['exact'] or not s['business']['business_correct']):
                p=predictions[s['id']];failures.append(dict(split=split,id=s['id'],question=questions[s['id']]['question'],family=s['family'],binding=s['binding'],business=s['business'],prediction=p['modes']['proposed']['prediction'],fallback=p['fallback']))
    run.jl(run.OUT/'remaining_failures.jsonl',failures)
    identical=[]
    for split in ['development','frozen_expression_check']:
        for r in run.lines(run.OUT/(split+'_live/predictions.jsonl')):
            a=r['modes']['strong_rule']['prediction'];b=r['modes']['proposed']['prediction']
            def sig(p):return sorted(run.task_signature(t) for t in p['tasks'] if t['role']=='requested') if p else ['common_native_fallback']
            identical.append(sig(a)==sig(b))
    summary=dict(calls=len(calls),successful_calls=sum(c.get('success',False) for c in calls),development=dev['summary'],frozen_expressions=fresh['summary'],conflict=conf['summary'],old_plan_replay=replay,shared_strong_proposed_binding_same=sum(identical),n_live=48,new_training=0,new_actual_human_reviewers=0,AI_provisional_references=True,final_reader_semantic_accuracy=False)
    run.write(run.OUT/'summary.json',summary)
    text=f'''条件机制后续验证（2026-12-11）

本轮工作
新增显式启用的 scope_invariance_v2 裁决器，原系统、原裁决器、此前36题报告及数据库均未改写。规则只覆盖完整可信原记录与省份未知候选的精确数值一致情形，未知候选不作为采用依据、不被当作已知不适用。其他身份、数值、单位、状态或更正关系不满足时仍按原流程处理。
原12例裁决回归：旧版{conf['summary']['original']['regression_correct']}/12，新版{conf['summary']['invariance_v2']['regression_correct']}/12。42个边界变体：旧版{conf['summary']['original']['boundary_correct']}/42，新版{conf['summary']['invariance_v2']['boundary_correct']}/42；新版不当采信{conf['summary']['invariance_v2']['wrong_adoptions']}项。它们是围绕已知失败生成的受控回归与反例，不是独立测试增益。

开发题真实抽取与原生工具执行
{table(dev)}
模型抽取失败共同回退{dev['fallback_count']}题。给定AI参考关系图的结果单独保存在evaluation.json的oracle_graph_summary中，不代替真实模型表现。

冻结后的新表达检查
{table(fresh)}
共同回退{fresh['fallback_count']}题。两组共48题，8类表达各3题/组：分散条件、共享与覆盖、局部缺失、单选歧义、背景与否定、前向/串联共享、SQL与文本协同、禁止跨人借条件。方法、提示词、参考、题目和知识快照在模型预测前冻结，未依据新组错误修改方法或标签。真实模型请求{len(calls)}次。

研究结论
强规则与候选算法在{sum(identical)}/48道真实抽取图或共同回退中给出相同任务条件签名。两者本就求解相同的来源关系闭包，本轮仍不能证明候选算法优于完整强规则，也不能把标准闭包算法称为新的学习算法。
本轮补足“机制有用”与“方法原创”之间的区分：消融差异可说明组合、保留或传播对这些特定表达的作用，但与删去机制的弱配置相比有收益，不等于超过已有强方法。一次运行的亚毫秒绑定耗时也不足以证明稳定时延优势。
原48题与原24题的保存计划重新执行，共{replay['same_decisions']}/72题新旧裁决结果一致。这是工具/裁决回归，不是再次独立测试；FC028等旧标签待审问题不会因重放而变成人工确认结果。

评价边界
新增48题及其参考由AI拟写，无新增人工核验，不是真实咨询日志；两组仍来自同一知识快照，不主张跨来源泛化。评分核对实际请求、已知条件、缺失字段、证据与动作，没有增加最终LLM润色层的人工语义评分。wrong_adoptions指与参考不一致的采信，不能全部等同为事实捏造。字段局部读取配置使用已抽取的附件，不是训练得到的独立关系预测模型。

仍需处理
剩余错误详见remaining_failures.jsonl。当前新表达组此后只能用于回归。若进一步修复抽取或指代，应另立开发版本，再冻结新的评价材料；不能覆写本轮结果。论文暂以条件约束与证据裁决的系统方法为贡献，保留强规则持平和失败情况。
'''
    (run.OUT/'实验结果与后续结论.txt').write_text(text,encoding='utf-8')
    f=fresh['summary'];paper=f'''第二章问题与方法对应补充
针对复合招生咨询中条件分散、共享与覆盖混用的问题，本文将咨询表示为任务、条件片段及其显式关系，限制条件只能沿已识别关系组合与传播。各字段分别保留确定、缺失、歧义与冲突状态，将已知字段连同待确认字段传递给后续工具。
针对结构化录取/计划数据与政策、专业文本协同问题，任务契约明确指标、有效条件及执行通道，在相同官方知识快照上调用只读查询与文本检索。任务条件不自动等于证据有效期，专业介绍不默认继承查分年度。
针对证据差异与真正冲突，先检查查询范围和比较身份，再检查断言及来源。省份未知不视为省份不匹配。当存在完整可信原记录，且所有可能相关的省份未知候选在其他身份及精确数值断言上与其一致时，采用完整原记录回答数值，并保留未知候选及其不确定范围。该规则不扩展至不同值、不同单位、状态未核实或更正关系未明的情况。

第五章实验补充
本轮新增48道AI拟写问题及暂定参考，分24道开发题与24道冻结后新表达检查题，各覆盖8类表达。参考未经过新增独立人工核验，故不称为人工金标准测试集。真实模型抽取由各机制共享，保持知识快照、SQL与文本工具一致。模型预测前冻结方法和材料，单独报告给定参考关系图与真实模型抽取两层结果。
在24道新表达检查中，完整强规则、条件来源传播、去片段组合、去字段级保留和去跨任务传播的任务条件完整题数分别为{f['strong_rule']['exact']}、{f['proposed']['exact']}、{f['no_composition']['exact']}、{f['no_field_uncertainty']['exact']}和{f['no_propagation']['exact']}；对应证据与动作完整题数分别为{f['strong_rule']['tool_evidence_action_complete']}、{f['proposed']['tool_evidence_action_complete']}、{f['no_composition']['tool_evidence_action_complete']}、{f['no_field_uncertainty']['tool_evidence_action_complete']}和{f['no_propagation']['tool_evidence_action_complete']}。上述指标为自动一致性检查，不是独立人工最终答案正确率。
省份未知同值规则修复后，12道已知受控案例由9道正确处置增至12道；42个围绕规则边界构造的变体中正确处置{conf['summary']['invariance_v2']['boundary_correct']}道，不当采信{conf['summary']['invariance_v2']['wrong_adoptions']}项。这属于错误修复回归，不用于宣称未见真实冲突上的泛化提升。
完整强规则与候选算法仍无独立正确性差异。结果可支持特定条件处理机制及应用流程的作用，尚不足以证实算法原创性或对强规则的性能优势。全部失败与回退保留。
'''
    (run.OUT/'论文方法与实验补充稿.txt').write_text(paper,encoding='utf-8')
    run.verify();run.write(run.OUT/'delivery_hashes.json',{str(p.relative_to(run.OUT)):run.sha(p) for p in run.OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'})
    print(json.dumps({k:v for k,v in summary.items() if k not in ['development','frozen_expressions']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    if sys.argv[-1]=='replay':replay_old()
    else:report()
