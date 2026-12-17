"""Adjudicate contract-bound evidence requests; never grant trust from user prose."""
from src.task_contract import active_card,advance,contract_key
from src.evidence_adjudication import get_evidence_service,render_decision
import json

def evidence_review_node(state):
    card=active_card(state);service=get_evidence_service();decision=service.review(card,state)
    decision.setdefault('controlled',service.controlled)
    decision.update(contract_id=card['id'],parent_task_id=card.get('parent_task_id'),contract_key=contract_key(card))
    result=dict(contract_id=card['id'],contract_key=contract_key(card),status=decision['status'],action='adopt' if decision['decision']=='adopt' else 'clarify' if decision['decision']=='clarify' else 'review',
        missing_fields=decision['missing_fields'],source_span=card['source_span'],issues=card['issues'],
        message=render_decision(decision),tool_executed=False,evidence_inventory_inspected=True)
    return dict(**advance(state),contract_outcomes=[result],evidence_decisions=[decision],past_steps=[(state['plan'][0],json.dumps(decision,ensure_ascii=False))])
