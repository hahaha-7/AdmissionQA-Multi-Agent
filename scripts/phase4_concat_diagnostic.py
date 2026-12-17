"""Post-hoc candidate-coverage diagnostic; no answer/model performance claim."""
from pathlib import Path
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_phase4 import DEFAULT,verify,lines,write
from src.evidence_gateway import get_evidence_gateway,file_sha
from src.evidence_adjudication import card_scope,profile_entities

def prepare(out):
    verify(out)
    write(out/'concat_protocol.json',dict(posthoc_diagnostic=True,initiated_after_main_results_inspected=True,
        reason='Channel removal alone does not compare typed dual retrieval with simple SQL plus unfiltered BM25 concatenation.',
        unchanged_same_12_cases=True,no_method_or_label_changes=True,LLM_API_calls=0,
        primary_metric='raw_required_evidence_coverage_not_answer_accuracy',
        context_precision_definition='annotated-relevant candidates / number of actual unique candidates; not a proof every other candidate is false',
        source_sha256=file_sha(Path(__file__)),input_sha256=file_sha(out/'cases/hybrid_inputs.jsonl'),
        reference_sha256=file_sha(out/'cases/hybrid_references.jsonl'),native_results_sha256=file_sha(out/'results/hybrid_runs.jsonl')))

def run(out):
    verify(out);p=json.loads((out/'concat_protocol.json').read_text(encoding='utf-8'))
    assert p['source_sha256']==file_sha(Path(__file__))
    for key,file in [('input_sha256','cases/hybrid_inputs.jsonl'),('reference_sha256','cases/hybrid_references.jsonl'),('native_results_sha256','results/hybrid_runs.jsonl')]:assert file_sha(out/file)==p[key]
    g=get_evidence_gateway();refs={r['id']:set(r['required_evidence_ids']) for r in lines(out/'cases/hybrid_references.jsonl')}
    native={r['id']:r for r in lines(out/'results/hybrid_runs.jsonl') if r['config']=='dual_channel'};results=[]
    for row in lines(out/'cases/hybrid_inputs.jsonl'):
        t=row['numeric_task'];s=t['scope'];numeric=g.lookup('score' if t['target']=='admission_min' else 'plan',year=int(s['year']),province=s['province'],subject_track=s['subject_track'],major=s['major'])
        c=row['text_task'];query=c['source_text']+('\n所问专业：'+c['scope']['major'] if c['target']=='major_profile' else '')
        text=g.retrieve_text(query,k=5)
        ids={e['evidence_id'] for e in numeric['evidence']+text['evidence']}
        for config,pool in [('naive_SQL_plus_BM25_concat',ids),('frozen_native_dual',set(native[row['id']]['raw_evidence_ids']))]:
            gold=refs[row['id']];text_scope=card_scope(c)
            year_mismatch=[id for id in pool if g.facts[id]['kind'] in {'charter_clause','major_profile'} and text_scope.get('year') and g.facts[id].get('admission_year') is not None and str(g.facts[id]['admission_year'])!=text_scope['year']]
            profile_mismatch=[id for id in pool if c['target']=='major_profile' and g.facts[id]['kind']=='major_profile' and text_scope['major'] not in profile_entities(g.facts[id])]
            results.append(dict(id=row['id'],config=config,evidence_ids=sorted(pool),coverage=len(pool&gold)/len(gold),complete=gold<=pool,
                annotated_context_precision=len(pool&gold)/len(pool) if pool else 0,candidate_count=len(pool),
                text_year_mismatch_ids=year_mismatch,profile_entity_mismatch_ids=profile_mismatch))
    with (out/'results/concat_diagnostic_runs.jsonl').open('x',encoding='utf-8') as f:
        for row in results:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    summary={}
    for config in ['naive_SQL_plus_BM25_concat','frozen_native_dual']:
        rs=[r for r in results if r['config']==config]
        summary[config]=dict(n=len(rs),complete=sum(r['complete'] for r in rs),mean_coverage=sum(r['coverage'] for r in rs)/len(rs),
            mean_annotated_context_precision=sum(r['annotated_context_precision'] for r in rs)/len(rs),
            mean_candidate_count=sum(r['candidate_count'] for r in rs)/len(rs),text_year_mismatch_count=sum(len(r['text_year_mismatch_ids']) for r in rs),
            profile_entity_mismatch_count=sum(len(r['profile_entity_mismatch_ids']) for r in rs))
    write(out/'results/concat_diagnostic_report.json',dict(posthoc=True,summary=summary,LLM_API_calls=0,
        interpretation='Same input questions, snapshot and top-k BM25. Candidate precision/coverage tradeoff, not full-system or LLM answer correctness. No cases were dropped.'))
    verify(out);print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','run']);p.add_argument('--output-dir',type=Path,default=DEFAULT);a=p.parse_args()
    prepare(a.output_dir) if a.mode=='prepare' else run(a.output_dir)
