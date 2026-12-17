"""Explicit candidate app factory. build_app() returns the unchanged native app."""
from src import graph as native
from src.state import AgentState
from langgraph.graph import StateGraph,END
from reports.condition_graph_v1.natural.runtime import make_planner,MODES

class BindingState(AgentState):
    binding_diagnostics:dict

def build_app(binding_mode='native',extractor=None):
    if binding_mode not in MODES:raise ValueError('invalid candidate mode')
    if binding_mode=='native':return native.app
    planner=make_planner(binding_mode,**({'extractor':extractor} if extractor else {}))
    graph=StateGraph(BindingState)
    for name,node in [('planner',planner),('sql_generator',native.sql_generator_node),('sql_executor',native.sql_executor_node),('rag_expert',native.rag_expert_node),('chat_agent',native.chat_agent_node),('synthesizer',native.synthesizer_node),('contract_guard',native.contract_guard_node)]:graph.add_node(name,node)
    graph.set_entry_point('planner');routes={'data_analyst':'sql_generator','rag_agent':'rag_expert','chat_agent':'chat_agent','synthesizer':'synthesizer','contract_guard':'contract_guard'}
    for name in ['planner','rag_expert','contract_guard']:graph.add_conditional_edges(name,native.task_router,routes)
    graph.add_edge('sql_generator','sql_executor');graph.add_conditional_edges('sql_executor',native.after_sql_execution,dict(routes,sql_generator='sql_generator'))
    graph.add_edge('synthesizer',END);graph.add_edge('chat_agent',END)
    return graph.compile()
