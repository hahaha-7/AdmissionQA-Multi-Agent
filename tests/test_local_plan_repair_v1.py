import unittest,sys,copy,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from reports.local_plan_repair_v1 import repair
from reports.condition_fragments_v1.core import infer
from propagation_pressure_diagnostics import sequence_score,requested
ROOT=Path(__file__).resolve().parents[1]
class LocalRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=ROOT/'reports/propagation_pressure_20261211_01';cls.calls=[json.loads(s) for s in (cls.base/'model_calls.jsonl').read_text(encoding='utf-8').splitlines()];cls.qs={r['id']:r for r in [json.loads(s) for s in (cls.base/'inputs.jsonl').read_text(encoding='utf-8').splitlines()]};cls.refs={r['id']:r for r in [json.loads(s) for s in (cls.base/'references.jsonl').read_text(encoding='utf-8').splitlines()]}
    def raw(self,id):return copy.deepcopy([r for r in self.calls if r['id']==id and r['stage']=='fragments'][-1]['tool_calls'][0]['args'])
    def test_known_cases_repaired_without_altering_inputs(self):
        for id in ['PS002','PS003','PS016','PS019','PS022']:
            with self.subTest(id=id):
                raw=self.raw(id);before=copy.deepcopy(raw);r=repair(self.qs[id]['question'],raw);self.assertEqual(before,raw);self.assertTrue(sequence_score(requested(infer(r['graph'])),self.refs[id]['expected'])['ordered_exact'])
    def test_no_roles_targets_values_or_links_invented(self):
        raw=self.raw('PS003');r=repair(self.qs['PS003']['question'],raw)['proposal'];self.assertEqual([(t['id'],t['role'],t['target']) for t in raw['tasks']],[(t['id'],t['role'],t['target']) for t in r['tasks']]);self.assertEqual([(f['id'],f['quote'],f['values']) for f in raw['fragments']],[(f['id'],f['quote'],f['values']) for f in r['fragments']])
    def test_unrelated_intent_cannot_be_repaired(self):
        raw=self.raw('PS003');raw['tasks'][0]['quote']='先查';raw['tasks'][0]['intent_quote']='造假意图'
        with self.assertRaises(ValueError):repair(self.qs['PS003']['question'],raw)
    def test_indirect_uncertainty_cannot_expand_known_year(self):
        raw=self.raw('PS016');raw['unknowns'][0]['fields'].append('year')
        with self.assertRaises(ValueError):repair(self.qs['PS016']['question'],raw)
    def test_explicit_policy_region_is_retained(self):
        raw=self.raw('PS002');q=self.qs['PS002']['question'].replace('解释新生复查政策','解释江苏新生复查政策');raw=json.loads(json.dumps(raw,ensure_ascii=False).replace('解释新生复查政策','解释江苏新生复查政策'));raw['tasks'][1]['intent_quote']='政策';r=repair(q,raw);p=infer(r['graph']);self.assertIn('province',p['tasks'][1]['scope'])
    def test_no_blanket_erase_of_unknown(self):
        raw=self.raw('PS016');r=repair(self.qs['PS016']['question'],raw);p=requested(infer(r['graph']))[-1];self.assertEqual(p['action'],'clarify');self.assertEqual(p['missing_fields'],['province','major'])
if __name__=='__main__':unittest.main()
