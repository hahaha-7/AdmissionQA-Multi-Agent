import unittest,sys,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from reports.local_plan_repair_ablation import repair
from reports.local_plan_repair_v1 import repair as original
from run_local_plan_repair import raw_frame
ROOT=Path(__file__).resolve().parents[1]
class AblationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=ROOT/'reports/propagation_pressure_20261211_01';cls.calls=[json.loads(x) for x in (p/'model_calls.jsonl').read_text(encoding='utf-8').splitlines()];cls.q={x['id']:x['question'] for x in [json.loads(s) for s in (p/'inputs.jsonl').read_text(encoding='utf-8').splitlines()]}
    def test_all_on_exactly_matches_frozen_function(self):
        for id in self.q:
            raw=raw_frame(self.calls,id);self.assertEqual(repair(self.q[id],raw),original(self.q[id],raw))
    def test_disable_intent_preserves_original_validation_failure(self):
        with self.assertRaises(ValueError):repair(self.q['PS003'],raw_frame(self.calls,'PS003'),['intent'])
    def test_disable_citation_does_not_choose_first_occurrence(self):
        with self.assertRaises(ValueError):repair(self.q['PS019'],raw_frame(self.calls,'PS019'),['citation'])
    def test_disable_ambiguity_does_not_erase_unknowns(self):
        with self.assertRaises(ValueError):repair(self.q['PS016'],raw_frame(self.calls,'PS016'),['ambiguity'])
    def test_disable_projection_keeps_explicit_conditions(self):
        p=repair(self.q['PS002'],raw_frame(self.calls,'PS002'),['projection']);from reports.condition_fragments_v1.core import infer
        self.assertIn('province',infer(p['graph'])['tasks'][1]['scope'])
    def test_unknown_toggle_fails_without_mutation(self):
        raw=raw_frame(self.calls,'PS003');before=copy.deepcopy(raw)
        with self.assertRaises(ValueError):repair(self.q['PS003'],raw,['anything'])
        self.assertEqual(raw,before)
if __name__=='__main__':unittest.main()
