"""Native score/plan SQL nodes over the official read-only snapshot."""
import re
import hashlib
from copy import deepcopy
from langchain_core.prompts import ChatPromptTemplate
from src.state import AgentState
from src.utils.llm import llm
from src.evidence_gateway import get_evidence_gateway,render_tool_bundle
from src.task_contract import active_card,advance,contract_key

def get_db_schema(db_path=None):
    return get_evidence_gateway().schema()

sql_generation_prompt=ChatPromptTemplate.from_messages([
    ('system','''你为中北学院官方资料快照生成只读SQLite查询。
表结构：
{schema}
分数查询admission_scores，招生计划人数查询admission_plans。planned_count与admitted_count不可混用。
每行必须返回fact_id、admission_year、province、subject_track、major_norm和所问字段，以便程序核验来源。
明确的年度、省份、科类、完整专业名用精确匹配。简称未能可靠对应时不得猜填。
只输出一条SELECT或只读WITH，不输出Markdown、解释或修改语句，不输出缺少逐条fact_id的聚合结果。
查不到记录不能删除年度、省份等条件。历史错误只修语法或字段，不改变用户条件。'''),
    ('user','当前任务：{current_task}\n历史报错：{sql_error}')])

def sql_generator_node(state:AgentState):
    card=active_card(state)
    if card is not None:
        if card['channel']!='sql' or card['status']!='ready':raise ValueError('non-ready task routed to SQL')
        return dict(current_sql=None,sql_retries=0)
    response=(sql_generation_prompt|llm).invoke(dict(schema=get_db_schema(),current_task=state['plan'][0],sql_error=state.get('sql_error') or '无'))
    sql=re.sub(r'^\x60\x60\x60(?:sql)?\s*|\s*\x60\x60\x60$','',response.content.strip(),flags=re.I).strip()
    return dict(current_sql=sql,sql_retries=state.get('sql_retries',0)+1)

def sql_executor_node(state:AgentState):
    card=active_card(state)
    if card is not None:
        if card['channel']!='sql' or card['status']!='ready':raise ValueError('non-ready task routed to SQL')
        s=card['scope']
        query_scope=dict(s)
        query_scope['subject_track']={'历史类':'历史','物理类':'物理'}.get(s['subject_track'],s['subject_track'])
        gateway=get_evidence_gateway();gateway.check_snapshot()
        kind='score' if card['target']=='admission_min' else 'plan'
        context_hash=hashlib.sha256(card['question'].encode('utf-8')).hexdigest()
        # Reuse only exact, verified same-snapshot results in this question.
        for old in state.get('tool_evidence',[]):
            same_question=old.get('query_context_hash')==context_hash
            if same_question and old.get('tool')=='official_'+kind and old.get('status')=='rows_returned' and old.get('query_scope')==query_scope and old.get('snapshot',{}).get('sha256')==gateway.snapshot_sha256:
                bundle=deepcopy(old);bundle.update(contract_id=card['id'],original_scope=s,reused_from_contract_id=old['contract_id'])
                outcome=dict(contract_id=card['id'],contract_key=contract_key(card),status=bundle['status'],action='evidence_reused',tool_executed=False,
                    reused_from_contract_id=old['contract_id'],evidence_ids=[e['evidence_id'] for e in old['evidence']])
                return dict(**advance(state),past_steps=[(state['plan'][0],render_tool_bundle(bundle))],
                    contract_outcomes=[outcome],sql_error=None,sql_retries=0,current_sql=None)
        bundle=gateway.lookup(kind,
            year=int(query_scope['year']),province=query_scope['province'],subject_track=query_scope['subject_track'],major=query_scope['major'],
            category=query_scope.get('category'),batch=query_scope.get('batch'),subject_requirement=query_scope.get('subject_requirement'),group_code=query_scope.get('group_code'))
        bundle['contract_id']=card['id'];bundle['query_scope']=query_scope;bundle['original_scope']=s
        bundle['query_context_hash']=context_hash
        outcome=dict(contract_id=card['id'],contract_key=contract_key(card),status=bundle['status'],action='tool_result',tool_executed=True)
        return dict(**advance(state),past_steps=[(state['plan'][0],render_tool_bundle(bundle))],tool_evidence=[bundle],
            contract_outcomes=[outcome],sql_error=None,sql_retries=0,current_sql=None)
    bundle=get_evidence_gateway().execute_sql(state.get('current_sql') or '')
    if bundle['status'] in {'tool_error','unverified_result'} and state.get('sql_retries',0)<3:
        return dict(sql_error='; '.join(bundle['issues'])+'。只修SQL或补fact_id，不得放宽条件。')
    return dict(past_steps=[(state['plan'][0],render_tool_bundle(bundle))],tool_evidence=[bundle],
        plan=state['plan'][1:],sql_error=None,sql_retries=0,current_sql=None)
