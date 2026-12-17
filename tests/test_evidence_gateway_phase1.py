"""Phase-1 real-tool and native-graph wiring tests. No model/network calls."""
from pathlib import Path
from contextlib import closing,redirect_stdout
import io
from unittest.mock import patch
from types import SimpleNamespace
import sys,unittest,sqlite3,hashlib,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.evidence_gateway import EvidenceGateway,DEFAULT_DB,file_sha

SCORE="SELECT fact_id,admission_year,province,subject_track,major_norm,min_score FROM admission_scores WHERE admission_year=2024 AND province='安徽' AND subject_track='历史' AND major_norm='英语'"
PLAN="SELECT fact_id,admission_year,province,subject_track,major_norm,planned_count FROM admission_plans WHERE admission_year=2026 AND province='安徽' AND subject_track='历史' AND major_norm='英语'"

class EvidenceGatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.g=EvidenceGateway();cls.original_hash=file_sha(DEFAULT_DB)
    @classmethod
    def tearDownClass(cls):assert file_sha(DEFAULT_DB)==cls.original_hash
    def test_score_and_plan_have_distinct_actual_values_and_sources(self):
        a=self.g.execute_sql(SCORE);b=self.g.execute_sql(PLAN)
        self.assertEqual(a['records'][0]['min_score'],485)
        self.assertEqual(b['records'][0]['planned_count'],3)
        self.assertEqual(a['evidence'][0]['kind'],'score');self.assertEqual(b['evidence'][0]['kind'],'plan')
        for result in [a,b]:
            self.assertEqual(result['status'],'rows_returned')
            self.assertTrue(result['evidence'][0]['source']['url'].startswith('https://zs.nnudy.edu.cn/'))
            self.assertEqual(len(result['evidence'][0]['source']['sha256']),64)
    def test_parameterized_lookup_does_not_match_business_english(self):
        r=self.g.lookup('plan',year=2026,province='安徽',subject_track='历史',major='英语')
        self.assertEqual(len(r['records']),1);self.assertEqual(r['records'][0]['major_norm'],'英语')
    def test_no_result_does_not_silently_relax_conditions(self):
        r=self.g.lookup('plan',year=1900,province='安徽',subject_track='历史',major='英语')
        self.assertEqual(r['status'],'no_records');self.assertEqual(r['evidence'],[])
    def test_database_write_and_stacked_queries_are_blocked(self):
        for sql in ['DELETE FROM admission_plans','WITH x AS (SELECT 1) DELETE FROM admission_plans','SELECT * FROM admission_plans; DELETE FROM admission_plans']:
            with self.subTest(sql=sql):self.assertEqual(self.g.execute_sql(sql)['status'],'tool_error')
    def test_missing_lineage_and_wrong_values_are_not_adopted(self):
        self.assertEqual(self.g.execute_sql('SELECT planned_count FROM admission_plans LIMIT 1')['status'],'unverified_result')
        self.assertEqual(self.g.execute_sql("SELECT fact_id,min_score+10 AS min_score FROM admission_scores WHERE min_score IS NOT NULL LIMIT 1")['status'],'unverified_result')
        self.assertEqual(self.g.execute_sql("SELECT fact_id,planned_count+10 AS invented FROM admission_plans LIMIT 1")['status'],'unverified_result')
    def test_policy_and_profile_are_retrieved_with_common_schema(self):
        policy=self.g.retrieve_text('2026年预留计划比例上限',kind='charter_clause')
        profile=self.g.retrieve_text('计算机科学与技术专业培养方向',kind='major_profile')
        self.assertIn('charter_2026:F008',[e['evidence_id'] for e in policy['evidence']])
        self.assertIn('professional_i25800:F001',[e['evidence_id'] for e in profile['evidence']])
        for result in [policy,profile]:self.assertEqual(result['schema_version'],'official_evidence_v1')
    def test_profile_publication_is_not_a_validity_year(self):
        r=self.g.evidence('professional_i25800:F001')
        self.assertIsNone(r['applicability']['values']['admission_year'])
        self.assertEqual(r['source']['published_date'],'2022-05-28')
        self.assertFalse(r['verification']['current_effectiveness_verified'])
        self.assertIn('province',r['applicability']['unspecified_fields'])
    def test_native_nodes_use_actual_tools_and_empty_result_finishes(self):
        from src.nodes.data_analyst import sql_executor_node
        from src.nodes.rag_expert import rag_expert_node
        r=sql_executor_node(dict(plan=['查询计划'],current_sql=PLAN,sql_retries=1))
        self.assertEqual(r['tool_evidence'][0]['records'][0]['planned_count'],3)
        self.assertEqual(r['plan'],[])
        empty=sql_executor_node(dict(plan=['查询计划'],current_sql=PLAN.replace('2026','1900'),sql_retries=1))
        self.assertEqual(empty['tool_evidence'][0]['status'],'no_records');self.assertIsNone(empty['sql_error'])
        text=rag_expert_node(dict(plan=['2026年招生章程预留计划比例']))
        self.assertTrue(text['tool_evidence'][0]['evidence']);self.assertEqual(text['plan'],[])
    def test_native_graph_accumulates_sql_and_text_evidence(self):
        from langchain_core.messages import HumanMessage,AIMessage
        from langchain_core.runnables import RunnableLambda
        from src.graph import app
        steps=['调用SQL专员：查询2026年安徽历史类英语的招生计划人数','调用RAG专员：查询2026年章程预留计划比例']
        from src.task_contract import Plan
        question='查询2026年安徽历史类英语招生计划，并查询2026年章程预留计划比例'
        proposal=Plan.model_validate(dict(scopes=[dict(id='s',basis='2026年安徽历史类英语',year='2026',province='安徽',subject_track='历史',major='英语')],tasks=[
            dict(id='a',source_text='查询2026年安徽历史类英语招生计划',role='requested',target='planned_count',operation='lookup',scope_refs=['s']),
            dict(id='b',source_text='查询2026年章程预留计划比例',role='requested',target='policy',operation='explain')]))
        planner=SimpleNamespace(invoke=lambda value:proposal)
        sql_model=RunnableLambda(lambda value:AIMessage(content=PLAN))
        synthesizer=RunnableLambda(lambda value:AIMessage(content='工具链测试完成'))
        with redirect_stdout(io.StringIO()),patch('src.nodes.planner.planner_chain',planner),patch('src.nodes.data_analyst.llm',sql_model),patch('src.nodes.synthesizer.llm',synthesizer):
            r=app.invoke(dict(messages=[HumanMessage(content=question)],past_steps=[]))
        self.assertEqual(len(r['tool_evidence']),2)
        self.assertEqual(r['tool_evidence'][0]['evidence'][0]['kind'],'plan')
        self.assertTrue(all(e['source']['url'] for b in r['tool_evidence'] for e in b['evidence']))

if __name__=='__main__':unittest.main()
