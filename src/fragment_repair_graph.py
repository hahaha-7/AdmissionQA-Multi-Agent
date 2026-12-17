"""Explicit v2 extraction/fallback repair app; build_app() returns frozen native app."""
from src import graph as native
from src.state import AgentState
from langgraph.graph import StateGraph,END
from reports.condition_fragments_v2.adapter import make_planner
class RepairState(AgentState):repair_diagnostics:dict

def build_app(enabled=False):
    if not enabled:return native.app
    graph=StateGraph(RepairState)
    for name,node in [('planner',make_planner()),('sql_generator',native.sql_generator_node),('sql_executor',native.sql_executor_node),('rag_expert',native.rag_expert_node),('chat_agent',native.chat_agent_node),('synthesizer',native.synthesizer_node),('contract_guard',native.contract_guard_node)]:graph.add_node(name,node)
    routes=dict(data_analyst='sql_generator',rag_agent='rag_expert',chat_agent='chat_agent',synthesizer='synthesizer',contract_guard='contract_guard');graph.set_entry_point('planner')
    for name in ['planner','rag_expert','contract_guard']:graph.add_conditional_edges(name,native.task_router,routes)
    graph.add_edge('sql_generator','sql_executor');graph.add_conditional_edges('sql_executor',native.after_sql_execution,dict(routes,sql_generator='sql_generator'));graph.add_edge('synthesizer',END);graph.add_edge('chat_agent',END);return graph.compile()
