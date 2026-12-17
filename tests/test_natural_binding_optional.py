from pathlib import Path
import sys,unittest,contextlib,io
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from langchain_core.messages import HumanMessage
from reports.condition_graph_v1.natural.upstream import validate_frame,FrameUnavailable
from reports.condition_graph_v1.natural.runtime import make_planner,bind_graph,to_contracts
from src.optional_binding_graph import build_app

Q='查2024年安徽历史类英语最低分。'
def frame(q=Q):
    return dict(groups=[dict(id='g',quote=q,values=dict(year='2024',province='安徽',subject_track='历史',major='英语'))],tasks=[dict(id='t',quote=q,role='requested',target='admission_min',reference_group_ids=['g'])])

class NaturalOptionalTests(unittest.TestCase):
    def test_raw_question_does_not_need_task_markers(self):
        g=validate_frame(Q,frame());p,_,_=bind_graph(g,'global_same_heads');self.assertEqual(p['bindings'][0]['province'],'安徽')
    def test_disabled_switch_does_not_extract(self):
        extractor=Mock(side_effect=AssertionError('must not extract'));native=Mock(return_value={'original':True})
        self.assertEqual(make_planner('native',extractor,native)({'messages':[HumanMessage(content=Q)]}),{'original':True});extractor.assert_not_called()
    def test_default_app_is_exact_native_object(self):
        from src.graph import app
        self.assertIs(build_app(),app)
    def test_bad_literal_rejected(self):
        p=frame();p['groups'][0]['values']['province']='江苏'
        with self.assertRaises(ValueError):validate_frame(Q,p)
    def test_additional_scope_falls_back(self):
        q=Q.replace('最低分','本科批最低分');p=frame(q)
        with self.assertRaises(FrameUnavailable):validate_frame(q,p)
    def test_unsupported_target_falls_back(self):
        p=frame();p['tasks'][0]['target']='evidence_metadata'
        with self.assertRaises(FrameUnavailable):validate_frame(Q,p)
    def test_failure_uses_native_without_losing_question(self):
        extractor=Mock(side_effect=FrameUnavailable('unsupported'));native=Mock(return_value={'original':True});state={'messages':[HumanMessage(content=Q)]}
        result=make_planner('global_same_heads',extractor,native)(state);self.assertTrue(result['binding_diagnostics']['fallback']);native.assert_called_once_with(state)
    def test_rate_limit_does_not_trigger_another_model_request(self):
        class RateLimit(Exception):status_code=429
        native=Mock();extractor=Mock(side_effect=RateLimit())
        with self.assertRaises(RateLimit):make_planner('global_same_heads',extractor,native)({'messages':[HumanMessage(content=Q)]})
        native.assert_not_called()
    def test_optional_app_uses_actual_sql_and_native_synthesis(self):
        graph=validate_frame(Q,frame());extractor=lambda q:dict(graph=graph,audit={})
        with contextlib.redirect_stdout(io.StringIO()):result=build_app('global_same_heads',extractor).invoke({'messages':[HumanMessage(content=Q)]})
        self.assertIn('485',result['messages'][-1].content);self.assertFalse(result['binding_diagnostics']['fallback'])
        self.assertTrue(any(b.get('tool')=='official_score' for b in result['tool_evidence']))
    def test_unknown_group_pointer_rejected(self):
        p=frame();p['tasks'][0]['reference_group_ids']=['missing']
        with self.assertRaises(ValueError):validate_frame(Q,p)
    def test_nonliteral_override_rejected(self):
        p=frame();p['tasks'][0]['local']={'year':'2025'}
        with self.assertRaises(ValueError):validate_frame(Q,p)
    def test_graduation_year_not_admission_year(self):
        q='2025届毕业生想了解入学复查。';p=dict(groups=[dict(id='g',quote=q,values={'year':'2025'})],tasks=[dict(id='t',quote=q,role='requested',target='policy',reference_group_ids=['g'])])
        with self.assertRaises(FrameUnavailable):validate_frame(q,p)

if __name__=='__main__':unittest.main()
