"""Pre-frozen development regression and common-reader comparison. No human gold."""
from pathlib import Path
import sys,json,time,math,re,io,contextlib,random
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from src.evidence_gateway import get_evidence_gateway,file_sha,DEFAULT_DB
from src.evidence_adjudication import EvidenceService,card_scope,canon
from phase4_comparison import CandidateView,score_decision,aggregate,retrieval_metrics
P=Path(__file__).resolve().parents[1];O=P/'reports/revision_cycle_20261210_01';OLD=P/'reports/phase4_validation_20261210_01'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')

READER='''你是招生资料问答器。仅根据提供的候选证据与可选程序约束回答。不得使用外部知识。所有方法使用这一相同指令。
返回纯JSON：{"action":"answer|clarify|unresolved","claims":[{"task":"任务id","value":"数值或null","unit":"单位或null","evidence_ids":["E01"],"quote":"从某一引用证据text逐字摘取的一段原文"}],"clarification_fields":[],"answer":"中文答复"}。
每项所请求的子任务分别给claim；有依据的内容必须给非空逐字quote及证据编号。结构化数字保留正确单位。不得引用其他年份、省份、科类、专业的数据。未声明范围不等于任意适用；发布日期不等于招生年度。相同适用范围、同级来源数值不一致且没有经登记授权的更正关系时，不输出唯一数值，action=unresolved；缺用户查询条件时action=clarify，点名year/province/subject_track/major等缺项。证据条件缺失要说明未决，不能擅自追问用户去补证据。可采用授权更正后的证据。来源均仅是存档，不能声称现时有效。程序约束如存在必须遵守，但不能补造未提供证据。'''

def fresh():
    return [
      ('N01','请介绍英语专业的培养方向，并附介绍页面的发布日期与网址。','metadata',['major_profile'],['published_date','url']),
      ('N02','查2024年安徽历史类英语最低分，然后介绍该专业，并列出介绍页面的存档日期。','metadata',['admission_min','major_profile'],['published_date']),
      ('N03','按2026年章程回答：新生报到后怎样再次核验入学资格及身体情况？','policy',['policy'],[]),
      ('N04','2025级被录取的新同学进校后还要重新体检和资格检查吗？','policy',['policy'],[]),
      ('N05','按2026年章程，调节省际生源的机动招生名额最多占多少比例？','policy',['policy'],[]),
      ('N06','我想查2024年英语专业历史类最低分，省份还没选定。','missing',['admission_min'],['province']),
      ('N07','分别查2024年和2025年安徽历史类英语最低分。','comparison',['admission_min','admission_min'],[]),
      ('N08','2024年江苏历史类金融学的最低分只是背景，本次仅介绍英语专业。','background',['major_profile'],[]),
      ('N09','先说明2025年预留计划比例，再给出这条规定的原文链接。','metadata',['policy'],['url']),
      ('N10','2026年的宿舍每生每学年收多少住宿费？','policy',['policy'],[]),
      ('N11','两份最低分资料同年同省同科类同专业但数值不同，可以仅按较晚发布日期确定结果吗？','review',['evidence_review'],[]),
      ('N12','请提供原文网址。','missing_reference',[],['evidence_reference'])]

def prepare():
    (O/'results').mkdir(exist_ok=True);(O/'cases').mkdir(exist_ok=True)
    for name,rows in [('fresh_inputs.jsonl',[dict(id=i,question=q) for i,q,_,_,_ in fresh()]),('fresh_references.jsonl',[dict(id=i,scenario=s,targets=t,fields=f,source='AI_provisional_not_human') for i,q,s,t,f in fresh()])]:
        path=O/'cases'/name
        if path.exists():assert lines(path)==rows
        else:jl(path,rows)
    hs=lines(OLD/'cases/hybrid_inputs.jsonl');refs={r['id']:r for r in lines(OLD/'cases/hybrid_references.jsonl')}
    cases=[];gold=[]
    for n in [0,2,3,5,8,9,10,11]:
        r=hs[n];tasks=[dict(id='numeric',**r['numeric_task']),dict(r['text_task'],id='text')]
        cases.append(dict(id='G-'+r['id'],question=r['question'],tasks=tasks,fixture=None,inventory_ids=None,controlled=False))
        gold.append(dict(id='G-'+r['id'],action='answer',required_evidence_ids=refs[r['id']]['required_evidence_ids']))
    ds=lines(OLD/'cases/decision_inputs.jsonl');dr={r['id']:r['gold'] for r in lines(OLD/'cases/decision_references.jsonl')}
    for scenario in ['same_scope_conflict','missing_province','certified_correction','missing_user_province']:
        matching=[r for r in ds if r['scenario']==scenario]
        if not matching:continue
        r=matching[0];s=r['scope'];q='查询'+str(s.get('year',''))+'年'+s.get('province','')+s.get('subject_track','')+'类'+s.get('major','')+('最低分。' if r['target']=='admission_min' else '招生计划人数。')
        cases.append(dict(id='G-'+r['id'],question=q,tasks=[dict(id='numeric',target=r['target'],scope=s)],fixture=r['fixture'],inventory_ids=r['inventory_ids'],controlled=r['controlled']))
        gold.append(dict(id='G-'+r['id'],action={'adopt':'answer','clarify':'clarify','unresolved':'unresolved'}[dr[r['id']]['decision']],decision_gold=dr[r['id']]))
    assert len(cases)==12,('unexpected scenario names',sorted({r['scenario'] for r in ds}))
    jl(O/'cases/generation_inputs.jsonl',cases);jl(O/'cases/generation_references.jsonl',gold)
    from src.utils.llm import llm
    files=list((P/'src').rglob('*.py'))+[Path(__file__),P/'scripts/phase4_comparison.py',P/'scripts/verify_phase4_tasks.py',P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    proto=dict(date='2026-12-10',status='frozen_development_validation',source_hashes={str(p.relative_to(P)):file_sha(p) for p in files},input_hashes={str(p.relative_to(O)):file_sha(p) for p in (O/'cases').iterdir()},database_sha256=file_sha(DEFAULT_DB),model=llm.model_name,temperature=0,max_tokens=2048,max_retries=0,maximum_calls=60,fresh_planner_calls_max=24,generation_calls=36,oracle_tasks_in_generation=True,common_reader_prompt=READER,context_max_evidence=10,per_evidence_character_limit=1100,seed=20261210,human_labels=0,independent_test=False,no_training=True,notes=['Generation compares retrieval/verification with identical supplied subtasks; it does not measure end-to-end planning.','Old probes are regressions; fresh probes authored after prior errors but frozen before new predictions.','AI provisional references; numeric/citation checks do not replace human semantic review.','Controlled evidence only in isolated in-memory views.'])
    write(O/'protocol.json',proto)
    for p in files:
        dest=O/'frozen_source'/p.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    print('frozen',len(cases),'generation cases, 12 fresh probes, max 60 calls')

def verify():
    p=read(O/'protocol.json');assert file_sha(DEFAULT_DB)==p['database_sha256']
    assert all(file_sha(P/k)==v for k,v in p['source_hashes'].items())
    assert all(file_sha(O/k)==v for k,v in p['input_hashes'].items());return p

def offline():
    verify();g=get_evidence_gateway();service=EvidenceService();rs=[];hs=[];ds=[]
    rr={r['id']:r['relevant_ids'] for r in lines(OLD/'cases/retrieval_references.jsonl')}
    for r in lines(OLD/'cases/retrieval_inputs.jsonl'):
        d,b=service.text(r['card']);ids=[e['evidence_id'] for e in b['evidence']]
        rs.append(dict(id=r['id'],ids=ids,decision=d,metrics=retrieval_metrics(ids,rr[r['id']])))
    hr={r['id']:r['required_evidence_ids'] for r in lines(OLD/'cases/hybrid_references.jsonl')}
    for r in lines(OLD/'cases/hybrid_inputs.jsonl'):
        d1=service.resolve(r['numeric_task']['target'],r['numeric_task']['scope']);d2,b=service.text(r['text_task']);adopt=set()
        for d in [d1,d2]:
            if d['decision']=='adopt':adopt.update(d['selected_ids'])
        hs.append(dict(id=r['id'],adopted=sorted(adopt),complete=set(hr[r['id']])<=adopt))
    dr={r['id']:r['gold'] for r in lines(OLD/'cases/decision_references.jsonl')}
    for r in lines(OLD/'cases/decision_inputs.jsonl'):
        s=EvidenceService(gateway=CandidateView(g,r['inventory_ids']),fixture=r['fixture']);d=s.resolve(r['target'],r['scope']);ds.append(dict(id=r['id'],decision=d,score=score_decision(d,dr[r['id']])))
    old=next(r for r in lines(OLD/'results/task_runs.jsonl') if r['id']=='T4-06')
    calls=[r for r in lines(OLD/'results/task_model_calls.jsonl') if r['id']=='T4-06' and r.get('success')]
    from src.task_contract import compile_plan
    from verify_phase4_tasks import execute_native
    proposal=calls[-1]['tool_calls'][0]['args'];c=compile_plan(old['question'],proposal)
    st=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'])
    with contextlib.redirect_stdout(io.StringIO()):ex=execute_native(st,old['question'])
    jl(O/'results/retrieval_regression.jsonl',rs);jl(O/'results/hybrid_regression.jsonl',hs);jl(O/'results/decision_regression.jsonl',ds)
    write(O/'results/date_regression.json',dict(question=old['question'],compiled=c,execution=ex))
    report=dict(retrieval=dict(n=len(rs),recall_at_5=sum(r['metrics']['recall_at_5'] for r in rs)/len(rs),MRR=sum(r['metrics']['MRR'] for r in rs)/len(rs),failures=[r['id'] for r in rs if not r['metrics']['recall_at_5']]),hybrid=dict(n=len(hs),complete=sum(r['complete'] for r in hs)),decisions=aggregate(ds),date_actions=[d['status'] for d in ex['decisions']],date_attribute_recovered=any(d['status']=='evidence_attributes' for d in ex['decisions']))
    write(O/'results/regression_report.json',report);verify();print(json.dumps(report,ensure_ascii=False))

def payload(f,sid,registry):
    fields=['kind','admission_year','province','subject_track','major_norm','batch_raw','category_family','subject_req_raw','group_code','min_score','max_score','planned_count','title']
    data={k:f[k] for k in fields if f.get(k) is not None};text=f.get('text') or json.dumps(data,ensure_ascii=False)
    source=registry.get(f['source_id'],{})
    return dict(id=sid,fields=data,text=text[:1100],source=dict(url=f['source_url'],published_date=f.get('published_date'),role=source.get('role'),issuer=source.get('issuer')),authorized_relations=source.get('authorized_relations',[]),supersedes=f.get('supersedes',[]),current_effectiveness_verified=False)

def bm25_all(service,q,k):
    ids=list(service.facts);cs=[Counter(get_evidence_gateway().tokens(json.dumps({k:v for k,v in f.items() if k in ['kind','admission_year','province','subject_track','major_norm','min_score','planned_count','text','title']},ensure_ascii=False))) for f in service.facts.values()]
    df=Counter(t for c in cs for t in c);lens=[sum(c.values()) for c in cs];avg=sum(lens)/max(1,len(lens));tokens=set(get_evidence_gateway().tokens(q));sc=[]
    for fid,c,l in zip(ids,cs,lens):
        val=sum(math.log(1+(len(ids)-df[t]+.5)/(df[t]+.5))*c[t]*2.5/(c[t]+1.5*(.25+.75*l/max(avg,1))) for t in tokens if c[t])
        if val:sc.append((val,fid))
    return [fid for _,fid in sorted(sc,key=lambda x:(-x[0],x[1]))[:k]]

def context(case,config):
    g=get_evidence_gateway();view=CandidateView(g,case['inventory_ids']) if case['inventory_ids'] else g;s=EvidenceService(gateway=view,fixture=case['fixture']);ids=[];constraints=[]
    if config=='sparse_RAG':ids=bm25_all(s,case['question'],10)
    else:
        for t in case['tasks']:
            target=t['target'];scope=canon(t['scope'])
            if target in {'admission_min','planned_count'}:
                kind='score' if target=='admission_min' else 'plan'
                if config=='naive_dual':
                    # Official path uses actual read-only SQL; fixture path is its explicit in-memory equality view.
                    if not case['controlled'] and all(k in scope for k in ['year','province','subject_track','major']):
                        ids.extend(e['evidence_id'] for e in g.lookup(kind,year=int(scope['year']),province=scope['province'],subject_track=scope['subject_track'],major=scope['major'])['evidence'])
                    else:
                        for f in s.facts.values():
                            if f['kind']==kind and all(str(f.get({'year':'admission_year','major':'major_norm'}.get(k,k)))==str(v) for k,v in scope.items()):ids.append(f['id'])
                else:
                    d=s.resolve(target,scope);ids.extend(e['evidence_id'] for e in d.get('evidence',[]));constraints.append(dict(task=t['id'],decision=d['decision'],status=d['status'],missing_fields=d['missing_fields'],selected_ids=d['selected_ids']))
            else:
                card=dict(t,question=t['source_text'])
                if config=='naive_dual':ids.extend(e['evidence_id'] for e in g.retrieve_text(t['source_text']+' '+scope.get('major',''),k=5)['evidence'])
                else:
                    d,b=s.text(card);ids.extend(e['evidence_id'] for e in b['evidence']);constraints.append(dict(task=t['id'],decision=d['decision'],status=d['status'],missing_fields=d['missing_fields'],selected_ids=d['selected_ids']))
    ids=list(dict.fromkeys(ids))[:10];mapping={id:f'E{n:02d}' for n,id in enumerate(ids,1)}
    evidence=[payload(s.facts[id],mapping[id],s.registry) for id in ids]
    # Relation endpoints are remapped; no gold/scenario names or derived_from hints reach the reader.
    for e in evidence:
        e['supersedes']=[mapping[x] for x in e['supersedes'] if x in mapping]
        e['authorized_relations']=[dict(r,from_id=mapping.get(r.get('from_id')),to_id=mapping.get(r.get('to_id'))) for r in e['authorized_relations']]
    for c in constraints:c['selected_ids']=[mapping[id] for id in c['selected_ids'] if id in mapping]
    return dict(question=case['question'],tasks=case['tasks'],evidence=evidence,program_constraints=constraints),mapping

def generation():
    proto=verify();from src.utils.llm import llm
    from langchain_core.messages import SystemMessage,HumanMessage
    rows=[];rng=random.Random(proto['seed'])
    with (O/'results/generation_runs.jsonl').open('x',encoding='utf-8') as log:
        for case in lines(O/'cases/generation_inputs.jsonl'):
            order=['sparse_RAG','naive_dual','revised'];rng.shuffle(order)
            for config in order:
                ctx,mapping=context(case,config);start=time.perf_counter();row=dict(id=case['id'],config=config,context=ctx,id_mapping=mapping)
                try:
                    response=llm.invoke([SystemMessage(content=READER),HumanMessage(content=json.dumps(ctx,ensure_ascii=False))]);raw=response.content
                    row.update(raw=raw,usage=response.usage_metadata,reported_model=response.response_metadata.get('model_name'),elapsed_seconds=time.perf_counter()-start)
                    try:row['parsed']=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip()))
                    except Exception:row['parse_error']=True
                except Exception as exc:
                    row['error']=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None));log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush();print(json.dumps(dict(id=case['id'],config=config,error=row['error'])),flush=True);return
                log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush();rows.append(row);print(json.dumps(dict(id=case['id'],config=config,action=row.get('parsed',{}).get('action'),seconds=round(row['elapsed_seconds'],1))),flush=True)
    verify();print('generation complete',len(rows))

def live():
    proto=verify();from src.nodes import planner
    from src.utils.llm import llm
    from langchain_core.messages import HumanMessage
    from langchain_core.callbacks import BaseCallbackHandler
    from verify_phase4_tasks import execute_native
    calls=[];current={};fatal=[]
    class Tracker(BaseCallbackHandler):
        raise_error=True
        def on_chat_model_start(self,serialized,messages,*,run_id,**kw):
            if len(calls)>=24 or sum(c['id']==current['id'] for c in calls)>=2:raise RuntimeError('budget')
            calls.append(dict(id=current['id'],run_id=str(run_id),start=time.time()))
        def on_llm_end(self,response,*,run_id,**kw):
            r=next(c for c in calls if c['run_id']==str(run_id));m=response.generations[0][0].message;r.update(seconds=time.time()-r.pop('start'),raw=m.content,tool_calls=m.tool_calls,usage=m.usage_metadata)
        def on_llm_error(self,error,*,run_id,**kw):fatal.append(dict(type=type(error).__name__,status=getattr(error,'status_code',None)))
    planner.planner_chain=planner.planner_chain.with_config(dict(callbacks=[Tracker()]))
    with (O/'results/fresh_runs.jsonl').open('x',encoding='utf-8') as log:
        for row in lines(O/'cases/fresh_inputs.jsonl'):
            current['id']=row['id']
            with contextlib.redirect_stdout(io.StringIO()):
                r=planner.planner_node(dict(messages=[HumanMessage(content=row['question'])]));ex=execute_native(r,row['question'])
            row.update(compiled=r,execution=ex);log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush();print(json.dumps(dict(id=row['id'],targets=[c['target'] for c in r['task_contracts'].values() if c['role']=='requested'],issues=r['planning_validation']['remaining_issues'])),flush=True)
            if fatal:break
    jl(O/'results/fresh_model_calls.jsonl',calls);write(O/'results/fresh_status.json',dict(calls=len(calls),fatal=fatal));verify()

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');globals()[sys.argv[1]]()
