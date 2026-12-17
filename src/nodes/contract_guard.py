"""Non-executing outcomes retain task identity and precise missing-field names."""
import json
from src.task_contract import active_card,advance,NAMES,contract_key

def contract_guard_node(state):
    card=active_card(state)
    if card is None:raise ValueError('guard requires an active task contract')
    if card['target']=='evidence_metadata' and card['status']=='metadata_ready':
        from src.evidence_attributes import metadata_node
        return metadata_node(state)
    if card['role']=='requested' and card['operation']=='assess_evidence' and not card['issues']:
        from src.nodes.evidence_review import evidence_review_node
        return evidence_review_node(state)
    if card['status']=='skip':
        action='skip';text='该比较范围保留给同一主评估请求，不重复执行核验。' if card['role']=='supporting_scope' else '该问候随业务问题统一回应，不单独中断业务流程。' if card['target']=='chat' else '该项为背景提及或明确否定的请求，未执行查询。'
    elif card['status']=='needs_clarification':
        action='clarify';text='请补充该查询的'+ '、'.join(NAMES[f] for f in card['missing_fields'])+'。'
    else:action='review';text='该项需要核对任务关系或证据适用信息，暂保留未决；不能解释为用户一定缺少省份或资料库一定无数据。'
    result=dict(contract_id=card['id'],contract_key=contract_key(card),parent_task_id=card.get('parent_task_id'),status=card['status'],action=action,
        missing_fields=card['missing_fields'],source_span=card['source_span'],issues=card['issues'],message=text,tool_executed=False)
    return dict(**advance(state),contract_outcomes=[result],past_steps=[(state['plan'][0],json.dumps(result,ensure_ascii=False))])
