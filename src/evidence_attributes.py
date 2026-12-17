"""Source attributes belong to existing evidence, not a new conflict claim."""
import re

def assesses_evidence(text):
    return bool(re.search(r'冲突|矛盾|不一致|更正|失效|能否|可信|真假|元数据缺失|来源不同|日期不同|是否(?:可靠|官方|有效)|(?:是否|可否|能不能|可不可以).{0,24}(?:依据|生效|有效|适用|可靠|采信)|(?:当作|作为).{0,18}(?:生效|有效).{0,5}依据|评估.{0,10}(?:资料|证据)',text))

def attribute_fields(text):
    fields=[]
    if re.search(r'发布日期|发布时间|存档日期|更新日期|更新时间|什么时候发布|何时发布',text):fields.append('published_date')
    if re.search(r'来源|出处|网址|原文链接|来源链接',text):fields.append('url')
    return fields

def requested_attributes(text):
    if assesses_evidence(text):return []
    if re.search(r'最低分|计划人数|招生人数|培养目标|培养方向|如何确定',text):return []
    return attribute_fields(text)

def bind_attribute_tasks(compiled):
    cards=compiled['cards'];order=list(cards)
    for position,cid in enumerate(order):
        card=cards[cid]
        if card['target']!='evidence_metadata' or card['role']!='requested' or card['issues']:continue
        earlier=[cards[x] for x in order[:position] if cards[x]['role']=='requested' and cards[x]['target'] in {'admission_min','planned_count','policy','major_profile'} and cards[x]['channel'] in {'sql','text'}]
        if card.get('depends_on_task'):earlier=[c for c in earlier if c.get('parent_task_id')==card['depends_on_task']]
        elif re.search(r'介绍|页面',card['source_text']):earlier=[c for c in earlier if c['target'] in {'major_profile','policy'}]
        if card['scope'].get('major'):earlier=[c for c in earlier if c['scope'].get('major')==card['scope']['major']]
        if not earlier:
            card.update(status='needs_clarification',missing_fields=['evidence_reference']);continue
        parent=earlier[-1]['parent_task_id']
        card.update(depends_on_cards=[c['id'] for c in earlier if c['parent_task_id']==parent],status='metadata_ready')

def metadata_node(state):
    from src.task_contract import active_card,advance,contract_key
    card=active_card(state);fields=card['metadata_fields'];dependencies=card.get('depends_on_cards',[])
    original_ids={o.get('reused_from_contract_id') for o in state.get('contract_outcomes',[]) if o.get('contract_id') in dependencies}
    evidence={e['evidence_id']:e for b in state.get('tool_evidence',[]) if b.get('contract_id') in set(dependencies)|original_ids and b.get('status') not in {'tool_error','unverified_result'} for e in b.get('evidence',[]) if e.get('verification',{}).get('provenance_checked')}
    attributes=[dict(evidence_id=id,source_url=e['source'].get('url'),values={f:e['source'].get(f) for f in fields}) for id,e in evidence.items()]
    decision=dict(contract_id=card['id'],contract_key=contract_key(card),parent_task_id=card['parent_task_id'],status='evidence_attributes' if attributes else 'metadata_reference_unavailable',
        decision='adopt' if attributes else 'unresolved',selected_ids=list(evidence),missing_fields=[],attributes=attributes,current_effectiveness_verified=False)
    from src.evidence_adjudication import render_decision
    result=dict(contract_id=card['id'],contract_key=contract_key(card),action='metadata' if attributes else 'review',status=decision['status'],missing_fields=[],
        message=render_decision(decision),tool_executed=False,depends_on_cards=dependencies)
    return dict(**advance(state),contract_outcomes=[result],evidence_decisions=[decision],past_steps=[(state['plan'][0],result['message'])])
