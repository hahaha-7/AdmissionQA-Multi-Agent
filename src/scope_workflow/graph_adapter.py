"""Optional LangGraph entry; no original LLM/SQL/RAG nodes are imported.

An upstream annotator callback is still required for unannotated questions.
The offline integration accepts the same pre-annotated scope_input used in tests.
"""
from typing import TypedDict,Any,Annotated
import operator
from .planner import build_plan
from .runner import execute_card,summarize
from .evidence import EvidenceStore


class ScopedState(TypedDict,total=False):
    messages:Annotated[list[Any],operator.add]
    scope_input:dict
    scope_plan:dict
    scope_queue:list[dict]
    scope_results:list[dict]
    scope_response:dict
    scope_error:str
    plan:list[str]
    past_steps:list[tuple]


def create_scoped_app(knowledge_path,annotator=None,store=None):
    # Import only when this explicit optional entry is called.
    from langgraph.graph import StateGraph,END
    from langchain_core.messages import AIMessage
    backend=store or EvidenceStore(knowledge_path)

    def prepare(state):
        item=state.get('scope_input')
        messages=state.get('messages',[])
        question=getattr(messages[-1],'content',messages[-1].get('content') if isinstance(messages[-1],dict) else None) if messages else None
        try:
            if item is None:
                if annotator is None:raise ValueError('No structured-input adapter configured')
                item=annotator(question)
            if question is not None and item['question']!=question:raise ValueError('Stale scope annotations do not match the current question')
            plan=build_plan(item)
            displays=[('SQL' if c['channel']=='sql' else 'TEXT')+' '+c['child_id']+' '+str(c['scope']) for c in plan['cards']]
            return {'scope_plan':plan,'scope_queue':plan['cards'],'scope_results':[],
                    'scope_error':'','plan':displays,'past_steps':[]}
        except Exception as exc:
            return {'scope_error':type(exc).__name__+': '+str(exc),'scope_queue':[],
                    'scope_results':[],'plan':[],'past_steps':[]}

    def dispatch(state):
        if not state['scope_queue']:return 'finish'
        card=state['scope_queue'][0]
        return card['channel'] if card['contract']['state']=='ready' and card['channel'] in ['sql','text'] else 'blocked'

    def execute(state):
        card=state['scope_queue'][0];result=execute_card(card,backend)
        return {'scope_queue':state['scope_queue'][1:],'scope_results':state['scope_results']+[result],
                'plan':state['plan'][1:],'past_steps':state['past_steps']+[(card['child_id'],result)]}

    def finish(state):
        if state.get('scope_error'):
            response={'status':'system_unavailable','answer':'该问题暂时无法完成查询。','audit_error':state['scope_error']}
        else:response=summarize(state['scope_plan'],state['scope_results'])
        return {'scope_response':response,'messages':[AIMessage(content=response['answer'])]}

    workflow=StateGraph(ScopedState)
    workflow.add_node('prepare_scopes',prepare)
    for name in ['sql','text','blocked']:workflow.add_node(name,execute)
    workflow.add_node('finish',finish)
    workflow.set_entry_point('prepare_scopes')
    routes={'sql':'sql','text':'text','blocked':'blocked','finish':'finish'}
    workflow.add_conditional_edges('prepare_scopes',dispatch,routes)
    for name in ['sql','text','blocked']:workflow.add_conditional_edges(name,dispatch,routes)
    workflow.add_edge('finish',END)
    return workflow.compile().with_config({'recursion_limit':260})
