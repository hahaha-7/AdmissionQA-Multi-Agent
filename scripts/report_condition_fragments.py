"""Evidence-bounded six-stage delivery. Old reports remain immutable."""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from verify_condition_fragments import OUT,PKG,MODES,read,lines,write,sha,verify
NAMES=dict(whole_group='整组选择',independent_fields='字段独立组合',strong_rule='完整强规则',proposed='字段状态传播',no_composition='去片段组合',no_field_uncertainty='去字段级保留',no_propagation='去跨任务传播')

def examples():
    from reports.condition_fragments_v1.schema import validate,FIELDS
    from reports.condition_fragments_v1.core import infer
    cases=[]
    def save(id,q,fragments,tasks,attachments,shares=(),unknowns=()):
        frame=dict(fragments=[dict(id=k,quote=quote,values=vals) for k,quote,vals in fragments],tasks=[dict(id=k,quote=quote,target=target,role='requested') for k,quote,target in tasks],attachments=[dict(id='a'+str(i),quote=q,task_id=tid,fragment_ids=fids,mode=mode) for i,(tid,fids,mode) in enumerate(attachments)],shares=[dict(id='s'+str(i),quote=q,source_task=source,target_task=dest,fields=fields) for i,(source,dest,fields) in enumerate(shares)],unknowns=[dict(id='u'+str(i),quote=quote,task_id=tid,fields=fields) for i,(tid,quote,fields) in enumerate(unknowns)])
        graph=validate(q,frame);cases.append(dict(id=id,source='AI_worked_example_supplied_graph_not_live_test',question=q,frame=frame,prediction=infer(graph)))
    save('W1','英语最低分和计划都要，2024年，安徽历史类。',[('m','英语',{'major':'英语'}),('y','2024年',{'year':'2024'}),('p','安徽历史类',{'province':'安徽','subject_track':'历史'})],[('t1','英语最低分','admission_min'),('t2','计划都要','planned_count')],[('t1',['m','y','p'],'assert'),('t2',['m','y','p'],'assert')])
    save('W2','查2025年历史类英语最低分，安徽还是江苏没定。',[('f','2025年历史类英语',dict(year='2025',subject_track='历史',major='英语')),('a','安徽',{'province':'安徽'}),('b','江苏',{'province':'江苏'})],[('t','查2025年历史类英语最低分','admission_min')],[('t',['f'],'assert'),('t',['a','b'],'alternative')],unknowns=[('t','安徽还是江苏没定',['province'])])
    save('W3','查2024年安徽历史类英语最低分，再查计划，年份改为2025年，其余相同。',[('old','2024年安徽历史类英语',dict(year='2024',province='安徽',subject_track='历史',major='英语')),('new','2025年',{'year':'2025'})],[('t1','查2024年安徽历史类英语最低分','admission_min'),('t2','再查计划，年份改为2025年，其余相同','planned_count')],[('t1',['old'],'assert'),('t2',['new'],'override')],shares=[('t1','t2',list(FIELDS))])
    save('W4','最低分沿用后项条件；计划问2026年安徽物理类计算机科学与技术。',[('f','2026年安徽物理类计算机科学与技术',dict(year='2026',province='安徽',subject_track='物理',major='计算机科学与技术'))],[('t1','最低分沿用后项条件','admission_min'),('t2','计划问2026年安徽物理类计算机科学与技术','planned_count')],[('t2',['f'],'assert')],shares=[('t2','t1',list(FIELDS))])
    assert cases[1]['prediction']['tasks'][0]['missing_fields']==['province']
    assert cases[2]['prediction']['tasks'][1]['scope']['year']=='2025'
    assert cases[3]['prediction']['tasks'][0]['scope']['year']=='2026'
    write(OUT/'worked_examples.json',cases)

def main():
    protocol=verify();r=read(OUT/'evaluation.json');old=read(OUT/'old48_regression.json');bridge=read(OUT/'conflict_bridge.json');calls=lines(OUT/'model_calls.jsonl');rows=lines(OUT/'predictions.jsonl');scores=r['per_question'];by_id={x['id']:x for x in rows};inputs={x['id']:x for x in lines(OUT/'data/inputs.jsonl')};refs={x['id']:x for x in lines(OUT/'data/references.jsonl')}
    test=r['summary']['test'];failure=[]
    for s in scores:
        if s['mode']!='proposed' or s['business_correct']:continue
        row=by_id[s['id']];item=row.get('modes',{}).get('proposed',{});failure.append(dict(id=s['id'],split=s['split'],question=inputs[s['id']]['question'],fallback=row.get('fallback'),reference=refs[s['id']],cards=[{k:c.get(k) for k in ['id','target','role','scope','status','missing_fields','source_text']} for c in item.get('state',{}).get('task_contracts',{}).values()],checks=s['checks'],classification='AI_review_pending_not_independent_human_error_label'))
    write(OUT/'failure_review_queue.json',failure)
    concordance=[]
    for row in rows:
        if row.get('fallback') or row['status']!='complete':continue
        a=row['modes']['proposed']['prediction'];b=row['modes']['strong_rule']['prediction']
        semantic=lambda p:[(t['id'],t['role'],t['target'],t['scope'],t['action'],[(f,v['state'],v['alternatives']) for f,v in t['fields'].items()]) for t in p['tasks']]
        concordance.append(dict(id=row['id'],equal=semantic(a)==semantic(b)))
    software=dict(native=161,historical=242,old_condition_graph=8,new_evaluation=3,total_passed=414,commands=[r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests (161, before new evaluation tests)',r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s experiments\scope_binding_v1\tests (242)',r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s reports\condition_graph_v1\tests (8)',r'.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p test_fragment_evaluation.py (3)'],source='Successful command results in this chat, not fabricated test cases.')
    write(OUT/'software_checks.json',software)
    decision=dict(status='six_stages_minimal_implementation_and_preexperiment_completed',formal_human_validation_complete=False,human_verified=0,new_training=0,production_default_promoted=False,
        protected_files=len(protocol['protected_hashes']),protected_files_unchanged=True,official_database_unchanged=True,old_models_unchanged=True,
        numerical_gain_vs_strong_rule=test['proposed']['business_complete']-test['strong_rule']['business_complete'],algorithm_originality_established=False,
        mathematical_observation='Worklist forward finite-support closure and exhaustive backward reachability implement the same semantics. Ties against this strong rule are expected; mechanism ablation gains do not prove a superior or mathematically new algorithm.',
        innovation_position='Source-licensed fragment composition, field-state preservation, override barriers, and traceable workflow integration. Existing dataflow/constraint ideas; candidate domain mechanism, not proven novel learning algorithm.',strong_rule_concordance=concordance,
        research_problem_mapping={'task_handling':'requested/modifier/background/negated roles and task-field binding; raw task extraction errors retained','heterogeneous_evidence':'same SQL/text/verification nodes, source-ID and action completeness, not a new retrieval algorithm','conflict_handling':'query-condition conflict state plus unchanged evidence resolver; 64-case structurally split bridge is integration regression, not new policy contradiction detection'},
        limits=['AI-authored provisional labels, no actual human-independent consultation dataset','12/36 split by expression variants; official evidence scopes reused','Four-field minimum; other policy applicability/effectiveness dimensions fall back','Internal auxiliary review only allowed where predeclared; strict scores also retained','Old48 is saved-output replay, not new-model raw-question regression','No p-value/significant superiority or publication readiness claimed'])
    write(OUT/'contribution_decision.json',decision);examples()
    table='\n'.join(f"{NAMES[m]}：绑定{test[m]['binding_exact']}/36，证据与动作完整{test[m]['business_complete']}/36，严格完整{test[m]['strict_complete']}/36；不当采信{test[m]['wrong_adoptions']}次，不当/过度追问{test[m]['overclarifications']}次；平均绑定{test[m]['binding_ms']:.3f}毫秒，工具{test[m]['tool_ms']:.2f}毫秒。" for m in MODES)
    text=f'''六阶段工作完成说明（2026-12-10）

一、冻结旧结果
已核验并保护{len(protocol['protected_hashes'])}个历史文件，包括原模型、旧48题结果、冻结基线及旧保护文件；原数据库哈希不变。旧48题属于已公开回归材料。原有分数没有被新评分或新算法覆盖。

二、算法表示与边界
任务角色区分执行请求、条件修饰、背景与否定；用条件片段、显式附着、按字段继承和覆盖屏障表示来源关系。字段保存certain/missing/ambiguous/conflict及原文字面/依赖路径。
算法定义见 {PKG/'算法定义与边界.txt'}；逐步实际计算结果见worked_examples.json。该层不保证模型抽取语义正确，不根据数据库猜补条件。四字段以外的政策有效期/批次等暂回退原流程。

三、最小实现
core.py的工作队列计算有限来源支持闭包；没有新训练参数，也没有声称新损失函数或概率全局最优。明确覆盖只屏蔽对应字段，其他字段继续传播；不确定字段不会清空已知字段。支持后置条件与循环关系；不按文本先后擅自裁决两个确定断言的冲突。
schema.py验证字面与引用；upstream.py调用真实模型生成共同Frame；adapter.py输出原系统任务契约；src/fragment_binding_graph.py和scripts/consult_with_fragments.py是显式可选入口，默认native仍返回原app。
使用示例：.venv\\Scripts\\python.exe -B scripts\\consult_with_fragments.py --mode proposed --question "英语最低分和计划都要，2024年，安徽历史类。" --trace

四、统一对照与消融
48道新AI拟题，12开发/36锁定表达测试，源码/输入/临时参考在任何真实预测前冻结；没有标准关系输入模型，也没有测试集调参。调用{protocol['model']['requested_model']}，temperature={protocol['model']['temperature']}、max_tokens={protocol['model']['max_tokens']}、max_retries={protocol['model']['max_retries']}；实际{len(calls)}次请求，完成{r['run_status']['completed']}/48，失败见run_status。{r['fallback_count']}题共同回退，保留在分母中。
全部方法共享实际抽取、片段/关系、SQL、文本工具及证据裁决。强规则支持完整组合、覆盖、循环与字段不确定性，采用独立的反向遍历实现，未刻意降格为关键词匹配。三个消融分别移除片段组合、字段级保留、跨任务传播。
36题主结果：
{table}
指标为程序化目标/范围/证据/动作一致性，不是人工最终答案正确率。不当采信指采信未通过参考对齐，不等于官方事实本身错误。辅助未决核验仅在预先允许的未决专业介绍案例中不记作多余业务任务，严格结构分数仍保留。全部拒答不能获得可回答题的完整分。
本批只比较表达变体，证据口径重复；不得称独立真实咨询测试。人工独立核验数为0。

五、接入业务链路
主实验通过原生SQL、政策/专业文本检索、范围核验和确定性答案合成器执行，逐题保存来源与动作。新机制没有改检索排名和旧冲突裁决规则。
旧48题保存抽取结果机械转换回放：完整强规则{old['summary']['strong_rule']['business_complete']}/48、新实现{old['summary']['proposed']['business_complete']}/48。没有重新调用模型理解原问句；不能与原批模型重新抽取结果相减后宣称新上游提升。
原64个候选给定证据案例中，将查询条件拆成原文字段片段后接入同一裁决器：完整强规则{bridge['summary']['strong_rule']}/64、新实现{bridge['summary']['proposed']}/64，未改动裁决器直接输入原scope仍为{bridge['unchanged_resolver_correct']}/64。受控证据保持synthetic_controlled标记、原始证据和修改记录。此项是结构化输入的接入回归，不是64道新的自然语言冲突问答，更不能称为新冲突算法增益。
软件检查共414项通过，包含16项新绑定测试及3项辅助任务评价测试；30组随机关系图做了两种实现的一致性核对。

六、贡献定位与论文材料
新实现相对完整强规则的完整题数差为{decision['numerical_gain_vs_strong_rule']}。两种实现计算同一种来源传播语义；消融收益能说明机制必要性，不能证明该不动点方法超越完整强规则或具有数学原创性。
当前可写的是面向复合招生咨询的条件片段表示、字段状态传播和可追溯工具协同机制，以及受控预实验验证。不能写成已证实的新学习算法、首创冲突模型或已达发表标准。
论文补充文本见论文方法与实验补充稿.txt；未覆盖原Word论文，避免将AI预实验写成正式人工实验。default保持native。

后续门槛
失败清单见failure_review_queue.json。若继续修复，这48题也转为回归，另冻新题；不在已见测试题上改完标准后宣称泛化提升。真实人工独立核验、政策适用范围扩展、相关工作新颖性核查和更大规模外部评价仍未完成，正式论文结论须保留这些限制。
'''
    (OUT/'六阶段实施与验证说明.txt').write_text(text,encoding='utf-8')
    paper=f'''论文方法与实验补充稿（AI预实验，非正式人工验证）

研究问题与机制
针对复合招生咨询中共享条件分散、任务间局部覆盖及部分字段未定的问题，本文设计条件片段组合与字段状态传播机制。该机制连接任务拆解、异构取证与证据裁决：任务处理层区分请求与条件补充；知识获取层向不同工具传递各自适用范围；裁决层使用绑定范围区分适用差异并处理未决证据。冲突判断仍使用现有裁决器，不能将所有改进归因于新冲突算法。

形式化与算法
设任务集合T、字段集合F以及来源片段集合O。每个任务-字段单元(t,f)保存来源支持集合S(t,f)。只有模型预测且经字面核验的片段附着关系及按字段共享边允许支持进入单元。显式本地覆盖构成继承屏障。对未被屏蔽的共享边((u,f),(v,f))执行S(v,f)←S(v,f)∪S(u,f)，以工作队列重复至不动点。来源token总数有限且更新单调，计算终止。支持分类为确定、缺失、歧义或冲突，只有确定字段进入执行范围；其余情况精确追问或核验。该算法采用现有数据流分析/约束传播思想，未提出新的训练目标，也不主张其数学原理首创。

实验设计
以已有官方知识快照为依据，AI拟写48道问题并关联临时参考，其中12道开发样例、36道冻结表达测试。数据不是真实咨询，标签未经独立人工核验；证据范围可重复。各配置共用一次{protocol['model']['requested_model']}真实抽取，未提供标准任务或标准关系。比较整组选择、字段独立、完整强规则和工作队列传播，消融片段组合、字段级状态保留和跨任务传播。问题均执行相同只读SQL、文本检索和裁决服务，超能力回退与上游错误计入分母。评价任务-范围精确匹配、证据与动作完整性、不当采信、不当追问及分阶段时延。保留严格内部结构指标，同时预先允许部分安全辅助核验路径。

结果与边界
整组选择、字段独立、完整强规则和新实现的证据与动作完整题数依次为{test['whole_group']['business_complete']}、{test['independent_fields']['business_complete']}、{test['strong_rule']['business_complete']}、{test['proposed']['business_complete']}（均/36）；三个消融依次为{test['no_composition']['business_complete']}、{test['no_field_uncertainty']['business_complete']}、{test['no_propagation']['business_complete']}（均/36）。相对完整强规则的差异为{decision['numerical_gain_vs_strong_rule']}题。结果反映该批AI问题上的机制表现，不构成人工最终答案正确率、统计显著优势或原创性证明。原64个证据裁决案例接入后保持{bridge['summary']['proposed']}/64，属于冻结裁决器回归；未新增招生政策矛盾检测算法。

贡献表述
本文设计并实现面向复合招生咨询的来源约束条件组合与字段状态传播机制，支持共享、局部覆盖、后置条件及部分不确定性的可追溯处理，并将其接入统一SQL、文本取证与证据裁决流程。受控预实验说明的具体收益应以消融与逐题记录为准；由于完整强规则具有同等语义能力，当前证据不足以主张一种优于已有强规则的新算法。
'''
    (OUT/'论文方法与实验补充稿.txt').write_text(paper,encoding='utf-8')
    stage=ROOT/'reports/business_pipeline_stage.json'
    if str(stage) not in protocol['protected_hashes']:
        data=read(stage);data['fragment_cycle_20261210']=dict(status=decision['status'],report=str(OUT),module=str(PKG),completed_stages=[1,2,3,4,5,6],formal_validation=False,software_tests=414,human_verified=0,default_promoted=False);stage.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    verify();write(OUT/'post_run_tooling_hashes.json',{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),ROOT/'scripts/audit_condition_fragments.py',ROOT/'tests/test_fragment_evaluation.py',PKG/'算法定义与边界.txt']})
    write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'})
    print(json.dumps(dict(report=str(OUT/'六阶段实施与验证说明.txt'),test_summary=test,decision={k:v for k,v in decision.items() if k!='strong_rule_concordance'}),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
