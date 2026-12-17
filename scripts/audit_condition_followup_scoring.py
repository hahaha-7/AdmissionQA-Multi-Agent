"""Add an auditable alias-normalized view; retain all frozen raw scores."""
from pathlib import Path
import sys,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_condition_followup as r

def main():
    r.verify()
    from src.evidence_adjudication import canon
    amendment=dict(reason='Native fallback cards retain 历史类/物理类 while fragment graphs use 历史/物理; raw string comparison incorrectly penalizes equivalent subject labels.',scope='Apply existing frozen canon() to predicted and reference scope only. Do not remove extra fields, change targets/actions/relations, or alter predictions/references.',preserve_original_evaluation=True,source_function='src.evidence_adjudication.canon',source_sha256=r.sha(r.ROOT/'src/evidence_adjudication.py'),source_and_predictions_unchanged=True,new_model_calls=0)
    r.write(r.OUT/'scoring_amendment.json',amendment)
    records=[];summary={}
    for split in ['development','frozen_expression_check']:
        refs={x['id']:x for x in r.lines(r.OUT/(split+'_references.jsonl'))};old=r.read(r.OUT/(split+'_live/evaluation.json'));rows=[]
        for row in r.lines(r.OUT/(split+'_live/predictions.jsonl')):
            for mode,item in row['modes'].items():
                pred=item['prediction']
                if pred is None:
                    reverse={'ready':'execute','needs_clarification':'clarify','needs_review':'review','skip':'skip'}
                    pred=dict(tasks=[dict(target=c['target'],scope=c['scope'],role=c['role'],action=reverse.get(c['status'],'review'),missing_fields=c.get('missing_fields',[])) for c in item['state']['task_contracts'].values()])
                pred=copy.deepcopy(pred);ref=copy.deepcopy(refs[row['id']])
                for t in pred['tasks']:t['scope']=canon(t['scope'])
                for t in ref['expected']:t['scope']=canon(t['scope'])
                raw=next(x['binding'] for x in old['per_question'] if x['id']==row['id'] and x['mode']==mode)
                normalized=r.binding_score(pred,ref);rows.append(dict(id=row['id'],mode=mode,binding=normalized));records.append(dict(split=split,id=row['id'],mode=mode,original=raw,normalized=normalized))
        summary[split]={m:r.summarize(rows,m) for m in r.MODES}
    r.write(r.OUT/'canonical_binding_audit.json',dict(summary=summary,per_question=records,model_calls=0,original_metrics_unchanged=True))
    assert canon({'subject_track':'物理类'})==canon({'subject_track':'物理'})
    assert canon({'year':'2024'})!=canon({'year':'2025'})
    assert canon({'major':'专业英语'})!=canon({'major':'英语'})
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
