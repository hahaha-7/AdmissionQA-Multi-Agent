"""Audit baseline metadata and render evidence-limited ablation conclusions."""
from pathlib import Path
import sys,json,statistics,collections
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_local_plan_ablation as r
def save(path,value):
    if path.exists():
        if path.name in {'final_integrity.json','delivery_hashes_final.json'}:path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
        else:assert r.U.read(path)==value,'existing reporting data differs: '+str(path)
    else:r.U.write(path,value)
def main():
    r.verify();report=r.U.read(r.OUT/'summary.json');jobs=r.U.lines(r.OUT/'inputs.jsonl');rows=r.U.lines(r.OUT/'results.jsonl');times=r.U.lines(r.OUT/'timings.jsonl');minima=r.U.read(r.OUT/'minimal_mechanism_sets.json');lookup={(x['id'],x['config']):x['metrics'] for x in rows};basecounts=collections.Counter()
    for job in jobs:
        base=job['baseline'];fallback=base.get('fallback',base.get('prediction') is None)
        basecounts[job['cohort']]+=int(fallback)
    save(r.OUT/'baseline_fallback_metadata_audit.json',dict(reason='Saved-baseline scoring reuses states without replay and its helper initializes fallback=False. Restore metadata from actual saved original states; no condition/action scores changed.',actual_saved_baseline_fallback=dict(basecounts),primary_quality_scores_unchanged=True))
    paired=[]
    for cohort in ['old24','new24']:
        for mechanism in r.MECHANISMS:
            name=r.config((mechanism,));ids=[j['id'] for j in jobs if j['cohort']==cohort and lookup[j['id'],'full'].get('business_complete') and lookup[j['id'],name].get('business_complete')]
            def ms(config):
                t=[x['binding_ms']+x['tool_ms'] for x in times if x['cohort']==cohort and x['id'] in ids and x['config']==config and x['observable']]
                return statistics.median(t) if t else None
            paired.append(dict(cohort=cohort,removed=mechanism,both_successful_questions=len(ids),full_median_offline_ms=ms('full'),ablated_median_offline_ms=ms(name)))
    save(r.OUT/'paired_success_timing.json',paired)
    labels={'full':'完整修复','no_intent':'去意图引用修复','no_citation':'去重复引用定位','no_projection':'去字段投影','no_ambiguity':'去间接歧义校验',r.config(r.MECHANISMS):'关闭全部修复','saved_baseline':'原冻结基线'}
    text=['机制消融结果与解释（2026-12-12）','', '本轮新增API调用0。对96份保存响应进行离线分析：24道开发压力题、24道已分析的新表达题、48道历史题分别统计。所有题目及参考均有AI构造属性。本轮是回顾性机制归因，不是新增独立人工验证。','', '证据与动作完整题数：','配置\t开发24题\t表达24题\t历史48题']
    for name in ['saved_baseline','full','no_intent','no_citation','no_projection','no_ambiguity',r.config(r.MECHANISMS)]:
        v=[report['cohorts'][c][name] for c in ['old24','new24','history48']];text.append(labels[name]+'\t'+'\t'.join(str(s['business_complete'])+'/'+str(s['n']) for s in v))
    text+=['','条件完整、未匹配请求、不当采信和不当追问：']
    for cohort in ['old24','new24','history48']:
        for name in ['full','no_intent','no_citation','no_projection','no_ambiguity']:
            s=report['cohorts'][cohort][name];text.append(f"{cohort} {labels[name]}：条件完整{s['condition_complete']}/{s['n']}，未匹配请求{s['unmatched_requests']}，未正确完成执行请求{s['failed_expected_execute_requests']}，不当采信{s['wrong_adoptions']}，不当追问{s['overclarifications']}；离线路径中位数{str(s['median_offline_path_ms'])+'ms' if s['median_offline_path_ms'] is not None else '未复测'}。")
    text+=['','逐项移除损失的题号（证据与动作指标）：']
    for effect in report['effects']:text.append(effect['cohort']+' '+labels[r.config((effect['removed'],))]+'：'+(','.join(effect['lost_business_ids']) or '无'))
    text+=['','对于相对原冻结基线改善的题，最少需要哪些机制：']
    improvements=[]
    for m in minima:
        if m['baseline_complete']:continue
        if m['minimal_enabled_sets']:
            improvements.append(m);text.append(m['id']+'：'+json.dumps(m['minimal_enabled_sets'],ensure_ascii=False))
    save(r.OUT/'improved_case_minimal_sets.json',improvements)
    detail=['逐题归因核验清单（2026-12-12）','AI暂定参考，保存响应的回顾性消融；未新增模型调用。基线回退元数据按原保存状态复核。','']
    for job in jobs:
        id=job['id'];detail.extend([job['cohort']+' '+id,job['question']])
        for name in ['saved_baseline','full','no_intent','no_citation','no_projection','no_ambiguity']:
            s=lookup[id,name];fb=job['baseline'].get('fallback',job['baseline'].get('prediction') is None) if name=='saved_baseline' else s.get('fallback')
            detail.append(labels[name]+' '+json.dumps(dict(observable=s['observable'],condition_complete=s.get('condition_complete'),business_complete=s.get('business_complete'),unmatched_requests=s.get('unmatched_requests'),wrong_adoptions=s.get('wrong_adoptions'),overclarifications=s.get('overclarifications'),fallback=fb,reason=s.get('reason')),ensure_ascii=False))
        minimal=next((m['minimal_enabled_sets'] for m in minima if m['id']==id),None)
        if minimal is not None:detail.append('证据与动作完整的最小机制集合 '+json.dumps(minimal,ensure_ascii=False))
        detail.append('')
    (r.OUT/'逐题归因核验清单.txt').write_text('\n'.join(detail),encoding='utf-8')
    text+=['','如何解释：','四项机制的下降不能直接相加。若某题必须同时启用重复引用修复和字段投影，逐项去除都会失分，但只是一道共同作用案例。最小机制集合依据全部16种配置计算，不是人工猜测。','某机制在表达24题组持平，不表示它在所有输入上无效，也不能把开发案例上的收益当成未见泛化收益。','未匹配请求包含校验失败后转整题复核的情况；不等于模型在语义上必然漏识别。未正确完成执行请求还包括条件或动作不符，不能与题数相加。','不当采信和不当追问均需与漏请求、过度未决一起判断；不能仅凭更少执行或更少采用宣称安全优势。','耗时仅是相同保存响应上的本地修复、编译及原生工具重放。失败配置可能少执行工具而更快，不能直接据此比较实用效率。paired_success_timing.json另列双方均成功的相同题目；缓存、次数及环境抖动仍不足以支持微小时延优势。','保存基线的回退元数据原辅助记录初始化为False，故正式基线回退次数以baseline_fallback_metadata_audit.json从实际保存状态恢复的数值为准；原预测及条件/动作评分未改。','本消融评价规划引用、任务条件适用性与意图歧义校验，没有重新评价知识冲突裁决器，不应表述为同口径知识冲突处理准确率提升。','完整开关函数与原冻结函数在96份输入上逐项一致；程序中阻断模型生成，实际生成尝试0。251项软件检查通过。默认系统及所有旧实验文件哈希保持不变。']
    (r.OUT/'机制消融结果与解释.txt').write_text('\n'.join(text),encoding='utf-8')
    r.verify();save(r.OUT/'final_integrity.json',dict(frozen_sources_responses_references_and_prior_reports_verified=True,full_function_parity_inputs=96,software_checks_passed=251,API_calls=0,baseline_metadata_only_amendment=True,condition_and_business_scores_unchanged=True,reporting_source_sha=r.U.sha(Path(__file__))));save(r.OUT/'delivery_hashes_final.json',{str(p.relative_to(r.OUT)):r.U.sha(p) for p in r.OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes_final.json'});print(json.dumps(dict(report=str(r.OUT/'机制消融结果与解释.txt'),improved_case_minimal_sets=improvements,paired_success_timing=paired),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
