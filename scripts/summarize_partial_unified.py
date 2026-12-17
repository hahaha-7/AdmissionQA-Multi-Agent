"""Partial API-interrupted experiment; never calls missing predictions incorrect answers."""
from pathlib import Path
import sys,json,statistics
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from run_unified_eval import OUT,FINAL,SYSTEMS,MECHANISMS,verify,lines,write,read
from unified_eval_components import score_answer
from reports.condition_fragments_v2.evaluation import score as score_native
from phase4_comparison import score_decision

def main():
    verify();refs={r['id']:r for r in lines(FINAL/'final_references.jsonl')};allrows=lines(OUT/'predictions.jsonl');rows=[r for r in allrows if r['status']=='complete'];scored=[];mech=[];ctrl=[]
    for row in rows:
        for m in SYSTEMS:
            item=row['systems'][m];scored.append(dict(id=row['id'],system=m,**score_answer(item['answer'],refs[row['id']],[f['id'] for f in item['context']['records']])))
        for m in MECHANISMS:
            item=row['mechanisms'][m];mech.append(dict(id=row['id'],mode=m,**score_native(item['state'],item['execution'],refs[row['id']])))
    for row in lines(OUT/'controlled_predictions.jsonl'):
        t=refs[row['id']]['tasks'][0];gold=dict(decision=t['action'],family='conflict' if t['action']=='unresolved' else 'adopt',assertion=dict(value=t['assertion']['value'],unit=t['assertion']['unit'],operator='=') if t.get('assertion') else None,allowed_evidence_ids=t['required_ids'],missing_fields=[])
        for m,d in row['decisions'].items():ctrl.append(dict(id=row['id'],scenario=row['scenario'],mode=m,**score_decision(d,gold)))
    report=dict(status='partial_stopped_on_HTTP_402',ordinary_planned=24,ordinary_fully_completed=len(rows),ordinary_uncompleted=24-len(rows),interrupted_question=[r['id'] for r in allrows if r['status']!='complete'],physical_API_calls=len(lines(OUT/'model_calls.jsonl')),
        systems_observed_only={m:dict(n=len(rows),typed_reference_complete=sum(s['typed_reference_complete'] for s in scored if s['system']==m),wrong_adoptions=sum(s['wrong_adoptions'] for s in scored if s['system']==m),failures=[s['id'] for s in scored if s['system']==m and not s['typed_reference_complete']]) for m in SYSTEMS},mechanisms_observed_only={m:dict(n=len(rows),evidence_action_complete=sum(s['business_correct'] for s in mech if s['mode']==m)) for m in MECHANISMS},controlled_complete={m:dict(n=12,correct=sum(s['strict_correct'] for s in ctrl if s['mode']==m),wrong_adoptions=sum(s['wrong_adoption'] for s in ctrl if s['mode']==m),failures=[s['id'] for s in ctrl if s['mode']==m and not s['strict_correct']]) for m in ['full','no_scope','latest_on_conflict']},
        interpretation='Only fully completed ordinary cases share the observed denominator. Missing/API-interrupted cases are NOT called QA mistakes. This small run-order prefix cannot establish overall superiority. Candidate-given controlled results reported separately.',human_final_answer_scored=False,per_answer=scored,per_mechanism=mech,per_controlled=ctrl)
    write(OUT/'partial_evaluation.json',report)
    write(OUT/'recovery_manifest.json',dict(blocker='HTTP402_Insufficient_Balance_per_DeepSeek_docs',completed_ids=[r['id'] for r in rows],interrupted_id=report['interrupted_question'],planning_checkpoint_reusable=True,do_not_rerun_completed_ids=True,do_not_modify_frozen_sources_or_references=True,run_after_user_restores_balance=True,remaining_budget=168-report['physical_API_calls'],new_results_must_be_separate_continuation_files=True))
    systems='\n'.join(f"{m}：{v['typed_reference_complete']}/{v['n']}，不当采信{v['wrong_adoptions']}项" for m,v in report['systems_observed_only'].items());controlled='\n'.join(f"{m}：{v['correct']}/12，失败题：{','.join(v['failures']) or '无'}" for m,v in report['controlled_complete'].items())
    (OUT/'中断状态与部分结果说明.txt').write_text(f'''统一实验中断记录（2026-12-11）
冻结与预检完成：基础RAG有同一快照全部1338条记录，包括表格文本化；三系统采用相同最终reader、模型参数和证据预算。444项软件检查通过。预算168次，目前实际34次，完成8/24道普通题，第9题IV015遇到HTTP402。已停止，没有自动更换密钥或模型，也没有继续重试。
接口恢复前，保留原始日志、已完成8题、IV015规划和工具检查点；剩余16题不作为问答错误，不能用未完成批次报告完整正确率或显著优势。

仅已完成8题的自动主张/引用/动作一致性：
{systems}
这一小段按运行顺序截取，不代表24题整体。不是人工最终语义评分。

12道候选给定受控裁决已全部完成，无模型调用：
{controlled}
该部分与24道端到端分开。省份未知但同值的标签按用户已批准规则冻结，旧裁决器如未决仍照实计错，不临时改参考。旧系统及数据库、冻结源码哈希仍通过。

后续需恢复当前配置账户余额，再沿保存进度继续；结果写入新的continuation目录，旧失败日志与已完成预测不覆盖，不重跑已完成8题。当前没有完整系统对照结论，也没有据本批证明算法原创性。
''',encoding='utf-8')
    for name in ['status.json','formal_execution_gate.json']:
        path=ROOT/'reports/independent_review_20261211_01'/name;data=read(path);data.update(status='unified_comparison_interrupted_HTTP402',experiment_report=str(OUT),completed_ordinary=len(rows),planned_ordinary=24,controlled_completed=12,model_calls=report['physical_API_calls'],remaining_api_budget=168-report['physical_API_calls']);path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if not k.startswith('per_')},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
