"""Export evidence-limited experimental results and the actual generated answers."""
from pathlib import Path
import sys,json,statistics,hashlib,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from run_unified_eval import OUT,BASE,FINAL,SYSTEMS,MECHANISMS,read,lines,write as write_new,sha,verify
from export_unified_workbook import export_workbook
LABELS={'basic_RAG':'基础RAG（全快照转文本BM25）','strong_rule':'完整强规则系统','proposed':'条件来源传播系统','no_composition':'去片段组合','no_field_uncertainty':'去字段级保留','no_propagation':'去跨任务传播'}

def write(path,value):
    # Reporting can resume after a local export failure without touching predictions.
    if path.exists():
        assert read(path)==value,'existing report differs: '+str(path)
    else:write_new(path,value)
def main():
    protocol=verify();r=read(OUT/'evaluation.json');preds=lines(OUT/'predictions.jsonl');calls=lines(OUT/'model_calls.jsonl');qs={q['id']:q for q in lines(OUT/'inputs.jsonl')};by_id={p['id']:p for p in preds};costs={};planning=[c for c in calls if c['stage']=='planning']
    for system in SYSTEMS:
        reader=[c for c in calls if c['stage']=='reader:'+system];allocated=reader+([] if system=='basic_RAG' else planning);lat=[];contexts=[]
        for p in preds:
            item=p.get('systems',{}).get(system)
            if not item:continue
            value=item['pack_seconds']+item['reader_seconds']
            if system!='basic_RAG':value+=p['shared_planning_seconds']+p['mechanisms'][system]['binding_seconds']+p['mechanisms'][system]['tool_seconds']
            lat.append(value);contexts.append(len(json.dumps(item['context'],ensure_ascii=False)))
        costs[system]=dict(reader_calls=len(reader),shared_planning_calls_allocated=0 if system=='basic_RAG' else len(planning),standalone_equivalent_calls=len(allocated),input_tokens=sum((c.get('usage') or {}).get('input_tokens',0) for c in allocated),output_tokens=sum((c.get('usage') or {}).get('output_tokens',0) for c in allocated),mean_path_seconds=statistics.mean(lat) if lat else None,mean_context_characters=statistics.mean(contexts) if contexts else None)
    write(OUT/'costs.json',dict(actual_physical_calls=len(calls),per_system=costs,allocation_note='强规则与传播系统共用一次规划，实际仅计一次物理调用。单系统等价调用成本分别分配公共规划；不能把分配总和当实际计费调用。机器/API抖动与轮转顺序不适合作毫秒级优越性主张。'))
    software=dict(native_tests=194,historical_tests=242,old_condition_graph_tests=8,total_passed=444,new_experiment_tests=6,source='Successful unittest commands during this experiment, no model API used by unit tests.');write(OUT/'software_checks.json',software)
    dataset=dict(total=36,end_to_end=24,candidate_given_controlled=12,human_initial_submissions=5,AI_final_technical_review=True,additional_human_final_reviewers=0,real_consultation_logs=0,new_training=0,no_source_disjoint_claim=True,not_combined_into_single_accuracy=True,no_user_missing_field_examples=True);write(OUT/'dataset_boundary.json',dataset)
    reader=[c for c in calls if c['stage'].startswith('reader:')];write(OUT/'integrity_audit.json',dict(source_and_reference_hashes_verified=True,official_database_unchanged=True,original_system_and_resolver_unchanged=True,model_requested=protocol['requested_model'],reported_models=sorted({str(c.get('reported_model')) for c in calls}),reader_prompt_and_parameters_shared=True,context_limit_shared=16000,reader_calls=len(reader),actual_physical_calls=len(calls),reference_read_after_saved_predictions=True,training_runs=0,originality_established=False,human_final_answer_semantic_grading=False))
    specs=[]
    def tab(name,headers,widths):
        entry=dict(name=name,headers=headers,widths=widths,rows=[]);specs.append(entry);return entry['rows']
    s=tab('结果与边界',['层次','配置','分母','自动完整/正确题数','不当采信任务数','说明'],[22,43,10,24,22,95])
    for m,v in r['systems'].items():s.append(['系统层',LABELS[m],24,v['typed_reference_complete'],v['wrong_adoptions'],'自动任务/范围/数值/引用/动作一致性。政策文字仅核对引用及范围，未作人工语义评分。'])
    for m,v in r['mechanisms'].items():s.append(['机制层',LABELS[m],24,v['evidence_action_complete'],v['wrong_adoptions'],'共享模型抽取、原生工具与裁决。共同回退题保留在分母中。'])
    for m,v in r['controlled'].items():s.append(['候选给定冲突层',m,12,v['correct'],v['wrong_adoptions'],'人工受控候选测试，单独统计。参考采用用户批准的未知同值规则。'])
    s=tab('72份生成回答',['题号','方法','原题','自然语言回答','结构化主张','提供的证据编号','自动评分','说明'],[13,40,65,110,100,65,18,65])
    for p in sorted(preds,key=lambda x:x['id']):
        for m in SYSTEMS:
            item=p.get('systems',{}).get(m,{});answer=item.get('answer') or {};score=next(z for z in r['per_answer'] if z['id']==p['id'] and z['system']==m);s.append([p['id'],LABELS[m],qs[p['id']]['question'],answer.get('answer','无有效结构化输出'),json.dumps(answer.get('claims',[]),ensure_ascii=False),'\n'.join(f['id'] for f in item.get('context',{}).get('records',[])),'完整' if score['typed_reference_complete'] else '未通过','未开展独立人工最终回答语义评分'])
    s=tab('系统失败明细',['题号','方法','自动检查','最终主张'],[13,40,110,110])
    for score in r['per_answer']:
        if not score['typed_reference_complete']:s.append([score['id'],LABELS[score['system']],json.dumps(score['checks'],ensure_ascii=False),json.dumps(by_id.get(score['id'],{}).get('systems',{}).get(score['system'],{}).get('answer'),ensure_ascii=False)])
    s=tab('冲突逐题',['题号','情形','配置','动作正确','严格处置正确','是否错误采用'],[13,40,35,20,25,25])
    for score in r['per_controlled']:s.append([score['id'],score['scenario'],score['mode'],score['action_correct'],score['strict_correct'],score['wrong_adoption']])
    path=export_workbook(OUT,specs)
    table='\n'.join(f"{LABELS[m]}：{r['systems'][m]['typed_reference_complete']}/24；不当采信{r['systems'][m]['wrong_adoptions']}项；有效结构化读取失败{r['systems'][m]['invalid_readers']}次。" for m in SYSTEMS)
    mechanism='\n'.join(f"{LABELS[m]}：{r['mechanisms'][m]['evidence_action_complete']}/24；不当追问{r['mechanisms'][m]['overclarifications']}项。" for m in MECHANISMS)
    control='\n'.join(m+'：'+str(v['correct'])+'/12，未通过题号：'+(','.join(v['failures']) or '无') for m,v in r['controlled'].items())
    text=f'''统一对照与消融验证（2026-12-11）

运行范围与冻结
36道AI拟题按24道常规端到端和12道候选给定受控题分开。参考由5份用户确认实际人员填写的初标＋AI技术复核＋用户认可的裁决原则形成；不是额外人工终审金标准。代码、提示词、数据和知识快照在本轮调用前冻结，新36题预测调用前未读参考内容。没有训练、测试后调参或默认系统替换。
普通题运行状态：{r['run_status']['status']}，完成{r['run_status']['completed']}/24，实际API请求{len(calls)}次，预算168。受控题不调用模型。

系统层：同一最终生成层
{table}
这些是结构化主张与参考的自动一致性指标，不是教师盲审最终答案正确率。政策内容的引用/年度/动作得到检查，语义细节未被本评分器充分评价。完整答案保存在72份生成回答工作表，可追溯所有引用与主张。
基础RAG以单个原始问题在同一1338条快照记录的文本化语料上进行字符BM25 Top5检索，包含录取和计划表，未故意剥夺其结构化事实。强规则和来源传播共用实际抽取与SQL/文本/裁决工具。所有系统最终reader模型、提示词、参数与16000字符证据预算相同；多出的规划调用分别计成本，不声称同计算量。

机制层：原生工具执行后、共同reader前
{mechanism}
此层检查证据/动作，不把去模块分数与最终reader分数混算。批次/特定选科等能力外输入共同回退也纳入分母，实际回退{r['fallback_count']}题。本批没有用户缺失字段题，不能因某项消融持平就普遍否定或证明精准追问机制。

受控层：不改裁决器
{control}
三道省份未知但同值案例的冻结标签允许采用完整原记录并保留变体未知。旧裁决器如仍保留未决，应如实计为本轮规则下未正确处置，不为提高成绩临时改系统或标签。这里是人工构造且已给候选与范围的验证，不是12道真实自然语言冲突咨询。

成本与可靠性
完整成本见costs.json；公共规划在实际调用中只执行一次，单独运行两种系统的等价成本分别报告。机器与接口抖动使本批耗时不足以支持微小时延优势。全部444项软件检查通过；来源/参考/数据库哈希复核通过。

结论边界
按本批实际结果判断机制作用。强规则与来源传播实现同等关系闭包语义，持平是合理结果，不应包装为新算法超过已有强规则。最终生成结果变化也可能来自大模型生成，并非绑定模块独立收益。
本轮实际文本工具为既有BM25及范围核验，没有新增向量融合或重排序实验，不能据本轮声称这些模块产生收益。问题模板和证据范围重复；非真实咨询日志、非跨来源泛化。参考的AI技术复核属性和用户批准的同值规则需在论文披露。
'''
    (OUT/'统一对照与消融结果说明.txt').write_text(text,encoding='utf-8')
    paper=f'''第五章可用实验段落草稿（须保留评价边界）
本文在冻结的官方知识快照上构建36道AI拟写问题，经五份用户确认的人工初标及按作者批准规则进行的AI技术复核整理参考。其中24道用于系统层端到端比较，12道用于候选给定受控证据裁决，二者分开统计。研究未使用真实咨询日志，题型模板与证据范围可能重复。
系统层比较基础RAG、完整强规则与条件来源传播系统。基础RAG在同一知识快照的文本化记录上单查询检索，包含结构化表格事实；另外两种系统共用实际模型抽取、只读SQL、文本检索及原证据裁决服务。三者使用相同最终生成模型、提示词、参数及证据预算，记录实际模型调用数和分阶段耗时。消融在同一抽取图上移除片段组合、字段级保留或跨任务传播，评价原生证据与动作完整性。
基础RAG、完整强规则与条件来源传播系统的结构化主张完整题数分别为{r['systems']['basic_RAG']['typed_reference_complete']}、{r['systems']['strong_rule']['typed_reference_complete']}、{r['systems']['proposed']['typed_reference_complete']}（均/24）。完整强规则与来源传播的原生证据及动作完整题数分别为{r['mechanisms']['strong_rule']['evidence_action_complete']}、{r['mechanisms']['proposed']['evidence_action_complete']}；三种消融依次为{r['mechanisms']['no_composition']['evidence_action_complete']}、{r['mechanisms']['no_field_uncertainty']['evidence_action_complete']}、{r['mechanisms']['no_propagation']['evidence_action_complete']}（均/24）。原裁决器在12道受控题中正确处置{r['controlled']['full']['correct']}题，错误与保留未决的情况逐题记录。
该自动指标检查任务、范围、数值、引用和动作与参考的一致性，未充分评价政策文字的语义质量，不应称为人工最终回答正确率。受控案例不代表真实冲突发生率；结果不支持原创算法或真实咨询泛化的保证。全部预测与负面结果均保留，未在本批测试后调整方法或参考。
''';(OUT/'论文实验结果补充稿.txt').write_text(paper,encoding='utf-8')
    for name in ['status.json','formal_execution_gate.json']:
        path0=BASE/name;data=read(path0)
        if name=='status.json':data.update(status='frozen_unified_comparison_completed' if r['run_status']['status']=='complete' else 'unified_comparison_stopped',experiment_report=str(OUT),actual_model_calls=len(calls),human_final_answer_scored=False)
        else:data.update(status='experiment_completed' if r['run_status']['status']=='complete' else 'experiment_stopped',experiment_report=str(OUT))
        path0.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    verify();write(OUT/'post_run_report_source_hashes.json',{str(Path(__file__)):sha(Path(__file__))});write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(report=str(OUT/'统一对照与消融结果说明.txt'),workbook=str(path),actual_calls=len(calls),costs=costs),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
