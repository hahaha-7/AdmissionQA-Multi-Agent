"""Frozen diagnostic comparisons, not formal independent QA accuracy."""
from pathlib import Path
import argparse,json,sys,time,random,platform,importlib.metadata
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from src.evidence_gateway import get_evidence_gateway,file_sha,DEFAULT_DB
from src.evidence_adjudication import EvidenceService,render_decision
from phase4_comparison import CONFIGS,CandidateView,run_variant,adapter,signature,score_decision,aggregate,retrieval_metrics
from phase4_dataset import decision_cases,retrieval_cases,hybrid_cases,task_cases,digest
P=Path(__file__).resolve().parents[1];DEFAULT=P/'reports/phase4_validation_20261210_01'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def write(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def jsonl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')

def prepare(out):
    cases=out/'cases';cases.mkdir();(out/'results').mkdir()
    ds=decision_cases();rs=retrieval_cases();hs=hybrid_cases(rs);ts=task_cases()
    for name,rows,key in [('decision',ds,'gold'),('retrieval',rs,'relevant_ids'),('hybrid',hs,'required_evidence_ids'),('task',ts,'expected')]:
        jsonl(cases/(name+'_inputs.jsonl'),[{k:v for k,v in r.items() if k!=key} for r in rows])
        jsonl(cases/(name+'_references.jsonl'),[dict(id=r['id'],**{key:r[key]},source='AI_provisional_not_human') for r in rows])
    write(out/'configs.json',dict(decision_variants=CONFIGS,retrieval_variants=['BM25_all_text','BM25_kind_only','native_type_scope'],
        hybrid_variants=['SQL_only','text_only','dual_channel'],task_variants=['legacy_keyword_on_same_compiled_tasks','typed_contract'],
        restrictions=['No baseline is represented as a complete LLM-RAG system.',
            'Candidate-given decision panel does not measure retrieval or language understanding.',
            'Task comparison shares the same model proposals and compiled conditions, isolating dispatch diagnostics.',
            'All rendered diagnostic decisions use the same render_decision; none are scored by prose style.']))
    source_paths=list((P/'src').rglob('*.py'))+[P/'scripts'/n for n in ['phase4_dataset.py','phase4_comparison.py','verify_phase4.py','verify_phase4_tasks.py']]+[P/'tests/test_phase4_metrics.py',P/'experiments/admissions_qa/algorithm/conflict_resolver.py']
    from src.utils.llm import llm
    protocol=dict(date='2026-12-10',status='frozen_AI_development_diagnostic_experiment',case_counts=dict(decisions=len(ds),retrieval=len(rs),hybrid=len(hs),live_tasks=len(ts)),
        source_sha256={str(p):file_sha(p) for p in source_paths},input_sha256={str(p.relative_to(out)):file_sha(p) for p in cases.iterdir()},configs_sha256=file_sha(out/'configs.json'),
        official_database_sha256=file_sha(DEFAULT_DB),model=dict(requested_model=llm.model_name,temperature=llm.temperature,max_tokens=llm.max_tokens,max_retries=llm.max_retries),
        request_budget=2*len(ts),requests_per_question_maximum=2,config_shuffle_seed=20261210,
        human_verified_questions=0,independent_test=False,method_retuning_after_results=False,new_training=0,
        gold_labels_passed_to_methods=False,offline_generation_model_calls=0,final_QA_accuracy_claimed=False,
        environment=dict(python=platform.python_version(),packages={p:importlib.metadata.version(p) for p in ['pydantic','langgraph','langchain-deepseek']}),
        metrics_notes=['Strict decision correctness requires correct action, family, value/unit/operator and allowable provenance; clarification requires correct fields.',
            'Adoption precision and correct-adoption recall/coverage are both reported; always refusing cannot earn full score.',
            'Precision@5 has fixed denominator 5; context precision uses actual returned length.',
            'Small AI/controlled probes support mechanism diagnostics, not population significance or algorithm originality.'])
    write(out/'protocol.json',protocol)
    for path in source_paths:
        dest=out/'frozen_source'/path.relative_to(P);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
    print(json.dumps(dict(status='prepared',counts=protocol['case_counts'],model=protocol['model'],request_budget=protocol['request_budget']),ensure_ascii=False))

def verify(out):
    p=read(out/'protocol.json')
    assert all(file_sha(Path(path))==sha for path,sha in p['source_sha256'].items()),'source changed after freeze'
    assert all(file_sha(out/path)==sha for path,sha in p['input_sha256'].items()),'input/reference changed after freeze'
    assert file_sha(out/'configs.json')==p['configs_sha256']
    assert file_sha(DEFAULT_DB)==p['official_database_sha256']
    return p

def offline(out):
    proto=verify(out);g=get_evidence_gateway();refs={r['id']:r['gold'] for r in lines(out/'cases/decision_references.jsonl')}
    rows=[];rng=random.Random(proto['config_shuffle_seed'])
    with (out/'results/decision_runs.jsonl').open('x',encoding='utf-8') as log:
        for case in lines(out/'cases/decision_inputs.jsonl'):
            service=EvidenceService(gateway=CandidateView(g,case['inventory_ids']),fixture=case['fixture'])
            inventory_hash=digest(dict(facts=service.facts,registry=service.registry))
            native=service.resolve(case['target'],case['scope']);replica=adapter(service,case['target'],case['scope'])
            assert signature(native)==signature(replica),'experiment adapter diverges from frozen native: '+case['id']
            order=list(CONFIGS);rng.shuffle(order)
            for config in order:
                start=time.perf_counter();d=run_variant(service,case['target'],case['scope'],config);elapsed=(time.perf_counter()-start)*1000
                assert digest(dict(facts=service.facts,registry=service.registry))==inventory_hash
                d.setdefault('controlled',service.controlled)
                r=dict(id=case['id'],scenario=case['scenario'],target=case['target'],controlled=case['controlled'],config=config,
                    input_inventory_sha256=inventory_hash,decision=d,answer=render_decision(d),local_rule_ms=elapsed,score=score_decision(d,refs[case['id']]))
                log.write(json.dumps(r,ensure_ascii=False)+'\n');rows.append(r)
    summary={config:aggregate([r for r in rows if r['config']==config]) for config in CONFIGS}
    byscenario={scenario:{config:aggregate([r for r in rows if r['scenario']==scenario and r['config']==config]) for config in CONFIGS} for scenario in sorted({r['scenario'] for r in rows})}
    write(out/'results/decision_report.json',dict(summary=summary,by_scenario=byscenario,pairs=len(rows),native_adapter_equivalent_on_all_cases=True,
        same_candidate_inventory_all_variants=True,method_parameters_frozen=True,human_verified=False,independent_test=False))
    service=EvidenceService();rr=[];reference={r['id']:r['relevant_ids'] for r in lines(out/'cases/retrieval_references.jsonl')}
    with (out/'results/retrieval_runs.jsonl').open('x',encoding='utf-8') as log:
        for row in lines(out/'cases/retrieval_inputs.jsonl'):
            card=row['card'];query=card['source_text']+('\n所问专业：'+card['scope']['major'] if card['target']=='major_profile' else '')
            kind='major_profile' if card['target']=='major_profile' else 'charter_clause'
            bundles=dict(BM25_all_text=g.retrieve_text(query,k=5),BM25_kind_only=g.retrieve_text(query,k=5,kind=kind),native_type_scope=service.text(card)[1])
            for config,bundle in bundles.items():
                ids=[e['evidence_id'] for e in bundle['evidence']];r=dict(id=row['id'],config=config,returned_ids=ids,metrics=retrieval_metrics(ids,reference[row['id']]))
                log.write(json.dumps(r,ensure_ascii=False)+'\n');rr.append(r)
    rsummary={}
    for config in ['BM25_all_text','BM25_kind_only','native_type_scope']:
        selected=[r for r in rr if r['config']==config]
        rsummary[config]={metric:sum(r['metrics'][metric] for r in selected)/len(selected) for metric in ['recall_at_5','MRR','precision_at_5','context_precision','returned']}
        rsummary[config]['zero_recall_cases']=[r['id'] for r in selected if r['metrics']['recall_at_5']==0]
    write(out/'results/retrieval_report.json',dict(n=18,summary=rsummary,scope='retrieval_only_not_LLM_RAG_answer_accuracy',human_verified=False))
    hr=[];href={r['id']:r['required_evidence_ids'] for r in lines(out/'cases/hybrid_references.jsonl')}
    with (out/'results/hybrid_runs.jsonl').open('x',encoding='utf-8') as log:
        for row in lines(out/'cases/hybrid_inputs.jsonl'):
            for config in ['SQL_only','text_only','dual_channel']:
                raw_ids=set();adopted=set();decisions=[]
                if config!='text_only':
                    t=row['numeric_task'];s=t['scope'];bundle=g.lookup('score' if t['target']=='admission_min' else 'plan',year=int(s['year']),province=s['province'],subject_track=s['subject_track'],major=s['major'])
                    raw_ids.update(e['evidence_id'] for e in bundle['evidence']);d=service.resolve(t['target'],s);decisions.append(d)
                    if d['decision']=='adopt':adopted.update(d['selected_ids'])
                if config!='SQL_only':
                    d,bundle=service.text(row['text_task']);decisions.append(d);raw_ids.update(e['evidence_id'] for e in bundle['evidence'])
                    if d['decision']=='adopt':adopted.update(d['selected_ids'])
                gold=set(href[row['id']]);r=dict(id=row['id'],config=config,raw_evidence_ids=sorted(raw_ids),adopted_ids=sorted(adopted),
                    raw_coverage=len(raw_ids&gold)/len(gold),adopted_coverage=len(adopted&gold)/len(gold),complete=gold<=adopted,
                    answer='\n'.join(render_decision(d) for d in decisions),oracle_tasks_given=True)
                log.write(json.dumps(r,ensure_ascii=False)+'\n');hr.append(r)
    hsummary={c:dict(n=12,complete=sum(r['complete'] for r in hr if r['config']==c),
        mean_raw_coverage=sum(r['raw_coverage'] for r in hr if r['config']==c)/12,
        mean_adopted_coverage=sum(r['adopted_coverage'] for r in hr if r['config']==c)/12,
        incomplete_cases=[r['id'] for r in hr if r['config']==c and not r['complete']]) for c in ['SQL_only','text_only','dual_channel']}
    write(out/'results/hybrid_report.json',dict(summary=hsummary,oracle_tasks_given=True,scope='required_evidence_coverage_not_final_answer_accuracy',human_verified=False))
    verify(out)
    print(json.dumps(dict(status='offline_comparisons_complete',decisions=summary,retrieval=rsummary,hybrid=hsummary),ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','offline','tasks']);p.add_argument('--output-dir',type=Path,default=DEFAULT);a=p.parse_args()
    if a.mode=='prepare':prepare(a.output_dir.resolve())
    elif a.mode=='offline':offline(a.output_dir.resolve())
    else:
        from verify_phase4_tasks import run
        run(a.output_dir.resolve())
