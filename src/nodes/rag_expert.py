"""Native text node using source-linked official charter/profile tools."""
from src.state import AgentState
from src.evidence_gateway import get_evidence_gateway,render_tool_bundle
from src.task_contract import active_card,advance,contract_key
from src.evidence_adjudication import get_evidence_service,render_decision

class SimpleKeywordRetriever:
    """Legacy helper for archived adapters; unused by the native node."""
    def __init__(self,documents):self.documents=documents
    def invoke(self,query,k=2):
        chars=set(query.lower().replace(' ',''));scored=[]
        for doc in self.documents:
            score=len(chars.intersection(doc.page_content.lower().replace(' ','')))/max(len(chars),1)
            if score:scored.append((score,doc))
        return [d for score,d in sorted(scored,key=lambda x:-x[0])[:k]]

def rag_expert_node(state:AgentState):
    if not state.get('plan'):return {}
    card=active_card(state)
    if card is not None and (card['channel']!='text' or card['status']!='ready'):raise ValueError('non-ready task routed to text retrieval')
    if card:
        decision,bundle=get_evidence_service().text(card)
        decision.update(contract_id=card['id'],parent_task_id=card.get('parent_task_id'),contract_key=contract_key(card))
        outcome=dict(contract_id=card['id'],contract_key=contract_key(card),status=decision['status'],action='adopt' if decision['decision']=='adopt' else 'clarify' if decision['decision']=='clarify' else 'review',
            missing_fields=decision['missing_fields'],message=render_decision(decision),tool_executed=True)
        return dict(**advance(state),past_steps=[(state['plan'][0],render_tool_bundle(bundle))],tool_evidence=[bundle],
            evidence_decisions=[decision],contract_outcomes=[outcome])
    query=card['source_text'] if card else state['plan'][0]
    if card and card['target']=='major_profile':query+='\n所问专业：'+card['scope']['major']
    bundle=get_evidence_gateway().retrieve_text(query,k=5)
    if card:bundle['contract_id']=card['id'];bundle['requested_scope']=card['scope'];bundle['retrieval_query']=query
    extra=dict(contract_outcomes=[dict(contract_id=card['id'],status=bundle['status'],action='text_candidates',tool_executed=True)]) if card else {}
    return dict(past_steps=[(state['plan'][0],render_tool_bundle(bundle))],tool_evidence=[bundle],**advance(state),**extra)
