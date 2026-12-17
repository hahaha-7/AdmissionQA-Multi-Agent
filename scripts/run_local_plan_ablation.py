"""Offline saved-response ablations; immutable original method and references."""
from pathlib import Path
import sys,json,time,random,statistics,itertools,contextlib,io
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import run_local_plan_repair as original_run
import run_condition_followup as historic
from reports.local_plan_repair_ablation import repair,MECHANISMS
from reports.local_plan_repair_v1 import repair as original_repair
from reports.condition_fragments_v1.core import infer
from reports.condition_fragments_v1.adapter import to_contracts
from reports.condition_graph_v1.natural.metrics import score
from propagation_pressure_diagnostics import sequence_score,tasks_from_state
from verify_phase4_tasks import execute_native
U=original_run.util;OUT=ROOT/'reports/local_plan_ablation_20261212_01'
PRIMARY=[(),('intent',),('citation',),('projection',),('ambiguity',),MECHANISMS]
ALL=[tuple(m for m,bit in zip(MECHANISMS,bits) if bit) for bits in itertools.product([0,1],repeat=4)]
def config(disabled):return 'full' if not disabled else 'no_'+'_'.join(disabled)
def normalized(x):return json.loads(json.dumps(x,ensure_ascii=False))

def collect():
    jobs=[];old=original_run.OLD;new=original_run.OUT
    for cohort,base,system in [('old24',old,'shared_frame_worklist'),('new24',new,'old')]:
        qs={q['id']:q for q in U.lines(base/'inputs.jsonl')};refs={r['id']:r for r in U.lines(base/'references.jsonl')};biz={r['id']:r for r in U.lines(base/'business_references.jsonl')};calls=U.lines(base/'model_calls.jsonl')
        for p in U.lines(base/'predictions.jsonl'):
            id=p['id'];baseline=p['systems'][system];native=p.get('native_state')
            if cohort=='new24':native=next((v['state'] for v in p['systems'].values() if v['fallback']),None)
            jobs.append(dict(id=id,cohort=cohort,question=qs[id]['question'],reference=refs[id],business_reference=biz[id],raw=original_run.raw_frame(calls,id),baseline=baseline,native_fallback=native))
    base=ROOT/'reports/condition_followup_20261211_01'
    for split in ['development','frozen_expression_check']:
        qs={q['id']:q for q in U.lines(base/(split+'_inputs.jsonl'))};refs={r['id']:r for r in U.lines(base/(split+'_references.jsonl'))};calls=U.lines(base/(split+'_live/model_calls.jsonl'))
        for p in U.lines(base/(split+'_live/predictions.jsonl')):
            id=p['id'];baseline=p['modes']['proposed'];jobs.append(dict(id=id,cohort='history48',question=qs[id]['question'],reference=refs[id],business_reference=historic.expected_business(refs[id]),raw=original_run.raw_frame(calls,id),baseline=baseline,native_fallback=baseline['state'] if p['fallback'] else None))
    return jobs

def freeze():
    original_run.verify();jobs=collect();assert len(jobs)==96
    parity=[]
    for job in jobs:
        outcomes=[]
        for f in [original_repair,repair]:
            try:outcomes.append(dict(result=f(job['question'],job['raw'])))
            except ValueError as exc:outcomes.append(dict(error_type=type(exc).__name__,error=str(exc)))
        assert normalized(outcomes[0])==normalized(outcomes[1]),job['id'];parity.append(dict(id=job['id'],identical=True))
    OUT.mkdir(exist_ok=False);U.jl(OUT/'inputs.jsonl',jobs);U.write(OUT/'full_function_parity.json',parity)
    files=[Path(__file__),ROOT/'reports/local_plan_repair_ablation.py',ROOT/'tests/test_local_plan_ablation.py',OUT/'inputs.jsonl']
    oldp=U.read(original_run.OUT/'protocol.json');protected={**oldp['files'],**oldp['prior_results']}
    protected.update({str(p):U.sha(p) for p in original_run.OUT.rglob('*') if p.is_file()})
    U.write(OUT/'protocol.json',dict(date='2026-12-12',files={str(p):U.sha(p) for p in files},protected=protected,cohorts=dict(old24=24,new24=24,history48=48),primary_disabled=[list(s) for s in PRIMARY],all_factorial_configs=16,factorial_cohorts=['old24','new24'],timing_repetitions=3,timing_cohorts=['old24','new24'],timing_note='Offline repair+compile and native tool replay; no model/fallback API latency. Shared caches and runtime jitter preclude small latency superiority claims.',fallback='Use the identical saved native plan if available. If absent, mark unobservable; never invent a native response or call a model.',scoring='Frozen canonical ordered task/scope/action, original native source/action metrics; unmatched requests and failed expected execute requests additionally reported.',API_budget=0,LLM_generation_blocked=True,references_AI_provisional=True,retrospective_ablation_not_new_independent_test=True,no_training=True,all_on_parity_cases=96))
    print('frozen96 cases:24 development,24 expression reanalysis,48 historical; no API')

def verify():
    p=U.read(OUT/'protocol.json');bad=[f for f,h in {**p['files'],**p['protected']}.items() if U.sha(Path(f))!=h]
    if bad:raise ValueError('frozen file changed: '+str(bad[:3]))
    return p

def execute(job,disabled):
    start=time.perf_counter();reason=None;fallback=False;notes=[]
    try:
        fixed=repair(job['question'],job['raw'],disabled);state=to_contracts(fixed['graph'],infer(fixed['graph']));notes=fixed['audit']
    except ValueError as exc:reason=str(exc);state=job['native_fallback'];fallback=True
    binding_ms=(time.perf_counter()-start)*1000
    if state is None:return dict(observable=False,reason=reason,fallback=True,binding_ms=binding_ms)
    start=time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):execution=execute_native(state,job['question'])
    tool_ms=(time.perf_counter()-start)*1000
    return dict(observable=True,state=state,execution=execution,fallback=fallback,reason=reason,notes=notes,binding_ms=binding_ms,tool_ms=tool_ms)

def measure(job,out):
    if not out['observable']:return dict(observable=False,fallback=True,reason=out['reason'])
    b=sequence_score(tasks_from_state(out['state']),job['reference']['expected']);biz=score(out['state'],out['execution'],job['business_reference']);pairs={j:i for i,j in b['pairs']};actual=tasks_from_state(out['state']);failed=0
    for j,t in enumerate(job['reference']['expected']):
        if t['action']!='execute':continue
        i=pairs.get(j)
        failed+=int(i is None or actual[i]['scope']!=t['scope'] or actual[i]['action']!='execute')
    return dict(observable=True,condition_complete=b['ordered_exact'],business_complete=biz['business_correct'],unmatched_requests=len(b['missing_indices']),extra_requests=len(b['extra_indices']),failed_expected_execute_requests=failed,wrong_adoptions=biz['wrong_adoptions'],overclarifications=biz['overclarifications'],fallback=out['fallback'],reason=out.get('reason'),binding=b,business=biz,notes=out.get('notes',[]),binding_ms=out.get('binding_ms'),tool_ms=out.get('tool_ms'))

def run():
    verify();jobs=U.lines(OUT/'inputs.jsonl');rows=[];timings=[];attempts=[]
    from unittest.mock import patch
    def deny(*a,**k):attempts.append('blocked_generation');raise RuntimeError('offline ablation forbids model generation')
    with patch('langchain_deepseek.ChatDeepSeek._generate',side_effect=deny),patch('langchain_deepseek.ChatDeepSeek._agenerate',side_effect=deny):
        with (OUT/'results.jsonl').open('x',encoding='utf-8') as f:
            for job in jobs:
                baseline=dict(observable=True,state=job['baseline']['state'],execution=job['baseline']['execution'],fallback=False)
                record=dict(id=job['id'],cohort=job['cohort'],config='saved_baseline',disabled=None,metrics=measure(job,baseline));rows.append(record);f.write(json.dumps(record,ensure_ascii=False)+'\n')
                variants=ALL if job['cohort'] in ['old24','new24'] else PRIMARY
                variants=list(variants);random.Random(job['id']).shuffle(variants)
                for ds in variants:
                    out=execute(job,ds);record=dict(id=job['id'],cohort=job['cohort'],config=config(ds),disabled=list(ds),metrics=measure(job,out));rows.append(record);f.write(json.dumps(record,ensure_ascii=False)+'\n')
                f.flush()
                print(json.dumps(dict(id=job['id'],cohort=job['cohort'],configs=len(variants)),ensure_ascii=False),flush=True)
        # Repeated time samples rotate configuration order, all outcomes checked.
        by={(x['id'],x['config']):x for x in rows}
        for rep in range(3):
            for job in [j for j in jobs if j['cohort'] in ['old24','new24']]:
                variants=list(PRIMARY);random.Random(str(rep)+job['id']).shuffle(variants)
                for ds in variants:
                    out=execute(job,ds);s=measure(job,out);old=by[job['id'],config(ds)]['metrics']
                    assert s['observable']==old['observable']
                    if s['observable']:assert (s['condition_complete'],s['business_complete'])==(old['condition_complete'],old['business_complete'])
                    timings.append(dict(id=job['id'],cohort=job['cohort'],config=config(ds),repeat=rep,binding_ms=out['binding_ms'],tool_ms=out.get('tool_ms'),observable=s['observable']))
            print('timing repetition '+str(rep+1)+' complete',flush=True)
    assert not attempts,'unexpected attempt to generate model output'
    U.jl(OUT/'timings.jsonl',timings);U.write(OUT/'run_status.json',dict(status='complete',cases=len(jobs),score_rows=len(rows),timing_rows=len(timings),new_API_calls=0,blocked_generation_attempts=len(attempts)));verify()

def report():
    verify();rows=U.lines(OUT/'results.jsonl');timings=U.lines(OUT/'timings.jsonl');aggregate={};effects=[];minima=[]
    for cohort in ['old24','new24','history48']:
        aggregate[cohort]={}
        for name in ['saved_baseline']+[config(ds) for ds in PRIMARY]:
            rs=[x for x in rows if x['cohort']==cohort and x['config']==name];ss=[x['metrics'] for x in rs if x['metrics']['observable']];ts=[t for t in timings if t['cohort']==cohort and t['config']==name and t['observable']]
            aggregate[cohort][name]=dict(n=len(rs),observable=len(ss),condition_complete=sum(s['condition_complete'] for s in ss),business_complete=sum(s['business_complete'] for s in ss),unmatched_requests=sum(s['unmatched_requests'] for s in ss),failed_expected_execute_requests=sum(s['failed_expected_execute_requests'] for s in ss),wrong_adoptions=sum(s['wrong_adoptions'] for s in ss),overclarifications=sum(s['overclarifications'] for s in ss),fallback=sum(s['fallback'] for s in ss),median_binding_ms=statistics.median(t['binding_ms'] for t in ts) if ts else None,median_offline_path_ms=statistics.median(t['binding_ms']+t['tool_ms'] for t in ts) if ts else None)
        ids=list(dict.fromkeys(x['id'] for x in rows if x['cohort']==cohort));lookup={(x['id'],x['config']):x['metrics'] for x in rows if x['cohort']==cohort}
        for m in MECHANISMS:
            loss=[];binding=[];improved=[]
            for id in ids:
                full=lookup[id,'full'];ab=lookup[id,config((m,))]
                if not full['observable'] or not ab['observable']:continue
                if full['business_complete'] and not ab['business_complete']:loss.append(id)
                if full['condition_complete'] and not ab['condition_complete']:binding.append(id)
                if not full['business_complete'] and ab['business_complete']:improved.append(id)
            effects.append(dict(cohort=cohort,removed=m,lost_business_ids=loss,lost_condition_ids=binding,unexpected_improvement_ids=improved))
        if cohort in ['old24','new24']:
            for id in ids:
                successful=[]
                for ds in ALL:
                    s=lookup[id,config(ds)];enabled=frozenset(set(MECHANISMS)-set(ds))
                    if s['observable'] and s['business_complete']:successful.append(enabled)
                minimal=[sorted(s) for s in successful if not any(t<s for t in successful)]
                minima.append(dict(id=id,cohort=cohort,minimal_enabled_sets=minimal,baseline_complete=lookup[id,'saved_baseline']['business_complete']))
    # Full branch must reproduce previously saved metrics, not just its own copy.
    assert aggregate['old24']['full']['business_complete']==24
    assert aggregate['history48']['full']['business_complete']==46
    assert aggregate['new24']['full']['business_complete']==23
    U.write(OUT/'summary.json',dict(cohorts=aggregate,effects=effects,API_calls=0,retrospective=True,AI_references=True));U.write(OUT/'minimal_mechanism_sets.json',minima)
    labels={'saved_baseline':'原冻结基线','full':'完整修复','no_intent':'去意图引用修复','no_citation':'去重复引用定位','no_projection':'去字段投影','no_ambiguity':'去间接歧义校验',config(MECHANISMS):'关闭全部修复'}
    text=['局部规划修复机制消融（2026-12-12）','', '全部实验复用已保存模型响应，新增模型调用0；不改原方法、原预测、参考及评分。两个24题组评价全部16种开关组合，48题历史组评价完整及逐项移除等6种配置。时间为3次轮转重放的离线CPU与工具耗时，不含任何模型或在线回退调用时间。','', '主要结果：']
    for cohort,data in aggregate.items():
        text.append('\n'+cohort)
        for name,s in data.items():text.append(f"{labels[name]}：条件完整{s['condition_complete']}/{s['n']}，证据/动作完整{s['business_complete']}/{s['n']}；未匹配请求{s['unmatched_requests']}，未正确完成的执行请求{s['failed_expected_execute_requests']}，不当采信{s['wrong_adoptions']}，不当追问{s['overclarifications']}，回退{s['fallback']}；可观察{s['observable']}/{s['n']}。")
    text+=['','逐项移除的证据/动作损失题：']
    for e in effects:text.append(e['cohort']+' '+e['removed']+'：'+(','.join(e['lost_business_ids']) or '无')+'；条件完整损失：'+(','.join(e['lost_condition_ids']) or '无'))
    text+=['','机制作用可能交互，同一题可能需要两项共同启用，不能把四项移除造成的下降直接相加。最小启用集合见minimal_mechanism_sets.json。间接歧义机制若在新表达组持平，只能说明本组未测出独立收益；不能声称普遍无效。','“未匹配请求”含验证失败后整题回退所造成的请求未完成，不等于模型在语义上没有识别该请求。“错误采信”为与暂定参考不一致的采用，不是人工认定的事实捏造。','本批题目及参考均有AI构造属性，24道表达题也已用于此前结果分析，本轮属于回顾性机制归因，不是新的独立泛化试验。结果不证明算法原创性。原生Plan编译器保持原样；缺少可用保存回退的配置必须列为不可观察，不能伪造回退或补调模型。']
    (OUT/'机制消融实验报告.txt').write_text('\n'.join(text),encoding='utf-8')
    details=[]
    for cohort in ['old24','new24','history48']:
        for id in dict.fromkeys(x['id'] for x in rows if x['cohort']==cohort):
            details.append(cohort+' '+id)
            for name in labels:
                x=next(x for x in rows if x['id']==id and x['config']==name);s=x['metrics'];details.append(labels[name]+' '+json.dumps({k:s.get(k) for k in ['observable','condition_complete','business_complete','unmatched_requests','failed_expected_execute_requests','wrong_adoptions','overclarifications','fallback','reason']},ensure_ascii=False))
            ms=next((x for x in minima if x['id']==id),None)
            if ms:details.append('证据/动作完整的最小机制集合 '+json.dumps(ms['minimal_enabled_sets'],ensure_ascii=False))
            details.append('')
    (OUT/'逐题消融与交互清单.txt').write_text('\n'.join(details),encoding='utf-8');verify();U.write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):U.sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(aggregate,ensure_ascii=False,indent=2))
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['freeze','run','report']);a=p.parse_args();globals()[a.stage]()
