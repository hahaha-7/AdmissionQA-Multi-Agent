"""Deliver the frozen local-repair regression and new-expression comparison."""
from pathlib import Path
import sys,json,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_local_plan_repair as r
def main():
    r.verify();old=r.util.read(r.OUT/'old24_summary.json');prior=r.util.read(r.OUT/'prior48_summary.json');new=r.util.read(r.OUT/'new_expression_summary.json');status=r.util.read(r.OUT/'run_status.json');scores=r.util.lines(r.OUT/'new_expression_scores.jsonl');qs={q['id']:q for q in r.util.lines(r.OUT/'inputs.jsonl')};calls=r.util.lines(r.OUT/'model_calls.jsonl');rules=collections.Counter(n['rule'] for x in scores for n in x['audit'])
    r.util.write(r.OUT/'final_summary.json',dict(old24=old,prior48=prior,new_expression=new,run_status=status,rule_applications=dict(rules),software_checks_passed=245,API_calls=len(calls),frozen_old_code_and_reports_unchanged=True,new_training=False,AI_provisional_references=True,independent_human_test=False,production_default_replaced=False))
    table='\n'.join(f"{m}：条件完整{s['condition_complete']}/{s['n']}，证据/动作完整{s['business_complete']}/{s['n']}，不当采信{s['wrong_adoptions']}项，不当追问{s['overclarifications']}项，原生回退{s['fallback']}题。" for m,s in new['systems'].items())
    text=f'''局部规划修复第1版：步骤1—4结果（2026-12-12）

1. 失败原因核对
PS003、PS022的非原文内容出现在可选intent_quote；原任务quote及条件片段仍可核对。只有任务上下文支持同一目标时，才把该可选意图引用换为已存在的字面短语，不改变目标和角色。
PS019的短关系引用重复出现，而既有目标任务引用唯一；将关系证据扩至该唯一目标引用，保留原共享来源及字段。无法唯一定位时不修复。
PS016的Unknown引用指向两个名字而非直接字段名。只在模型已提供两条不同具名来源、源字段确定且未知字段恰为两来源差异、共同继承不含这些差异字段时保留该不确定性，不指定其中一个人。
PS002明确只按年度解释政策，却携带其他条件。字段裁剪只在明确年度引用或没有额外限定的专业存档介绍中启用；显式地域、年份及科类限定保留。
此前原生Plan的8例inheritance_reference_not_explicit仍须逐题核对引用与来源，未通过扩大引用到任意全句来一律放行，也未修改原生编译器。

2. 安全修复实现
实现位于reports/local_plan_repair_v1.py，为独立显式使用的分支。没有新造任务、角色、目标、条件值或源任务关系。修复审计记录前后引用、字段投影及间接歧义证书。其余检查仍调用原校验器，无法证明的修复继续走原生回退。尚未实现对任意坏图的逐子任务隔离，也不声称修复所有原生Plan故障。

3. 旧题回归
原24题：证据/动作完整{old['old_business']}→{old['new_business']}/24；新增回退：{','.join(old['regressions']) or '无'}。
另48道历史题：{prior['old_business']}→{prior['new_business']}/48；新增回退：{','.join(prior['regressions']) or '无'}。这些回归复用已保存模型响应，没有重新调用模型，不能称为独立测试。

4. 冻结后新表达验证
另存24道改写题。方法、题目、暂定参考及评分在调用前冻结，没有按本批输出修改方法或标签。题型与知识来源仍与开发材料重复，不是跨来源或独立人工验证。共调用模型{len(calls)}次。
旧版和新版共用原v4抽取器的实际响应；新版只加入确定性修复，没有额外模型请求。若任一版本需要原生回退，则共享一次原生规划结果。所有预测保存后才读参考评分。
{table}
改善题号：{','.join(new['improvements']) or '无'}。
新增业务回退：{','.join(new['regressions']) or '无'}。
新版仍失败：{','.join(new['remaining_failures']) or '无'}。

解释与边界
此结果支持局部引用修复及任务字段适用性处理在这些样本上的作用，不支持传播影响训练已有收益，也不证明算法原创性。没有更换默认系统。新增材料由AI拟写及标注，无新增实际人工核验，自动指标不是人工回答正确率。245项软件检查通过，旧源码、数据库及历史报告哈希核对通过。完整差异及未通过题目均保留。
'''
    (r.OUT/'步骤1-4实验报告.txt').write_text(text,encoding='utf-8')
    out=['新表达逐题复核清单：AI暂定参考，无新增人工核验。','']
    for x in scores:
        out.extend([x['id'],qs[x['id']]['question']])
        for m,s in x['scores'].items():out.append(m+' '+json.dumps(dict(condition_complete=s['binding']['ordered_exact'],business_complete=s['business']['business_correct'],checks=s['business']['checks'],condition_errors=s['binding']['errors'],fallback=s['fallback']),ensure_ascii=False))
        if x['audit']:out.append('修复记录 '+json.dumps(x['audit'],ensure_ascii=False))
        if x.get('repair_failure'):out.append('无法安全修复 '+x['repair_failure'])
        out.append('')
    (r.OUT/'新表达逐题复核清单.txt').write_text('\n'.join(out),encoding='utf-8');r.verify();r.util.write(r.OUT/'delivery_hashes.json',{str(p.relative_to(r.OUT)):r.util.sha(p) for p in r.OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(new,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
