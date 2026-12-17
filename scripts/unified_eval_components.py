"""Shared baseline, evidence packing, reader, and bounded automatic scoring."""
import json,math,re
from decimal import Decimal,InvalidOperation
from collections import Counter
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from langchain_core.prompts import ChatPromptTemplate
from src.utils.llm import llm
from src.evidence_gateway import get_evidence_gateway
from src.evidence_adjudication import canon

class Claim(BaseModel):
    model_config=ConfigDict(extra='forbid')
    target:Literal['admission_min','planned_count','policy','major_profile','unsupported']
    scope:dict[str,str]=Field(default_factory=dict)
    action:Literal['adopt','clarify','unresolved']
    value:str|None=None
    unit:str|None=None
    evidence_ids:list[str]=Field(default_factory=list)
    missing_fields:list[str]=Field(default_factory=list)
    statement:str
class Answer(BaseModel):
    model_config=ConfigDict(extra='forbid')
    answer:str
    claims:list[Claim]

READER_PROMPT='''你回答高校招生咨询，只能使用本次上下文中的资料，不使用模型记忆填空。对每个实际请求给一个claim，不把共享条件作为额外请求。原文背景和否定不触发查询。用一次Answer工具同时给自然语言答案和完整claims。
最低分target=admission_min，具体计划人数planned_count，政策解释policy，专业培养介绍major_profile。每项scope使用year/province/subject_track/major等实际适用字段；查分/计划分别保持年度、省份、科类、专业，历史类可规范为历史。政策年度不自动继承其他任务的无关字段。
adopt须给本次证据id；分数和计划value用纯数字字符串，unit为分或人，不把admitted_count当计划数。政策claim写出条款要点并引用依据，value可留空。若上下文提供verified_tool_decisions，必须保留其未决/追问动作及范围，不擅自推翻；无此决策时自行基于已给证据回答。
缺用户条件则clarify并点名缺字段；缺证据则unresolved，不能靠全部拒答省略可回答项。存档资料不等于现行有效。答案注明引用与适用条件。不得捏造证据id或额外查询结果。'''
READER=ChatPromptTemplate.from_messages([('system',READER_PROMPT),('user','问题：{question}\n本次证据与工具信息：{context}')])|llm.with_structured_output(Answer,method='function_calling',include_raw=True)
KINDS={'score':'最低分 录取分数线','plan':'招生计划人数','charter_clause':'招生章程 政策','major_profile':'专业介绍'}

def record(f):
    keys=['id','kind','admission_year','province','subject_track','major_norm','category_family','batch_raw','subject_req_raw','group_code','min_score','max_score','admitted_count','planned_count','text','title','source_url','published_date']
    r={k:f[k] for k in keys if f.get(k) is not None}
    if 'text' in r:r['text']=r['text'][:2400]
    return r
class FlatRAG:
    """One query BM25 over ALL same-snapshot records, including tables as text."""
    def __init__(self,gateway):
        self.g=gateway;self.ids=sorted(gateway.facts);self.docs={i:record(gateway.facts[i]) for i in self.ids};self.counts=[]
        for i in self.ids:
            f=gateway.facts[i];text=KINDS[f['kind']]+' '+json.dumps(self.docs[i],ensure_ascii=False);self.counts.append(Counter(gateway.tokens(text)))
        self.df=Counter(t for c in self.counts for t in c);self.lengths=[sum(c.values()) for c in self.counts];self.avg=sum(self.lengths)/len(self.ids)
    def retrieve(self,question,k=5):
        terms=set(self.g.tokens(question));scored=[]
        for id,c,length in zip(self.ids,self.counts,self.lengths):
            value=sum(math.log(1+(len(self.ids)-self.df[t]+.5)/(self.df[t]+.5))*c[t]*2.5/(c[t]+1.5*(.25+.75*length/self.avg)) for t in terms if c[t]);scored.append((value,id))
        top=sorted(scored,key=lambda x:(-x[0],x[1]))[:k];return dict(records=[self.docs[id] for _,id in top],verified_tool_decisions=[],retrieval=[dict(id=id,score=value) for value,id in top])

def tool_pack(execution,gateway):
    selected=set();decisions=[]
    for d in execution['decisions']:
        selected.update(d.get('selected_ids',[]));decisions.append({k:d.get(k) for k in ['contract_id','target','query_scope','decision','status','selected_ids','missing_fields','conditions']})
    for step in execution['trace']:
        for o in step.get('outcomes',[]):
            if o.get('action') in {'clarify','review'}:decisions.append(dict(contract_id=o['contract_id'],decision='clarify' if o['action']=='clarify' else 'unresolved',missing_fields=o.get('missing_fields',[]),message=o.get('message')))
    return dict(records=[record(gateway.facts[id]) for id in sorted(selected)],verified_tool_decisions=sorted(decisions,key=lambda d:str(d.get('contract_id'))))

def fit_context(pack,limit=16000):
    result=dict(pack,records=[])
    if len(json.dumps(result,ensure_ascii=False))>limit:raise ValueError('decision_context_budget_exceeded')
    for item in pack['records']:
        trial=dict(result,records=result['records']+[item])
        if len(json.dumps(trial,ensure_ascii=False))>limit:break
        result=trial
    return result

def read_answer(question,context,callbacks=None):
    chain=READER.with_config(dict(callbacks=callbacks)) if callbacks else READER
    result=chain.invoke(dict(question=question,context=json.dumps(context,ensure_ascii=False,sort_keys=True)))
    return result['parsed'].model_dump() if result.get('parsed') is not None else None

def signature(target,scope):
    scope=canon(scope)
    if target=='policy':scope={k:v for k,v in scope.items() if k=='year'}
    if target=='major_profile':scope={k:v for k,v in scope.items() if k=='major'}
    return json.dumps(dict(target=target,scope=scope),ensure_ascii=False,sort_keys=True)

def score_answer(answer,reference,context_ids):
    actual=(answer or {}).get('claims',[]);unused=list(range(len(actual)));checks=[];wrong=0;unsupported=0
    for task in reference['tasks']:
        key=signature(task['target'],task['scope']);idx=next((i for i in unused if signature(actual[i]['target'],actual[i]['scope'])==key),None)
        if idx is None:checks.append(dict(correct=False,reason='missing_or_wrong_task_scope',target=task['target']));continue
        unused.remove(idx);claim=actual[idx];ids=set(claim['evidence_ids']);ok=claim['action']==task['action'];expected=set(task['required_ids']);grounded=ids<=set(context_ids)
        if task['action']=='adopt':
            ok=ok and bool(ids) and expected<=ids and grounded
            if task.get('assertion'):
                try:ok=ok and Decimal(str(claim['value']))==Decimal(str(task['assertion']['value'])) and claim['unit']==task['assertion']['unit']
                except (InvalidOperation,TypeError,ValueError):ok=False
        elif task['action']=='clarify':ok=ok and set(claim['missing_fields'])==set(task['missing_fields'])
        wrong+=int(claim['action']=='adopt' and not ok);unsupported+=len(ids-set(context_ids));checks.append(dict(correct=bool(ok),target=task['target'],action=claim['action'],evidence_ids=sorted(ids)))
    wrong+=sum(actual[i]['action']=='adopt' for i in unused)
    expected=Counter(signature(t['target'],t['scope']) for t in reference['tasks']);pred=Counter(signature(t['target'],t['scope']) for t in actual)
    return dict(typed_reference_complete=all(c['correct'] for c in checks) and not unused,binding_exact=pred==expected,correct_tasks=sum(c['correct'] for c in checks),expected_tasks=len(reference['tasks']),extra_claims=len(unused),wrong_adoptions=wrong,unsupported_citations=unsupported,checks=checks,scoring_boundary='Policy cited-ID/scope/action consistency only; not independent human semantic grading of policy wording.')
