from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.task_contract import compile_plan
from src.evidence_attributes import requested_attributes
from src.evidence_adjudication import EvidenceService
from src.nodes.rag_expert import rag_expert_node
from src.nodes.contract_guard import contract_guard_node

class RevisionTests(unittest.TestCase):
    def test_attribute_request_binds_to_profile_and_reads_real_source_date(self):
        q='介绍英语专业培养方向，并保留介绍页面的存档日期和来源网址。'
        p=dict(scopes=[dict(id='s',basis='英语专业',major='英语')],tasks=[
            dict(id='p',source_text='介绍英语专业培养方向',role='requested',target='major_profile',operation='explain',scope_refs=['s']),
            dict(id='m',source_text='并保留介绍页面的存档日期和来源网址',role='requested',target='evidence_review',operation='assess_evidence')])
        c=compile_plan(q,p);meta=c['cards']['m:1'];self.assertEqual(meta['target'],'evidence_metadata');self.assertEqual(meta['depends_on_cards'],['p:1'])
        st=dict(plan=c['plan'],plan_task_ids=c['plan_task_ids'],task_contracts=c['cards'])
        u=rag_expert_node(st);st.update(u);r=contract_guard_node(st)
        d=r['evidence_decisions'][0];self.assertEqual(d['status'],'evidence_attributes');self.assertEqual(d['attributes'][0]['values']['published_date'],'2022-05-26')
        self.assertEqual(d['attributes'][0]['values']['url'],'https://zs.nnudy.edu.cn/c59/20220526/i25721.html')
    def test_conflicting_source_dates_are_not_simple_attribute_queries(self):
        self.assertEqual(requested_attributes('这两条资料的发布日期不同，是否构成冲突？'),[])
        self.assertEqual(requested_attributes('来源是否可靠？'),[])
    def test_attribute_without_object_is_clarified(self):
        q='请给出原文来源网址。'
        c=compile_plan(q,dict(scopes=[],tasks=[dict(id='m',source_text=q,role='requested',target='evidence_metadata',operation='attributes',metadata_fields=['url'])]))
        self.assertEqual(c['cards']['m:1']['missing_fields'],['evidence_reference'])
    def test_topic_paraphrases_retain_canonical_relevant_evidence(self):
        s=EvidenceService()
        for q,year,fid in [('2026级入校后如何核查资格与健康状况？','2026','charter_2026:F018'),('2025年录取以后学校还会再次检查学生的身体状况吗？','2025','charter_2025:F018'),('2026年用于调节各地生源不平衡的机动名额占比最多多少？','2026','charter_2026:F008')]:
            d,b=s.text(dict(id='p',target='policy',scope={'year':year},source_text=q,question=q))
            self.assertIn(fid,[e['evidence_id'] for e in b['evidence']]);self.assertTrue(all(str(e['content']['admission_year'])==year for e in b['evidence']))
            self.assertFalse(b['retrieval']['topic_is_hard_gate'])

if __name__=='__main__':unittest.main()
