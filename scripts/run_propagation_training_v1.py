"""Freeze, train, select on development only, then predict before opening check labels."""
from pathlib import Path
import sys,json,time,hashlib,collections
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from reports.propagation_aware_v1 import core,data
import numpy as np
OUT=ROOT/'reports/propagation_training_20261211_01'
SEEDS=[0,1,2];STRENGTHS=[0.,1.,3.]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def jl(p,rows):
    with p.open('x',encoding='utf-8') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')

def freeze():
    OUT.mkdir(exist_ok=True);assert not any(OUT.iterdir()),'experiment directory already contains files'
    for split,n,seed in [('train',162,71),('development',54,137),('frozen_check',81,251)]:
        qs,refs=data.build(split,n,seed);assert len({q['question'] for q in qs})==n
        jl(OUT/(split+'_inputs.jsonl'),qs);jl(OUT/(split+'_references.jsonl'),refs)
    protected=[ROOT/'reports/condition_followup_20261211_01',ROOT/'reports/unified_comparison_20261211_01/continuation_01']
    files=[Path(__file__),ROOT/'reports/propagation_aware_v1/core.py',ROOT/'reports/propagation_aware_v1/data.py',ROOT/'tests/test_propagation_aware_v1.py',ROOT/'reports/condition_fragments_v1/core.py',ROOT/'reports/condition_fragments_v1/schema.py',ROOT/'experiments/admissions_qa/evidence/official_knowledge.sqlite']+list(OUT.glob('*.jsonl'))
    for directory in protected:files+=list(directory.glob('*.json'))+list(directory.glob('*.jsonl'))
    write(OUT/'protocol.json',dict(date='2026-12-11',files={str(p):sha(p) for p in files},seeds=SEEDS,strength_grid=STRENGTHS,l2=.05,models=list(core.MODES),candidate_assignments=27,feature_dimension=core.DIM,base_model='shared linear hashed lexical features; no LLM or pretrained encoder',selection='For each seed and joint objective, select strength by development terminal exact, then downstream cost, then lower strength. No check labels opened during selection.',scope='Controlled candidate-given task role/root attachment/bridge-source selection; no field-specific override prediction or natural-language extraction claim.',counts=dict(train=162,development=54,frozen_check=81),AI_generated=True,new_human_reviewers=0,API_calls=0,novelty_confirmed=False,known_prior='Loss-augmented conditional likelihood, structured costs and worklist closure are established techniques. New candidate question is downstream admissions-task cost, not those generic algorithms.'))
    print('frozen 162 train / 54 development / 81 controlled check; 27 shared graph candidates')
def verify():
    p=read(OUT/'protocol.json');bad=[f for f,h in p['files'].items() if sha(Path(f))!=h]
    if bad:raise ValueError('frozen file changed:'+str(bad[:4]))

def metrics(preds,blocks):
    costs=[core.output_cost(p['prediction'],b['gold_prediction']) for p,b in zip(preds,blocks)]
    impact=[core.raw_impact(p['prediction'],b['gold_prediction']) for p,b in zip(preds,blocks)]
    wrong_execute=overclarify=0
    for p,b in zip(preds,blocks):
        for a,g in zip(p['prediction']['tasks'],b['gold_prediction']['tasks']):
            if a['role']=='requested' and a['action']=='execute' and (g['role']!='requested' or a['scope']!=g['scope'] or g['action']!='execute'):wrong_execute+=1
            if a['role']=='requested' and a['action']=='clarify' and (g['role']!='requested' or a['scope']!=g['scope'] or g['action']!='clarify'):overclarify+=1
    return dict(n=len(blocks),graph_exact=sum(tuple(p['assignment'])==b['gold'] for p,b in zip(preds,blocks)),terminal_exact=sum(core.signature(p['prediction'])==core.signature(b['gold_prediction']) for p,b in zip(preds,blocks)),mean_downstream_cost=float(np.mean(costs)),affected_tasks=sum(impact),wrong_execute_tasks=wrong_execute,inappropriate_clarifications=overclarify)

def train():
    verify();trq=lines(OUT/'train_inputs.jsonl');trg=lines(OUT/'train_references.jsonl');dvq=lines(OUT/'development_inputs.jsonl');dvg=lines(OUT/'development_references.jsonl')
    train_blocks=[core.prepare(q,r) for q,r in zip(trq,trg)];dev_blocks=[core.prepare(q,r) for q,r in zip(dvq,dvg)];models=[];trials=[]
    for seed in SEEDS:
        for mode in core.MODES:
            options=[]
            for strength in ([0.] if mode=='independent' else STRENGTHS):
                start=time.perf_counter();model=core.fit(train_blocks,mode,seed,strength);seconds=time.perf_counter()-start
                predictions=[core.decode(q,b,model) for q,b in zip(dvq,dev_blocks)];score=metrics(predictions,dev_blocks);options.append((model,score));trials.append(dict(seed=seed,mode=mode,strength=strength,development=score,converged=model['converged'],seconds=seconds))
                print(json.dumps(dict(seed=seed,mode=mode,strength=strength,dev_exact=score['terminal_exact'],dev_n=score['n'],converged=model['converged']),ensure_ascii=False),flush=True)
            chosen=min(options,key=lambda x:(-x[1]['terminal_exact'],x[1]['mean_downstream_cost'],x[0]['strength']))
            models.append(dict(model=chosen[0],development=chosen[1]))
    write(OUT/'training_trials.json',trials);write(OUT/'selected_models.json',models);verify()

def check():
    verify();models=read(OUT/'selected_models.json');inputs=lines(OUT/'frozen_check_inputs.jsonl');predictions=[]
    # Candidate generation, graph outputs and decoding below cannot see check references.
    for item in inputs:
        block=core.prepare(item)
        for selected in models:
            model=selected['model'];start=time.perf_counter();p=core.decode(item,block,model);predictions.append(dict(id=item['id'],seed=model['seed'],mode=model['mode'],strength=model['strength'],assignment=p['assignment'],prediction=p['prediction'],decoding_ms=(time.perf_counter()-start)*1000))
        p=core.cue_rules(item,block);predictions.append(dict(id=item['id'],seed=None,mode='explicit_cue_rules',assignment=p['assignment'],prediction=p['prediction']))
    jl(OUT/'check_predictions.jsonl',predictions)
    # References are opened only after all final predictions are saved.
    refs=lines(OUT/'frozen_check_references.jsonl');blocks=[core.prepare(q,r) for q,r in zip(inputs,refs)];scores=[]
    for model in models:
        m=model['model'];rs=[r for r in predictions if r['mode']==m['mode'] and r['seed']==m['seed']];scores.append(dict(seed=m['seed'],mode=m['mode'],strength=m['strength'],converged=m['converged'],**metrics(rs,blocks)))
    rules=[p for p in predictions if p['mode']=='explicit_cue_rules'];scores.append(dict(seed=None,mode='explicit_cue_rules',**metrics(rules,blocks)))
    write(OUT/'check_report.json',dict(scores=scores,AI_controlled_candidate_given=True,human_verified=False,real_consultation_count=0,end_to_end_QA_accuracy=False,reference_graph_candidates_included_by_construction=True,test_labels_not_used_by_decoder=True,per_seed_independent_trials_not_independent_datasets=True))
    print(json.dumps(scores,ensure_ascii=False,indent=2));verify()

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['freeze','train','check']);a=ap.parse_args();globals()[a.stage]()
