import unittest,sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from propagation_pressure_data import build
from propagation_pressure_diagnostics import sequence_score,requested,diagnose,candidates
from reports.condition_fragments_v1.core import infer

class PressureDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.qs,cls.refs=build()
    def test_all_24_reference_graphs_match_manual_expected_order(self):
        self.assertEqual(len(self.refs),24)
        for r in self.refs:self.assertTrue(sequence_score(requested(infer(r['graph'])),r['expected'])['ordered_exact'])
    def test_aliases_are_normalized_before_comparison(self):
        a=[dict(id='t',target='admission_min',scope={'subject_track':'历史类'},action='clarify',missing_fields=['year'])];b=[dict(a[0],scope={'subject_track':'历史'})]
        self.assertTrue(sequence_score(a,b)['ordered_exact'])
    def test_swapping_two_peoples_conditions_is_not_hidden_by_multiset(self):
        a=[dict(id='x',target='admission_min',scope={'major':'英语'},action='execute',missing_fields=[]),dict(id='y',target='admission_min',scope={'major':'工商管理'},action='execute',missing_fields=[])];s=sequence_score(list(reversed(a)),a)
        self.assertFalse(s['ordered_exact']);self.assertTrue(s['multiset_exact'])
    def test_omission_does_not_shift_all_following_tasks(self):
        r=self.refs[0];a=requested(infer(r['graph']));s=sequence_score(a[1:],r['expected']);self.assertEqual(s['missing_indices'],[0]);self.assertEqual(s['errors'],[])
    def test_candidate_generation_reference_free_and_does_not_mutate(self):
        g=copy.deepcopy(self.refs[0]['graph']);before=copy.deepcopy(g);p=candidates(g);self.assertEqual(g,before);self.assertEqual(p['status'],'complete');self.assertGreater(p['estimated_count'],1)
    def test_no_silent_search_truncation(self):
        p=candidates(self.refs[0]['graph'],limit=1);self.assertEqual(p['status'],'over_search_limit');self.assertEqual(p['candidates'],[])
    def test_wrong_source_chain_has_diagnostic_single_edit_repair(self):
        r=self.refs[0];g=copy.deepcopy(r['graph']);g['attachments'][0]['fragment_ids']=[g['fragments'][1]['id']];p=infer(g);d=diagnose(g,p,r['expected']);self.assertTrue(d['single_edit_terminal_reference_feasible']);self.assertTrue(any(c['eligible_for_learning_direction'] for c in d['cascades']))
    def test_missing_correct_literal_not_claimed_as_relation_selection(self):
        r=self.refs[0];g=copy.deepcopy(r['graph']);g['fragments'][0]['values']['major']='专业英语';d=diagnose(g,infer(g),r['expected']);self.assertFalse(d['literal_candidates_complete']);self.assertFalse(d['single_edit_terminal_reference_feasible'])
    def test_true_ambiguity_control_is_preserved(self):
        r=self.refs[15];p=requested(infer(r['graph']));self.assertEqual(p[-1]['action'],'clarify');self.assertEqual(p[-1]['scope'],{'year':'2024','subject_track':'历史'})

if __name__=='__main__':unittest.main()
