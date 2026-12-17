from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from src.state import AgentState
from src.utils.llm import llm
from src.evidence_adjudication import get_evidence_service,render_decision,outcome,card_scope
from src.task_contract import contract_key

# ==========================================
# 1. 综合汇总专员的 Prompt 设计
# ==========================================
synthesizer_prompt = ChatPromptTemplate.from_messages([
    ("system", """你是一个热情、专业的【中北学院】招生办老师。
你的任务是：根据其他后台专员为你提供的【查证事实】，来回答用户的【原始问题】。

【工作原则】：
1. 必须且只能基于【查证事实】作答，严禁脑补或编造任何分数、位次和政策！
2. 如果事实中包含报错信息，请委婉地向同学说明该部分数据暂时无法查询，但要输出已查到的其他有效信息。
3. 语气要亲切、自然，展现出大学老师的耐心。可以使用适当的 emoji 增加亲和力。
4. 注意排版的美观性，关键的分数、专业名、核心条件请使用 **粗体** 标注，条理清晰。
5. official_evidence_v1工具结果中，事实须标注evidence_id与source.url，区分published_date与admission_year，不把专业介绍发布日期当招生年度。
6. no_records只表示快照无匹配记录；tool_error或unverified_result不能作为事实。candidates_returned仅为文本候选，须核对原文支持，不能声称已完成语义核验或冲突裁决。
7. 未声明范围不自动等于不限，保留收费调整等限定；资料快照不保证现行有效性。
8. 契约结果action=clarify时，必须明确追问missing_fields所列条件；action=review是任务关系或证据待核实，不能改称资料库没有数据，也不能要求用户补已给出的省份。action=skip不得作为已查询结果。分别保留比较项和各contract_id的口径。
"""),
    ("user", "【同学的原始问题】：\n{question}\n\n【后台专员提供的查证事实】：\n{facts}")
])

def synthesizer_node(state: AgentState):
    """
    综合汇总节点：将所有任务的执行结果揉成一段完美的人类语言。
    """
    if state.get('task_contracts'):
        # Contract-backed decisions are rendered directly, so a polishing model
        # cannot silently choose an unresolved value or omit a clarification.
        decisions=list(state.get('evidence_decisions',[]));added=[];lines=[];rendered_review=set()
        keys={cid:contract_key(c) for cid,c in state['task_contracts'].items()}
        byid={d['contract_id']:d for d in decisions if d.get('contract_key')==keys.get(d['contract_id'])}
        outcomes={o['contract_id']:o for o in state.get('contract_outcomes',[]) if o.get('contract_key')==keys.get(o['contract_id'])}
        for card in state['task_contracts'].values():
            if card['role']!='requested' or card['status']=='skip':continue
            d=byid.get(card['id'])
            if card['channel']=='sql':
                executed=outcomes.get(card['id'],{}).get('action') in {'tool_result','evidence_reused'}
                d=get_evidence_service().resolve(card['target'],card_scope(card)) if executed else outcome('task_not_executed')
                d.update(contract_id=card['id'],parent_task_id=card.get('parent_task_id'),contract_key=contract_key(card));added.append(d)
            if d:
                if card['operation']=='assess_evidence':
                    parent=card.get('parent_task_id',card['id'])
                    if parent in rendered_review:continue
                    rendered_review.add(parent)
                lines.append(card['source_text']+'\n'+render_decision(d))
            elif card['id'] in outcomes:lines.append(outcomes[card['id']]['message'])
            else:lines.append(card['source_text']+'\n该子任务尚未取得可核验结果。')
        return dict(messages=[AIMessage(content='\n\n'.join(dict.fromkeys(lines)) or '该请求未执行事实查询。')],evidence_decisions=added)
    pending=[r['message'] for r in state.get('contract_outcomes',[]) if r.get('action') in {'clarify','review'}]
    if pending and not state.get('tool_evidence'):
        return {'messages':[AIMessage(content='\n'.join(dict.fromkeys(pending)))]}
    print("\n✨ [Synthesizer] 调度中心已确认任务全部完成，正在撰写最终报告...")
    
    # 1. 提取用户的原始问题 (通常是消息列表里的最后一条用户的发言)
    original_question = state["messages"][-1].content
    
    # 2. 组装所有执行专员交上来的"证据"
    past_steps = state.get("past_steps", [])
    facts = ""
    for i, (task_name, task_result) in enumerate(past_steps, 1):
        facts += "--- 事实 " + str(i) + " ---\n【执行任务】：" + task_name + "\n【查证结果】：" + str(task_result) + "\n\n"
        
    print("📦 [Synthesizer] 收集到的证据池：\n" + facts)
    
    # 转义变量中的大括号，避免模板解析错误
    # Values are not reparsed as templates; preserve evidence JSON unchanged.
    
    # 3. 唤醒大模型进行最终的润色和总结
    chain = synthesizer_prompt | llm
    response = chain.invoke({
        "question": original_question,
        "facts": facts
    })
    
    final_answer = response.content
    print("🎉 [Synthesizer] 最终回复撰写完毕！")
    
    # 4. 完美谢幕：
    # - 将最终回答打包成 AIMessage 追加到聊天记录中供前端展示
    # - (可选) 可以选择在这里清空 past_steps，不过通常前端新起一次对话时会重置 state
    return {
        "messages": [AIMessage(content=final_answer)]
    }
