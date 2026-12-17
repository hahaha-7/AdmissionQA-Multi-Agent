"""Summarize saved results into a bounded, paper-usable contribution statement."""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT))
from verify_natural_binding import OUT,MODES,write,lines,sha,verify
NAMES=dict(strong_rule_global='强规则＋全局约束',greedy_same_heads='相同打分＋顺序解码',global_same_heads='相同打分＋全局解码',global_structured='结构化训练＋全局解码')

def main():
    verify();r=json.loads((OUT/'evaluation.json').read_text(encoding='utf-8'));audit=json.loads((OUT/'integrity_audit.json').read_text(encoding='utf-8'));p=json.loads((OUT/'protocol.json').read_text(encoding='utf-8'));calls=lines(OUT/'model_calls.jsonl')
    rows=lines(OUT/'predictions.jsonl');refs={x['id']:x for x in lines(OUT/'data/references.jsonl')};scores=r['per_question'];by_id={x['id']:x for x in r['upstream']};table=[]
    for m in MODES:
        s=r['summary']['test'][m];table.append(f"{NAMES[m]}：绑定完全正确{s['binding_exact']}/{s['n']}；证据与动作完整{s['business_complete']}/{s['n']}；误采信{s['wrong_adoptions']}次；过度/不当追问{s['overclarifications']}次；平均绑定{s['mean_binding_ms']:.2f}毫秒；原工具{s['mean_tool_ms']:.2f}毫秒。")
    diagnostics={}
    for split in ['development','test']:
        us=[x for x in r['upstream'] if x['split']==split];diagnostics[split]=dict(valid_common_frames=len(us),request_target_exact=sum(x['request_target_exact'] for x in us),all_reference_candidates_covered=sum(x['all_reference_candidates_covered'] for x in us),joint_reference_feasible=sum(x['joint_reference_feasible'] for x in us),
            clean_common_frame_subset={m:dict(n=sum(s['split']==split and s['id'] in by_id and by_id[s['id']]['joint_reference_feasible'] for s in scores if s['mode']==m),business_complete=sum(s['business_correct'] and s['split']==split and s['id'] in by_id and by_id[s['id']]['joint_reference_feasible'] for s in scores if s['mode']==m)) for m in MODES})
    actions={}
    for m in MODES:
        ss=[x for x in scores if x['mode']==m and x['split']=='test'];checks=[c for x in ss for c in x['checks']]
        actions[m]={a:dict(expected=sum(t['action']==a for ref in refs.values() if any(x['id']==ref['id'] for x in ss) for t in ref['tasks']),correct=sum(c.get('expected_action')==a and c['correct'] for c in checks)) for a in ['adopt','clarify','unresolved']}
    decision=dict(human_verified_questions=0,formal_independent_validation=False,originality_established=False,default_promoted=False,
        numerical_edge_vs_rule_on_this_AI_batch=r['summary']['test']['global_same_heads']['business_complete']>r['summary']['test']['strong_rule_global']['business_complete'],
        algorithm_superiority_established=False,
        design='Global feasible assignment with literal field provenance and native fallback. Standard structured prediction primitives; not a claim of a new general learning algorithm.',upstream_diagnostics=diagnostics,action_checks=actions,
        paired_vs_rule=r['paired_vs_strong_rule'],seed_binding_changes=r['seed_binding_changes'],status='all_five_work_items_completed_with_evidence_limits')
    write(OUT/'contribution_decision.json',decision)
    software=dict(native_tests=145,historical_tests=242,condition_graph_tests=8,total_passed=395,commands=[r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests',r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s experiments\scope_binding_v1\tests',r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s reports\condition_graph_v1\tests'],source='Successful command output captured by this chat before result evaluation. No API used by these tests.')
    write(OUT/'software_checks.json',software)
    report=f'''五项工作完成记录（2026-12-10）

1. D盘迁移与可选接入
原44个候选模块文件已逐文件核对SHA256后迁至 D:\\PythonProjects\\zhongbei\\reports\\condition_graph_v1。原experiments目标目录存在ACL写入限制，因此使用D盘可写reports目录；未变更目录权限。旧C盘副本与旧结果全部保留。
新增入口 scripts/consult_with_binding.py 和 src/optional_binding_graph.py，默认native返回原app。global_same_heads等显式开关才调用候选模块，超能力范围回退原工作流。没有修改原src/graph.py、SQL、检索与冲突裁决代码。
命令：.venv\\Scripts\\python.exe -B scripts\\consult_with_binding.py --binding-mode global_same_heads --question "想知道2024年安徽历史类英语最低分。" --trace

2. 新表达题与冻结
共48题，6类：直接/并列、共享、改口/背景、回指/后置、异构、缺失/范围安全。12道开发题、36道锁定表达测试题。均为AI拟写并据官方快照关联临时参考，不是真实咨询、人工独立标注或正式投稿数据。仅表达变体分开，证据口径重复；不宣称证据独立。已检查与协议记录的旧输入文件无逐字相同题。没有使用这些题重新训练或测试集调参。
protocol.json、data/和frozen_source/保存调用前协议、输入、临时参考与源码。旧6个模型保持原权重；3个初始化种子是小型凸模型的训练重复，不代表跨模型稳健性。

3. 统一真实上游
实际请求模型{p['model']['requested_model']}，temperature={p['model']['temperature']}、max_tokens={p['model']['max_tokens']}、max_retries={p['model']['max_retries']}；每题最多一次字面/结构纠正；超能力时共用一次原规划回退，最多两次原规划调用；总预算192。本轮实际{len(calls)}次请求，完成{r['status']['completed']}/48，失败状态见run_status.json；没有429重试循环。
四种方法逐题读取同一个真实模型抽取结果，未传入标准任务或标准依赖。任务漏抽、候选漏召回、错误依赖保留。超能力/验证失败的{r['fallback_count']}题使用一次共享原生规划和执行，四种方法同样计分。此回退会缩小方法差异，故同时报告有效抽取子集，不能将子集成绩冒充总体。

4. 统一对照与保护检查
方法固定强规则全局、相同独立权重顺序/全局解码、结构化权重全局解码。候选、字面验证、只读SQL、文本检索、范围核验、冲突裁决和确定性合成器相同。单独改变解码或已冻结训练方式；不重训。
锁定36题主结果：
'''+ '\n'.join(table)+f'''
指标是任务目标与有效范围的多重集合精确匹配、所需证据ID和系统动作一致性，不是教师盲审回答正确率。数值碰巧相同但专业或来源错也计错；全部拒答不能通过可回答任务。误采信/不当追问按任务计；“误采信”表示该采信未通过参考任务条件/来源/动作核验，不等于事实数值本身错误。耗时区分公共上游、绑定和原工具，不宣称完整大模型生成时延；公共上游只请求一次，四种方法共享。
详细逐题、逐类、上游候选/可行性与种子差异见evaluation.json、contribution_decision.json。对照胜负见paired_vs_strong_rule，不由小样本作统计显著性判断。
本轮395项软件检查全部通过；原冲突回归{audit['conflict_regression_correct']}/{audit['conflict_regression_total']}；44个迁移文件、68个保护历史文件、冻结基线及数据库哈希不变。冲突回归不属于新增算法提升。

5. 贡献定位与论文回写材料
本轮完成了将模板候选绑定扩展到真实模型抽取的可选集成，以及共享抽取错误下的公平对照。学习配置仅比强规则多1题，顺序、全局和结构化训练结果完全相同。这1题NQ021来自如何处理不完整的显式组引用与继承约束：强规则把组引用作为硬域限制，学习配置将引用作为打分特征，因此不能归因于全局解码或结构化训练。没有证明新的全局算法收益、学习优越性或发表原创性。
可主张“面向复合招生咨询的条件一致性约束与字段溯源机制”，强调显式覆盖、部分继承、后置约束和超能力回退。使用的是已有全局约束/结构化预测思想，不能将标准似然或枚举称为数学原理首创。
任务处理：新增机制绑定目标与适用条件，指标为任务-范围精确匹配及上游目标抽取诊断。
异构协同：同一范围送入SQL与文本工具，指标为真实证据与动作完整性；未新增检索排序算法，未据本轮数据声称Recall/MRR提高。
冲突处理：范围绑定为原裁决提供条件，但冲突规则未改变；64例只证明回归保持，不能声称新冲突算法增益。
默认流程保持native；候选保留为实验模块。AI临时参考不能冒充人工标注。正式投稿还需实际人工独立核验、独立真实问题，以及针对新增机制的更大对照；本轮五项工程和预实验已完成，正式论文证据限制如实保留。
'''
    (OUT/'五项工作与验证说明.txt').write_text(report,encoding='utf-8')
    s=r['summary']['test'];paper=f'''可用于论文的方法与实验草稿（须保留AI预实验属性）

方法：本文在任务拆解与异构知识访问之间设置条件一致性约束层。对第i个任务生成候选范围集合C_i；候选仅来自模型抽取且经原文字面核验的条件组、本地覆盖字段和明确继承关系。设z_i为任务候选，采用既有线性打分s_i(z_i)=w^T phi_i(z_i)，在由共享字段相等、显式覆盖豁免及部分继承构成的可行域F中求解argmax_{{z in F}} sum_i s_i(z_i)。全部比较配置共享模型抽取与候选集；该层不补造缺失条件。明确的后置条件允许约束先出现的任务。候选组合超过100000或额外范围维度超出能力时，返回原流程。采用字面跨度和父任务链记录字段来源，并将有效条件传递给不变的只读SQL、文本检索及证据核验节点。

训练说明：候选评分沿用先前AI模板训练集冻结的独立或结构化似然权重，本轮自然表达数据不参与训练。该方法采用现有结构化预测技术，贡献定位于招生咨询的范围一致性建模与可追溯集成，不声称标准目标函数或枚举求解首创。

实验：在官方知识快照基础上由AI拟写48道自然表达探针，其中12道为开发样例，36道为冻结表达测试。它们不来自真实咨询记录，参考标签未经独立人工核验；开发与测试只按表达变体分开，使用的证据口径可重复。各方法共用一次{p['model']['requested_model']}实际抽取，未输入标准依赖关系，并使用相同查询、检索和裁决服务。超能力回退与上游错误计入总分母。主指标为任务—范围精确匹配与证据—动作完整性，而非人工评定回答正确率。

结果：强规则全局、顺序解码、相同打分全局解码、结构化训练全局解码的证据与动作完整题数分别为{s[MODES[0]]['business_complete']}、{s[MODES[1]]['business_complete']}、{s[MODES[2]]['business_complete']}、{s[MODES[3]]['business_complete']}（分母均36）。逐题误采信、过度追问和上游候选失败均保留。原64例冲突测试保持64例正确，属于未改动裁决器的回归验证。本批规模较小且标签来源为AI，结果只支持受控预实验结论，不足以证明真实咨询泛化效果、算法原创性或冲突处理独立增益。
'''
    (OUT/'论文方法与实验可用草稿.txt').write_text(paper,encoding='utf-8')
    stage=ROOT/'reports/business_pipeline_stage.json';data=json.loads(stage.read_text(encoding='utf-8'));data['natural_binding_cycle_20261210']=dict(status=decision['status'],report=str(OUT),module=str(ROOT/'reports/condition_graph_v1'),completed_work_items=[1,2,3,4,5],software_tests=395,live_questions=48,live_requests=len(calls),formal_validation=False,default_promoted=False);stage.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    c=Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/algorithm_candidate_STATUS.json");old=json.loads(c.read_text(encoding='utf-8'));old.update(destination=str(ROOT/'reports/condition_graph_v1'),migration='completed_44_files_SHA256_verified',current_cycle_report=str(OUT),optional_entry=str(ROOT/'scripts/consult_with_binding.py'),tests=395,default_promoted=False);c.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
    files=[f for f in OUT.rglob('*') if f.is_file() and f.name!='delivery_hashes.json'];write(OUT/'delivery_hashes.json',{str(f.relative_to(OUT)):sha(f) for f in files})
    print(json.dumps(dict(report=str(OUT/'五项工作与验证说明.txt'),diagnostics=diagnostics,decision={k:v for k,v in decision.items() if k not in ['upstream_diagnostics','action_checks']}),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
