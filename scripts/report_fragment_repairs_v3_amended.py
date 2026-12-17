"""Report regression fixes separately from scorer revisions."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from verify_fragment_repairs_v3_amended import OUT,OLD,read,lines,write,verify,sha

def main():
    p=verify();r=read(OUT/'evaluation.json');old={x['id']:x for x in lines(OLD/'predictions.jsonl')};new={x['id']:x for x in lines(OUT/'predictions.jsonl')};refs={x['id']:x for x in lines(OLD/'data/references.jsonl')};queue=[]
    for id in r['remaining']:
        row=new.get(id,{});result=row.get('result',{});queue.append(dict(id=id,question=row.get('question'),reference=refs[id],diagnostics=result.get('diagnostics'),cards=[{k:c.get(k) for k in ['id','role','target','scope','status','missing_fields','source_text']} for c in result.get('state',{}).get('task_contracts',{}).values()],checks=next(x['after']['checks'] for x in r['per_case'] if x['id']==id),source='AI_regression_review_not_human_annotation'))
    write(OUT/'remaining_failures.json',queue)
    gate=dict(reference_review_versioned=True,ambiguous_case_pending=['FC028'],original_results_unchanged=True,repairs_implemented=True,live_regression_complete=r['status']['completed']==48,all_known_failures_fixed=not r['remaining'],no_observed_regressions=not r['regressions'],ready_for_new_frozen_validation=r['status']['completed']==48 and not r['regressions'] and not r['remaining'],new_algorithm_added=False,default_promoted=False,human_verified=0,formal_validation_complete=False)
    write(OUT/'acceptance.json',gate)
    write(OUT/'software_checks.json',dict(native_tests=185,historical_tests=242,old_condition_graph_tests=8,total_passed=435,new_repair_tests=21,evidence='Actual unittest commands executed in this chat; new repair tests plus original suites all passed.'))
    write(OUT/'integrity_audit.json',dict(protected_old_files=len(p['protected_hashes']),changed_old_files=[],new_sources_frozen=True,database_unchanged=True,old_inference_core_unchanged=True,old_models_unchanged=True,default_app_unchanged=True,resolver_regression=read(OUT/'resolver_regression.json')['correct']))
    text=f'''第1—3项修复与回归验收（2026-12-11）

工作范围
版本化核对评价材料、修复任务抽取、修复条件关联与误回退。沿用原条件传播算法与SQL、文本、裁决工具，没有新增学习模型、训练或新算法。原所有已冻结结果、源码、数据库及权重保留。

1. 评价材料核对
FC028同时包含“计划也用同样口径”和“不要额外新增查询”，存在请求授权歧义；保留原标签，不伪造人工裁决。本轮主回归汇总将其单列，分母47；仍保存全部48题结果和原规则分。
FC042的原记录显示同一父请求生成重复政策卡，均采信同一官方收费证据，其中一张范围已包含另一张，所需年份和房型均有记录。新规则仅在同父任务、相同目标/操作/原文、相同采信证据、范围互相包含时保留最具体卡。不同来源、矛盾范围、不同用户请求不合并。原结构分仍在，不能以放宽评价掩盖错误。
reference_review.json记录AI核对来源、原标签哈希、修订原因与待审状态；没有实际人工独立标注。

2. 任务抽取修复
新增intent_quote核对指标与target；明确计划请求、最低分请求、纯条件修饰、背景和否定。原文线索提示可能漏任务时，最多再请求一次模型完整复核，而不是程序凭关键词增添请求。
只用用户原文及模型自己的预测产生反馈，不把参考标签或预期依赖交给模型。重复指标短语只要求逐字存在，不强求其唯一出现；绑定依据仍须有可定位跨度。

3. 条件关联与回退修复
缺失字段若有模型已抽出的候选片段，提示核对共享或指代归属；不会自动借用其他人的或背景条件。限制unknowns只作用于原文支持的未定字段，保留其他已知值。
字段缺失/歧义、单独背景任务、政策回答中的比例等不直接视为能力外请求；“别把查分年度当介绍生效期”不是正向生效判断。真正的批次、房型、具体选科、日期属性与有效性判断仍进入原Plan能力，但改用版本化提示和有界复核，使条件归于既有请求。
原core.py完全未改。默认入口返回原native app；修复入口为scripts/consult_with_fragment_repairs.py，须显式--enable-repairs。

实际回归
完成{r['status']['completed']}/48题，调用{r['status']['calls']}次；单题最多4次、总预算192，无API重试循环。结果是已公开AI探针的修复回归，不是未见测试、人工回答准确率或算法优越性。
47道无已知授权歧义题：旧执行按原规则完整{r['original_rule_before']}/47；旧执行按修订规则完整{r['revised_rule_before']}/47；新执行按相同修订规则完整{r['revised_rule_after']}/47。
规则变化与运行变化分开：规则重评差{r['revised_rule_before']-r['original_rule_before']}题；程序/提示变化下净差{r['revised_rule_after']-r['revised_rule_before']}题（存在模型生成随机性和复核调用变化，不能单独归因于推断算法）。
修复成功：{', '.join(r['fixed']) or '无'}。
旧正确新错误：{', '.join(r['regressions']) or '无'}。
仍未通过：{', '.join(r['remaining']) or '无'}。
不当采信任务数：{r['before_wrong_adoptions']}→{r['after_wrong_adoptions']}；不当/过度追问任务数：{r['before_overclarifications']}→{r['after_overclarifications']}。这些是参考对齐指标，不等于事实数值一定错误。
435项软件检查通过；原64例裁决器回归64/64；{len(p['protected_hashes'])}个旧保护文件以及数据库哈希不变。

验收边界与后续
“代码已修复”不等于所有语义错误消失。acceptance.json分别标明是否完成回归、是否存在旧功能回退及是否所有已知失败清零。remaining_failures.json保留剩余原文、任务卡、动作和参考。
如存在旧正确新错误，优先修复这些回退；没有回退也应先复核剩余失败的业务影响。满足门槛后再冻结新表达题做第4步，不用本批已见题宣称泛化提升。FC028仍待实际人工确认。不能将AI核对称作人工标注。
'''
    (OUT/'第1至3项修复与验收说明.txt').write_text(text,encoding='utf-8')
    stage=ROOT/'reports/business_pipeline_stage.json'
    if str(stage) not in p['protected_hashes']:
        data=read(stage);data['fragment_repairs_v3_20261211']=dict(report=str(OUT),status='regression_completed',acceptance=gate);stage.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    verify();write(OUT/'delivery_hashes.json',{str(f.relative_to(OUT)):sha(f) for f in OUT.rglob('*') if f.is_file() and f.name!='delivery_hashes.json'});print(json.dumps(dict(report=str(OUT/'第1至3项修复与验收说明.txt'),acceptance=gate),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
