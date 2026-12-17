"""Append-only recovery of relation serialization, no method/labels changed."""
import revision_cycle as r
import json,time,re,random,sys
from pathlib import Path

def run():
    r.verify();previous=r.lines(r.O/'results/generation_runs.jsonl');done={(x['id'],x['config']) for x in previous}
    amendment=dict(reason='Runner failed before an API call while serializing authorized relation tuple as dict.',change='Normalize tuple (relation,from_id,to_id) to the same explicit relation dict before existing ID mapping. No source, scorer, method or gold changes.',completed_calls_preserved=len(previous),extra_repeated_calls=0,maximum_remaining_calls=6,script_sha256=r.file_sha(Path(__file__)),original_protocol_sha256=r.file_sha(r.O/'protocol.json'),label_access_before_resumption=False)
    r.write(r.O/'serialization_amendment.json',amendment)
    original=r.payload
    def payload(*args):
        e=original(*args);e['authorized_relations']=[dict(relation=x[0],from_id=x[1],to_id=x[2]) if isinstance(x,list) else x for x in e['authorized_relations']];return e
    r.payload=payload
    from src.utils.llm import llm
    from langchain_core.messages import SystemMessage,HumanMessage
    rng=random.Random(20261210);count=0
    with (r.O/'results/generation_resume.jsonl').open('x',encoding='utf-8') as log:
        for case in r.lines(r.O/'cases/generation_inputs.jsonl'):
            order=['sparse_RAG','naive_dual','revised'];rng.shuffle(order)
            for config in order:
                if (case['id'],config) in done:continue
                assert count<6;ctx,mapping=r.context(case,config);count+=1;start=time.perf_counter();row=dict(id=case['id'],config=config,context=ctx,id_mapping=mapping)
                try:
                    response=llm.invoke([SystemMessage(content=r.READER),HumanMessage(content=json.dumps(ctx,ensure_ascii=False))]);raw=response.content
                    row.update(raw=raw,usage=response.usage_metadata,elapsed_seconds=time.perf_counter()-start,reported_model=response.response_metadata.get('model_name'))
                    try:row['parsed']=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip()))
                    except Exception:row['parse_error']=True
                except Exception as exc:
                    row['error']=dict(type=type(exc).__name__,status=getattr(exc,'status_code',None));log.write(json.dumps(row,ensure_ascii=False)+'\n');return
                log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush();print(json.dumps(dict(id=case['id'],config=config,action=row.get('parsed',{}).get('action'))),flush=True)
    r.verify()
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');run()
