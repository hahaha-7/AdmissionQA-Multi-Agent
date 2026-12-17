"""Explicit opt-in fragment planner; default native app is returned unchanged."""
from src import graph as native
from src.state import AgentState
from langgraph.graph import StateGraph,END
from reports.condition_fragments_v1.adapter import make_planner
from reports.condition_fragments_v1.core import MODES
class FragmentState(AgentState):fragment_diagnostics:dict

def build_app(mode='native',extractor=None):
    if mode=='native':return native.app
    if mode not in MODES:raise ValueError('unsupported mode')
    graph=StateGraph(FragmentState)
    for name,node in [('planner',make_planner(mode,**({'extractor':extractor} if extractor else {}))),('sql_generator',native.sql_generator_node),('sql_executor',native.sql_executor_node),('rag_expert',native.rag_expert_node),('chat_agent',native.chat_agent_node),('synthesizer',native.synthesizer_node),('contract_guard',native.contract_guard_node)]:graph.add_node(name,node)
    routes=dict(data_analyst='sql_generator',rag_agent='rag_expert',chat_agent='chat_agent',synthesizer='synthesizer',contract_guard='contract_guard');graph.set_entry_point('planner')
    for name in ['planner','rag_expert','contract_guard']:graph.add_conditional_edges(name,native.task_router,routes)
    graph.add_edge('sql_generator','sql_executor');graph.add_conditional_edges('sql_executor',native.after_sql_execution,dict(routes,sql_generator='sql_generator'));graph.add_edge('synthesizer',END);graph.add_edge('chat_agent',END)
    return graph.compile()
