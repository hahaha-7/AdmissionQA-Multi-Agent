import unittest
from reports.condition_fragments_v1.schema import validate,UnsupportedFrame
from reports.condition_fragments_v1.core import infer,MODES
from reports.condition_fragments_v1.adapter import to_contracts,make_planner

Q='2024年查最低分，再查计划，都用安徽历史类英语，省份还没定，只把年份改为2025年。'
def base():
    return dict(fragments=[dict(id='y',quote='2024年',values={'year':'2024'}),dict(id='rest',quote='安徽历史类英语',values=dict(province='安徽',subject_track='历史',major='英语'))],tasks=[dict(id='t1',quote='查最低分',role='requested',target='admission_min'),dict(id='t2',quote='再查计划',role='requested',target='planned_count')],attachments=[dict(id='a',quote=Q,task_id='t1',fragment_ids=['y','rest'])],shares=[dict(id='s',quote=Q,source_task='t1',target_task='t2',fields=['year','province','subject_track','major'])],unknowns=[])
def graph(raw=None):return validate(Q,raw or base())

class FragmentTests(unittest.TestCase):
    def test_composes_split_fields_and_propagates(self):
        p=infer(graph());self.assertEqual(p['tasks'][1]['scope'],dict(year='2024',province='安徽',subject_track='历史',major='英语'));self.assertEqual(p['tasks'][1]['action'],'execute')
    def test_no_unlicensed_cross_join(self):
        b=base();b['attachments'][0]['fragment_ids']=['y'];b['shares']=[];p=infer(graph(b));self.assertEqual(p['tasks'][0]['scope'],{'year':'2024'});self.assertEqual(p['tasks'][1]['scope'],{})
    def test_ambiguity_keeps_other_known_fields(self):
        b=base();b['unknowns']=[dict(id='u',quote='省份还没定',task_id='t1',fields=['province'])];p=infer(graph(b));self.assertEqual(p['tasks'][1]['missing_fields'],['province']);self.assertEqual(p['tasks'][1]['scope']['major'],'英语')
    def test_override_blocks_inherited_field(self):
        b=base();b['fragments'].append(dict(id='new',quote='2025年',values={'year':'2025'}));b['attachments'].append(dict(id='o',quote='只把年份改为2025年',task_id='t2',fragment_ids=['new'],mode='override'));p=infer(graph(b));self.assertEqual(p['tasks'][1]['scope']['year'],'2025');self.assertEqual(p['tasks'][1]['scope']['province'],'安徽')
    def test_unordered_assertions_conflict_not_latest_wins(self):
        b=base();b['fragments'].append(dict(id='new',quote='2025年',values={'year':'2025'}));b['attachments'][0]['fragment_ids'].append('new');p=infer(graph(b));self.assertEqual(p['tasks'][0]['fields']['year']['state'],'conflict');self.assertEqual(p['tasks'][0]['action'],'review')
    def test_forward_reference(self):
        b=base();b['attachments'][0]['task_id']='t2';b['shares'][0].update(source_task='t2',target_task='t1');self.assertEqual(infer(graph(b))['tasks'][0]['scope']['year'],'2024')
    def test_cycles_terminate_with_source(self):
        b=base();b['shares'].append(dict(id='reverse',quote=Q,source_task='t2',target_task='t1',fields=['year']));self.assertEqual(infer(graph(b))['tasks'][1]['scope']['year'],'2024')
    def test_strong_rule_agrees_on_all_variants(self):
        for uncertain in [False,True]:
            b=base()
            if uncertain:b['unknowns']=[dict(id='u',quote='省份还没定',task_id='t1',fields=['province'])]
            g=graph(b);a=infer(g);r=infer(g,'strong_rule')
            self.assertEqual([(x['scope'],x['action']) for x in a['tasks']],[(x['scope'],x['action']) for x in r['tasks']])
    def test_modifier_background_and_negated_not_executed(self):
        for role in ['modifier','background','negated']:
            b=base();b['tasks'][0]['role']=role;p=infer(graph(b));self.assertEqual(p['tasks'][0]['action'],'skip');self.assertEqual(len(to_contracts(graph(b),p)['task_contracts']),1 if role=='modifier' else 2)
    def test_literal_and_reference_errors_rejected(self):
        b=base();b['fragments'][0]['values']['year']='2023'
        with self.assertRaises(ValueError):graph(b)
        b=base();b['shares'][0]['source_task']='not_present'
        with self.assertRaises(ValueError):graph(b)
    def test_extra_dimensions_force_fallback(self):
        with self.assertRaises(UnsupportedFrame):validate(Q+'本科批',base())
    def test_default_app_identity(self):
        from src.fragment_binding_graph import build_app
        from src.graph import app
        self.assertIs(build_app(),app)
    def test_optional_native_sql_and_synthesis(self):
        from src.fragment_binding_graph import build_app
        from langchain_core.messages import HumanMessage
        b=base();b['tasks']=b['tasks'][:1];b['shares']=[];g=graph(b)
        p=build_app('proposed',extractor=lambda q:dict(graph=g)).invoke(dict(messages=[HumanMessage(content=Q)]));self.assertIn('485',p['messages'][-1].content);self.assertFalse(p['fragment_diagnostics']['fallback'])
    def test_disabled_skips_extraction(self):
        f=make_planner('native',extractor=lambda q:1/0,native_planner=lambda s:{'native':True});self.assertTrue(f({'messages':[]})['native'])
    def test_429_propagates_without_extra_request(self):
        class Limit(Exception):status_code=429
        def fail(q):raise Limit()
        with self.assertRaises(Limit):make_planner('proposed',extractor=fail,native_planner=lambda s:self.fail('extra call'))({'messages':[type('M',(),{'content':Q})()]})
    def test_exhaustive_rule_matches_worklist_random_cyclic_graphs(self):
        import random
        for seed in range(30):
            rng=random.Random(seed);b=base();b['tasks'] += [dict(id='t3',quote='查最低分',role='requested',target='admission_min')];b['shares']=[]
            for i in range(1,4):
                for j in range(1,4):
                    if i!=j and rng.random()<0.5:b['shares'].append(dict(id=f'e{i}{j}',quote=Q,source_task='t'+str(i),target_task='t'+str(j),fields=[f for f in ['year','province','subject_track','major'] if rng.random()<0.7] or ['year']))
            g=graph(b);p=infer(g);s=infer(g,'strong_rule')
            self.assertEqual([(t['scope'],t['action'],t['missing_fields']) for t in p['tasks']],[(t['scope'],t['action'],t['missing_fields']) for t in s['tasks']])

if __name__=='__main__':unittest.main()
