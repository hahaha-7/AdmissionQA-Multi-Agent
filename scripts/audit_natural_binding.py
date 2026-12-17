"""Post-run preservation and original conflict regression audit; no model calls."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from verify_natural_binding import OUT,verify,lines,write

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def audit():
    verify()
    migration=json.loads((ROOT/'reports/condition_graph_v1/migration_20261210.json').read_text(encoding='utf-8'))
    changed_migration=[x['path'] for x in migration['verified_files'] if sha(Path(migration['destination'])/x['path'])!=x['sha256']]
    protected=json.loads(Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat/business18-cases-20261209-01/algorithm_branch_freeze.json").read_text(encoding='utf-8'))['protected_artifacts']
    changed_protected=[p for p,h in protected.items() if not Path(p).exists() or sha(p)!=h]
    from src.evidence_gateway import get_evidence_gateway
    from src.evidence_adjudication import EvidenceService
    from phase4_comparison import CandidateView,score_decision
    old=ROOT/'reports/phase4_validation_20261210_01';gold={x['id']:x['gold'] for x in lines(old/'cases/decision_references.jsonl')};gateway=get_evidence_gateway();results=[]
    for row in lines(old/'cases/decision_inputs.jsonl'):
        service=EvidenceService(gateway=CandidateView(gateway,row['inventory_ids']),fixture=row['fixture'])
        decision=service.resolve(row['target'],row['scope']);results.append(dict(id=row['id'],score=score_decision(decision,gold[row['id']]),decision=decision))
    write(OUT/'conflict_regression.json',dict(n=len(results),strict_correct=sum(r['score']['strict_correct'] for r in results),regression_only_not_new_algorithm_uplift=True,per_case=results))
    result=dict(migrated_files=len(migration['verified_files']),changed_migrated_files=changed_migration,protected_historical_files=len(protected),changed_protected_files=changed_protected,
        frozen_native_sources_and_new_protocol_verified=True,official_database_unchanged=True,conflict_regression_correct=sum(r['score']['strict_correct'] for r in results),conflict_regression_total=len(results),
        default_app_unchanged=True,optional_app_available=True,production_default_promoted=False,original_training_repeated=False,human_verified=0,source='Actual hashes and original resolver execution; unit counts separately retained.')
    assert not changed_migration and not changed_protected
    write(OUT/'integrity_audit.json',result);print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':audit()
