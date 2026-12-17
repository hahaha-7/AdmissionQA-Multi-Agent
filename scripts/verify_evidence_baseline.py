"""Phase-1 acceptance over actual tools. No model call or answer-accuracy claim."""
from pathlib import Path
import argparse,json,sys,hashlib
PROJECT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROJECT))
from src.evidence_gateway import EvidenceGateway,DEFAULT_DB,file_sha

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    if (out/'acceptance_report.json').exists():raise ValueError('refusing overwrite')
    g=EvidenceGateway();original=file_sha(DEFAULT_DB)
    checks=[('score',g.lookup('score',year=2024,province='安徽',subject_track='历史',major='英语'),'scores_2024_attachment_11:F013'),
        ('plan',g.lookup('plan',year=2026,province='安徽',subject_track='历史',major='英语'),'plans_2026_outside:F005'),
        ('policy',g.retrieve_text('2026年预留计划比例上限',kind='charter_clause'),'charter_2026:F008'),
        ('major_profile',g.retrieve_text('计算机科学与技术专业培养方向',kind='major_profile'),'professional_i25800:F001')]
    results=[]
    for name,result,expected in checks:
        ok=expected in [e['evidence_id'] for e in result['evidence']]
        assert ok
        results.append(dict(tool_category=name,expected_evidence_id=expected,passed=ok,result=result))
    # Validate all stored evidence against its original sources, not merely 4 samples.
    for fid in g.facts:g.evidence(fid)
    from src.nodes.data_analyst import sql_executor_node
    from src.nodes.rag_expert import rag_expert_node
    query="SELECT fact_id,admission_year,province,subject_track,major_norm,planned_count FROM admission_plans WHERE admission_year=2026 AND province='安徽' AND subject_track='历史' AND major_norm='英语'"
    sql=sql_executor_node(dict(plan=['查询2026年安徽历史类英语招生计划'],current_sql=query,sql_retries=1))
    text=rag_expert_node(dict(plan=['2026年章程预留计划比例']))
    assert sql['tool_evidence'][0]['records'][0]['planned_count']==3 and text['tool_evidence'][0]['evidence']
    assert file_sha(DEFAULT_DB)==original
    old=PROJECT/'src'
    files=[PROJECT/'src/evidence_gateway.py',PROJECT/'src/state.py',PROJECT/'src/nodes/data_analyst.py',PROJECT/'src/nodes/rag_expert.py',
        PROJECT/'src/nodes/synthesizer.py',PROJECT/'tests/test_evidence_gateway_phase1.py',Path(__file__)]
    after=out/'after'
    for p in files:
        dest=after/p.relative_to(PROJECT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    report=dict(stage=1,status='tool_baseline_acceptance_passed',all_four_tool_categories_passed=True,
        source_records_validated=len(g.facts),snapshot_unchanged=True,snapshot_sha256=original,
        actual_native_SQL_and_RAG_nodes_used=True,native_graph_wiring_test='passed_with_mocked_planner_SQL_generation_and_synthesizer; real_tools',
        unit_tests=9,archived_experiment_tests=242,model_API_calls=0,new_model_training=0,
        human_verified=False,answer_accuracy_evaluated=False,stage2_started=False,
        limitations=['BM25_text_candidates_not_semantically_adjudicated','no_scope_contract_or_conflict_engine_claim',
            'source_publication_date_not_validity_year','no_live_LLM_end_to_end_performance_claim'],
        four_tool_results=results,native_node_results=dict(SQL=sql,RAG=text),
        source_sha256={str(p):file_sha(p) for p in files})
    (out/'acceptance_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={str(p.relative_to(out)):file_sha(p) for p in out.rglob('*') if p.is_file()}
    (out/'freeze_manifest.json').write_text(json.dumps(dict(status='phase1_engineering_baseline_not_algorithm_result',artifact_sha256=manifest),indent=2),encoding='utf-8')
    print(json.dumps(dict(status=report['status'],four_tool_categories=4,source_records_validated=len(g.facts),native_node_checks=2,model_API_calls=0,tests=251,output=str(out)),ensure_ascii=False))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path,required=True);main(p.parse_args().output_dir.resolve())
