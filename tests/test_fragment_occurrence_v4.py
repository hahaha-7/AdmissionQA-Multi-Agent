import unittest
from reports.condition_fragments_v4.upstream import normalize
class OccurrenceTests(unittest.TestCase):
    def raw(self):return dict(fragments=[dict(id='a',quote='安徽',occurrence=1,values={'province':'安徽'}),dict(id='b',quote='历史类',occurrence=2,values={'subject_track':'历史'})],tasks=[],attachments=[],shares=[],unknowns=[])
    def test_consistent_one_based_indices_normalized(self):
        obj,notes=normalize(self.raw(),'安徽历史类与江苏历史类');self.assertEqual([f['occurrence'] for f in obj['fragments']],[0,1]);self.assertTrue(any(n['rule']=='consistent_one_based_occurrences_to_zero_based' for n in notes))
    def test_no_unique_anchor_does_not_guess(self):
        b=self.raw();b['fragments']=b['fragments'][1:];obj,_=normalize(b,'安徽历史类与江苏历史类');self.assertEqual(obj['fragments'][0]['occurrence'],2)
    def test_mixed_zero_based_convention_not_shifted(self):
        b=self.raw();b['fragments'][0]['occurrence']=0;obj,_=normalize(b,'安徽历史类与江苏历史类');self.assertEqual(obj['fragments'][1]['occurrence'],2)
if __name__=='__main__':unittest.main()
