import unittest,copy,numpy as np
from reports.propagation_aware_v1.data import build
from reports.propagation_aware_v1.core import prepare,instantiate,output_cost,raw_impact,decode,signature,cue_rules
from reports.condition_fragments_v1.core import infer

class PropagationTests(unittest.TestCase):
    def setUp(self):self.item,self.ref=build('train',1,13);self.item=self.item[0];self.ref=self.ref[0]
    def test_local_edge_error_can_affect_multiple_tasks(self):
        item=copy.deepcopy(self.item);g=infer(instantiate(item,(0,0,0)));a=infer(instantiate(item,(1,0,0)));b=infer(instantiate(item,(0,1,0)))
        self.assertGreater(raw_impact(a,g),1);self.assertGreater(raw_impact(b,g),1)
    def test_same_relation_error_has_different_propagation_cost(self):
        item=copy.deepcopy(self.item);g=infer(instantiate(item,(0,0,0)))
        root=infer(instantiate(item,(1,0,0)));role=infer(instantiate(item,(0,0,1)))
        self.assertGreater(output_cost(root,g),output_cost(role,g))
    def test_background_source_can_supply_explicit_shared_conditions(self):
        p=infer(instantiate(self.item,(0,0,1)));self.assertEqual(p['tasks'][2]['action'],'skip');self.assertEqual(p['tasks'][-1]['scope']['major'],self.item['graph_skeleton']['fragments'][0]['values']['major'])
    def test_null_source_does_not_guess_a_group(self):
        p=infer(instantiate(self.item,(2,2,0)));self.assertEqual(p['tasks'][-1]['scope'],{});self.assertEqual(p['tasks'][-1]['action'],'clarify')
    def test_candidate_features_do_not_depend_on_reference(self):
        a=prepare(self.item,self.ref);b=prepare(self.item,dict(assignment=[2,2,2]));np.testing.assert_array_equal(a['features'],b['features']);self.assertEqual(len(a['states']),27)
    def test_decoder_does_not_read_gold_or_costs(self):
        a=prepare(self.item,self.ref);model=dict(mode='joint_propagation',weights=np.zeros(a['features'].shape[1]).tolist());p=decode(self.item,a,model);a['gold']=None;a['gold_index']=999;a['propagation_cost']=None
        self.assertEqual(p['assignment'],decode(self.item,a,model)['assignment'])
    def test_reference_free_candidate_preparation(self):
        b=prepare(self.item);self.assertNotIn('gold',b);self.assertNotIn('propagation_cost',b)
    def test_actual_graph_selection_is_not_constant(self):
        a=infer(instantiate(self.item,(0,0,0)));b=infer(instantiate(self.item,(1,1,0)));self.assertNotEqual(signature(a),signature(b))
    def test_cost_zero_for_identical_outputs_and_bounded(self):
        b=prepare(self.item,self.ref);self.assertEqual(b['propagation_cost'][b['gold_index']],0);self.assertTrue(np.all((b['propagation_cost']>=0)&(b['propagation_cost']<=1)))
    def test_old_strong_closure_matches_candidate_worklist(self):
        for assignment in [(0,0,0),(2,2,1),(1,0,2)]:
            graph=instantiate(self.item,assignment);self.assertEqual(signature(infer(graph)),signature(infer(graph,'strong_rule')))

if __name__=='__main__':unittest.main()
