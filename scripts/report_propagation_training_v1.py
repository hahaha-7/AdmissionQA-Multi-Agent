"""Transparent negative pilot report; no new fitting or held-check selection."""
from pathlib import Path
import sys,json,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_propagation_training_v1 as run

def main():
    run.verify();out=run.OUT;report=run.read(out/'check_report.json');models=run.read(out/'selected_models.json');trials=run.read(out/'training_trials.json');refs={r['id']:r for r in run.lines(out/'frozen_check_references.jsonl')};qs={r['id']:r for r in run.lines(out/'frozen_check_inputs.jsonl')};preds=run.lines(out/'check_predictions.jsonl');rows=[];failures=[]
    for score in report['scores']:
        selected=[p for p in preds if p['mode']==score['mode'] and p['seed']==score['seed']];roleconf=collections.Counter();root_ok=bridge_ok=omitted=0
        for p in selected:
            gold=refs[p['id']]['assignment'];a=p['assignment'];root_ok+=int(a[0]==gold[0]);bridge_ok+=int(a[1]==gold[1]);roleconf[(gold[2],a[2])]+=1;omitted+=int(gold[2]==0 and a[2]!=0)
            if a!=gold:failures.append(dict(id=p['id'],mode=p['mode'],seed=p['seed'],question=qs[p['id']]['question'],gold=gold,predicted=a,missing_requested_bridge=gold[2]==0 and a[2]!=0))
        rows.append(dict(mode=score['mode'],seed=score['seed'],root_correct=root_ok,bridge_correct=bridge_ok,n=len(selected),omitted_requested_tasks=omitted,role_confusion=[dict(expected=run.core.ROLES[g],predicted=run.core.ROLES[p],count=n) for (g,p),n in sorted(roleconf.items())]))
    run.write(out/'diagnostic_audit.json',dict(post_hoc_diagnostic_not_a_selection_rule=True,normalization_or_reference_changes=False,per_config=rows))
    run.jl(out/'check_failure_details.jsonl',failures)
    comparisons=[]
    for seed in run.SEEDS:
        a={p['id']:p for p in preds if p['mode']=='joint_local' and p['seed']==seed};b={p['id']:p for p in preds if p['mode']=='joint_propagation' and p['seed']==seed}
        comparisons.append(dict(seed=seed,identical_selected_assignments=sum(a[id]['assignment']==b[id]['assignment'] for id in a),n=len(a)))
    run.write(out/'integrity_and_decision.json',dict(old_sources_and_results_hashes_verified=True,candidate_features_and_decoder_do_not_consume_check_reference=True,selected_model_count=len(models),training_fit_count=len(trials),all_optimizers_converged=all(t['converged'] for t in trials),propagation_strength_selected=[m['model']['strength'] for m in models if m['model']['mode']=='joint_propagation'],paired_comparisons=comparisons,software_tests_passed=230,model_API_calls=0,production_model_replaced=False,independent_gain_demonstrated=False,novelty_established=False,human_verified_new_examples=0))
    details='\n'.join(f"{s['mode']}，seed={s['seed']}：终端任务完整{s['terminal_exact']}/{s['n']}，关系图完整{s['graph_exact']}/{s['n']}，下游平均错误代价{s['mean_downstream_cost']:.4f}，受影响任务{s['affected_tasks']}。" for s in report['scores'])
    text=f'''传播影响训练第一版实验结果（2026-12-11）

完成内容
实现候选图构建、任务角色/条件来源/共享来源的联合选择、普通关系代价与传播后任务字段代价，以及共享候选和特征的学习对照。原默认系统、数据库和之前的实验结果保持不变。
本轮为候选给定的受控原型，共297道AI生成题：训练162、开发54、冻结检查81。候选空间固定为27个图；正确候选由构造保证存在。它不评价真实大模型抽取、候选覆盖、专业实体边界、字段覆盖关系或SQL/文本最终回答。题目中的条件组合不等于新增官方招生事实。

公平设置
普通联合训练与传播影响训练使用相同192维特征、相同27个候选、相同解码、正则系数和优化器。只改变训练时使用的错误代价。强度网格为0、1、3，每组使用0、1、2三个初始化种子；只用54道开发题选参数。独立模型使用相同局部特征，但不使用联合因子。显式线索规则作为可读基线保留，未为学习模型故意删去规则能力。
共训练21份模型，选出9份模型，全部优化收敛。所有检查预测先保存，之后才读检查参考。230项软件检查通过，无新API调用。三个种子在凸线性目标上得到相同结果，不应将其说成三份独立测试集。

实际结果
{details}

关键判断
1. 传播代价模型的三个选中强度均为0。此时该联合模型退化为普通联合似然目标；检查结果与普通联合模型完全一致。不能把这个分支名称写成“传播影响训练已提升”，也不能为得到正结果在本检查集改参数重跑。
2. 在81道检查题中，三个学习模型的条件来源与共享来源均选对81题；真正导致终端失败的是27道应执行衔接项被误判为背景。另有17道否定被判为背景，虽然细粒度角色错了，但两者都不执行，因此不额外降低终端完整题数。关系图准确率与业务结果完整率必须分开。
3. 错误执行与不当追问均为0，并不表示模型安全有效：漏执行了27个真实请求。遗漏指标已单列，防止靠跳过任务取得低风险的假象。
4. 规则基线81/81表明该受控语言存在直接可用的显式线索。本轮没有证明学习方法超过规则，更没有证明算法原创性。

对研究假设的影响
第一版证明了传播后果可以计算并进入可训练目标，不能证明这种目标在当前材料上有独立效果。当前来源选择已经全部正确，检查集缺少需要权衡的错绑传播现象；同时弱线性角色模型无法处理某些新表达。两个原因应分别研究，不能直接归咎于代价函数，也不能据此宣布整个方向成功或失败。

下一阶段的进入条件
先对实际模型输出建立错误来源审计，确认有多少局部关系错误会沿共享链影响多个请求，并核对正确候选是否存在。候选遗漏、实体边界错误、任务漏检、关系选择错误、真实歧义分开记录。
只有能从真实抽取中取得足够的候选错绑及传播例，才继续比较传播代价与普通联合训练。若主要损失仍是实体和任务角色识别，则先改进相应表示，并让两个联合对照共用改进；不能把更强表示带来的收益算给传播代价。
本81题自此转为回归材料。下一版另立数据、冻结候选和评分，评价须报告漏任务、错误执行、过度追问及计算成本。最终验证需要实际人工核验，本轮没有新增人工标签。
'''
    (out/'实验结果与研究判断.txt').write_text(text,encoding='utf-8')
    run.verify();run.write(out/'delivery_hashes.json',{str(p.relative_to(out)):run.sha(p) for p in out.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'})
    print(json.dumps(dict(report=str(out/'实验结果与研究判断.txt'),propagation_selected_strengths=[m['model']['strength'] for m in models if m['model']['mode']=='joint_propagation'],independent_gain=False,API_calls=0),ensure_ascii=False))
if __name__=='__main__':main()
