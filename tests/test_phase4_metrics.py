from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from phase4_comparison import score_decision,aggregate,retrieval_metrics,CandidateView,adapter,signature,run_variant
from src.evidence_adjudication import EvidenceService
from src.evidence_gateway import get_evidence_gateway
from phase3_controlled_fixtures import controlled_fixture,SCOPE,BASE

class Phase4MetricTests(unittest.TestCase):
    def test_wrong_evidence_scope_is_not_saved_by_a_matching_value(self):
        d=dict(decision='adopt',status='resolved',selected_ids=['wrong-year'],missing_fields=[],resolution={'assertion':dict(value='485',unit='分',operator='=')})
        gold=dict(decision='adopt',family='adopt',allowed_evidence_ids=['right'],assertion=dict(value='485',unit='分',operator='='))
        self.assertTrue(score_decision(d,gold)['wrong_adoption'])
    def test_refusing_everything_cannot_get_perfect_adoption_recall(self):
        d=dict(decision='unresolved',status='unresolved_metadata',selected_ids=[],missing_fields=[])
        gold=dict(decision='adopt',family='adopt',allowed_evidence_ids=['right'],assertion=dict(value='485',unit='分',operator='='))
        a=aggregate([dict(score=score_decision(d,gold))]);self.assertEqual(a['correct_adoption_recall'],0)
        self.assertIsNone(a['adoption_precision'])
    def test_missing_user_scope_and_unknown_evidence_are_different(self):
        d=dict(decision='unresolved',status='unresolved_metadata',selected_ids=[],missing_fields=[])
        gold=dict(decision='clarify',family='clarify',missing_fields=['province'])
        self.assertFalse(score_decision(d,gold)['strict_correct'])
    def test_numeric_unit_and_operator_must_match(self):
        d=dict(decision='adopt',status='resolved',selected_ids=['right'],missing_fields=[],resolution={'assertion':dict(value='1',unit='%',operator='=')})
        gold=dict(decision='adopt',family='adopt',allowed_evidence_ids=['right'],assertion=dict(value='1',unit='%',operator='<='))
        self.assertFalse(score_decision(d,gold)['strict_correct'])
    def test_fixed_precision_and_actual_context_precision_are_separate(self):
        r=retrieval_metrics(['right'],['right']);self.assertEqual(r['precision_at_5'],.2);self.assertEqual(r['context_precision'],1)
    def test_empty_retrieval_has_zero_recall_and_no_division_error(self):
        self.assertEqual(retrieval_metrics([],['right'])['recall_at_5'],0)
    def test_experiment_adapter_matches_native_before_ablation(self):
        g=get_evidence_gateway()
        for name in ['same_scope_conflict','unknown_province','certified_correction','different_batch','different_requirement','known_unknown_group']:
            s=EvidenceService(gateway=CandidateView(g,[BASE]),fixture=controlled_fixture(name))
            self.assertEqual(signature(s.resolve('admission_min',SCOPE)),signature(adapter(s,'admission_min',SCOPE)))
    def test_no_scope_really_removes_adapter_and_resolver_scope_checks(self):
        g=get_evidence_gateway();s=EvidenceService(gateway=CandidateView(g,[BASE]),fixture=controlled_fixture('different_batch'))
        self.assertEqual(s.resolve('admission_min',SCOPE)['decision'],'clarify')
        self.assertEqual(run_variant(s,'admission_min',SCOPE,'no_scope')['status'],'unresolved_conflict')
    def test_correction_ablation_does_not_change_the_candidate_inventory(self):
        g=get_evidence_gateway();s=EvidenceService(gateway=CandidateView(g,[BASE]),fixture=controlled_fixture('certified_correction'));ids=set(s.facts)
        a=run_variant(s,'admission_min',SCOPE,'full');b=run_variant(s,'admission_min',SCOPE,'no_corrections')
        self.assertEqual(a['decision'],'adopt');self.assertEqual(b['status'],'unresolved_conflict');self.assertEqual(set(s.facts),ids)

if __name__=='__main__':unittest.main()
