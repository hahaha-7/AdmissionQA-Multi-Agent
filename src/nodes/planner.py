"""Structured request proposals compiled into source-grounded task contracts."""
from langchain_core.prompts import ChatPromptTemplate
from src.state import AgentState
from src.utils.llm import llm
from src.task_contract import Plan,compile_plan
from src.evidence_gateway import get_evidence_gateway
import json

system_prompt="""你为中北学院招生咨询提取任务与条件，不回答问题，不生成SQL。
返回scopes和tasks。每项id唯一。所有basis、source_text必须逐字连续引用用户原文；重复引用需给从0开始的occurrence，优先选足够长的唯一原文。
scopes每项给kind=query或evidence_description。year/province/subject_track/major为原文明示值；例如历史类可记历史，因为原文中含该值。绝不补默认年份、省份或专业。所有提供值都必须在该scope的basis里。
共享条件可由多个任务引用同一scope。年度/专业集合与比较须逐项列出scope并引用全部；不得把两个年度压成最后一个，不自动做跨省跨年的笛卡尔积。
继承仅在明确沿用/改动语义时使用inherit_from指向先前scope，basis只写变更依据，填写修改值，其余留空。明确未知字段可填unknown_fields并在basis保留对应原文。
tasks标明role=requested/background/negated，target=admission_min/planned_count/policy/major_profile/evidence_review/chat/unsupported，operation=lookup/compare/explain/assess_evidence/chat。
查具体最低分/计划人数用lookup或compare；问计划如何确定/谁公布是policy+explain；专业介绍为major_profile+explain。
背景里“某最低分记录/元数据缺失”不是执行查分请求。评估一份证据能否使用或处理资料冲突用evidence_review+assess_evidence；它不等于用户缺省份。可以保留background项，但不能让它替代实际请求。
证据描述范围必须kind=evidence_description；查询不能直接借用该范围。requested数字任务缺字段时保留空值，由程序点名追问。
source_text保留比较条件和请求动词，可让两个共享原文的请求引用同一完整片段。不要把不存在的完整句子拼成source_text。"""
system_prompt+='''
必须返回非空tasks，不能只返回scopes。问制定、公布、费用规则等机制时，即使出现“计划”或否定了人数查询，也仍须保留policy+explain请求；不要求为政策解释补齐省份、科类、专业。
引用可以使用包含整个并列结构的一段长原文。例：“2027年浙江法学历史类和物理类各招多少人？”应建立两个scope，两个basis都可逐字引用整句，分别填历史类/物理类；不得拼出原文不存在的“2027年浙江法学物理类”。
unknown_fields只表示用户明确说某字段未知；未提及的字段直接留空，不能把“分省分专业”标为省份、专业缺失。
若用户明确要求数值记录，如“分别给出记录/分科类回答/请查具体最低分”，并同时问冲突，应保留各数值lookup/compare请求及evidence_review请求。
若只问“能否根据这份资料确定某数值”，这是证据能否支持结论的evidence_review+assess_evidence请求，不是授权另查数据库的lookup。被评估的记录本身可记background，但必须另建requested的评估任务。评估请求可引用完整原句；不得把所评估记录的元数据缺失当成用户查询条件缺失。
'''
system_prompt+='''
仅共享部分条件时必须用inherit_fields，例如“同年章程”只从前一个scope继承year：inherit_from填写其id，inherit_fields=["year"]，year留空；不得继承省份、科类、专业。“该专业”仅继承major。无需创建新scope时，也可让任务引用已有共享scope。
只调用一次Plan，同时给scopes与tasks；不要拆成两个Plan工具调用。'''
system_prompt+='''
同一问题先查某专业分数、再介绍培养方向时，专业介绍任务可引用已有查询scope，不必在后半句捏造新的专业名称原文；这只是传递所问实体，不代表专业介绍页面在该查询年度生效。多个专业后仅说“该专业”而无明确指向时，保留unsupported核验任务，不任选一个。
普通发布日期、存档日期、原文网址和出处请求属于evidence_metadata+attributes，不是evidence_review；metadata_fields填published_date/url，depends_on指向已有查询或介绍任务id。保留日期不代表判断内容是否有效。与介绍同句时可保留在该任务中，勿额外制造冲突核验。指向不明时保留资料对象歧义。
如同句同时要求介绍或查询以及日期/网址，仍将属性请求单独列为evidence_metadata任务，depends_on指向前面的内容任务，勿因共用一句原文而遗漏属性。metadata_fields必须非空。
如原文明示招生类别、批次、宿舍类型、具体选科要求、专业组，可逐字填category、batch、room_type、subject_requirement、group_code；未声明时留空，不设默认值。subject_track指历史/物理等科类，subject_requirement指具体选科组合，两者不能混用。证据评估仍保留assess_evidence，不自行裁决。
'''
system_prompt+='''
“2025级新生/2025级同学”中的级表示入学届次，可在对应入学政策任务的条件组记year=2025并引用原句；“2025届毕业生”不能直接当作2025年招生或入学年度。页面发布日期也不是招生年度。
room_type仅用于原文明示几人间，如5人间/五人间；“宿舍”“公寓”“住校”等泛称不填写room_type，不补默认房型。明确两个房型时分别保留，无法区分时留待澄清。'''
system_prompt+='''
“按存档回答”只限定证据来源，并未请求发布日期或网址，不额外生成evidence_metadata；只有明确日期、出处等属性请求才生成属性任务。询问发布日期能不能作为政策生效依据，属于evidence_review+assess_evidence。
“现在只介绍/现在请介绍”常表示切换当前任务，不等于要求现行最新信息；只有明确现行、最新、当前有效等要求才作现行有效性判断。'''
system_prompt+='''
询问网页发布日期是否足以证明某政策适用，也属于证据评估，不是读取日期。一个评估请求可以引用多个条件范围，但不要为同一评估重复生成请求。住宿费、预留比例等政策数值问题仍属于policy，operation可为lookup或explain；不转成录取分数或计划人数SQL任务。'''
planner_prompt=ChatPromptTemplate.from_messages([('system',system_prompt),('user','用户原文：{question}\n\n程序核验反馈（不是用户原文）：{validation_feedback}')])
planner_chain=planner_prompt|llm.with_structured_output(Plan,method='function_calling',include_raw=True)

def parse_plan_response(response,audit):
    if isinstance(response,Plan):return response
    if isinstance(response,dict) and 'raw' in response:
        calls=response['raw'].tool_calls
        if len(calls)>1:
            # Accept only disjoint fields of one proposal, never merge rival full plans.
            merged={}
            for call in calls:
                args=call['args']
                if call['name']!='Plan' or not isinstance(args,dict) or not args or set(args)-{'scopes','tasks'} or set(args)&set(merged):raise ValueError('ambiguous_parallel_plans')
                merged.update(args)
            proposal=Plan.model_validate(merged);audit['disjoint_response_fragments_merged']=len(calls);return proposal
        if response.get('parsed') is None:raise ValueError('invalid_or_incomplete_Plan_response')
        return Plan.model_validate(response['parsed'])
    return Plan.model_validate(response)

def repair_preserves_requests(original,candidate):
    old=[c for c in original['cards'].values() if c['role']=='requested']
    new=[c for c in candidate['cards'].values() if c['role']=='requested']
    if not {c['target'] for c in old}<={c['target'] for c in new}:return False
    def canonical(values):
        return {k:(v.removesuffix('类') if k=='subject_track' else v) for k,v in values.items()}
    for c in old:
        if c['status']!='ready':continue
        if not any(n['target']==c['target'] and n['status']=='ready' and canonical(n['scope'])==canonical(c['scope']) for n in new):return False
    return True

def grounded_repair_hints(question,proposal,contract):
    """Offer literal quotes and validated scopes, never silently bind new values."""
    hints=[]
    for scope in proposal.scopes:
        actual=contract['scopes'][scope.id]
        if not actual['issues']:continue
        values=[getattr(scope,f) for f in ('year','province','subject_track','major') if getattr(scope,f) is not None]
        hints.append(dict(scope_id=scope.id,issues=actual['issues'],
            existing_grounded_scopes=[dict(id=s['id'],values=s['values'],basis=s['basis']) for s in contract['scopes'].values() if not s['issues'] and s['kind']=='query'],
            longer_literal_basis_candidate=question if values and all(v in question for v in values) else None,
            note='候选不是正确绑定标签；仅当该任务确实共享对应条件时引用既有scope，或使用包含条件的连续原文。不能扩大适用范围或删除请求。'))
    return hints

def planner_node(state:AgentState):
    question=state['messages'][-1].content
    audit=dict(repair_attempted=False,repair_accepted=False,initial_issues=[],remaining_issues=[])
    try:
        response=planner_chain.invoke({'question':question,'validation_feedback':'首次提取，请完整返回scopes与非空tasks。'})
        try:proposed=parse_plan_response(response,audit)
        except ValueError as exc:
            audit.update(repair_attempted=True,initial_issues=['invalid_proposal_schema:'+type(exc).__name__])
            response=planner_chain.invoke({'question':question,'validation_feedback':'上次结构化输出不完整或存在多个互斥Plan。请重新用一次Plan工具调用，同时给scopes和非空tasks，依据用户原文完整提取，不能只给条件。'})
            proposed=parse_plan_response(response,audit)
        gateway=get_evidence_gateway()
        majors={f.get('major_norm') for f in gateway.facts.values() if f.get('major_norm')}
        provinces={f.get('province') for f in gateway.facts.values() if f.get('province')}
        contract=compile_plan(question,proposed,majors,provinces)
        errors=lambda c:sorted({issue for card in c['cards'].values() for issue in card['issues']})
        audit['initial_issues']+=errors(contract)
        if audit['repair_attempted'] and not errors(contract):audit['repair_accepted']=True
        if errors(contract) and not audit['repair_attempted']:
            # One bounded correction for grounding/coverage errors, never an API retry loop.
            audit.update(repair_attempted=True,initial_proposal=proposed.model_dump())
            feedback=dict(instruction='上次引用或条件覆盖未通过。仅核对原文重建完整Plan；所有basis必须是连续原文，可扩大到包含共享条件的完整原句。不可为了通过核验删掉请求、比较项或改动条件。无法确定的关系保留unsupported，不猜填。',
                previous_proposal=proposed.model_dump(),validation_issues=audit['initial_issues'],
                grounded_options=grounded_repair_hints(question,proposed,contract))
            try:
                revised=parse_plan_response(planner_chain.invoke({'question':question,'validation_feedback':json.dumps(feedback,ensure_ascii=False)}),audit)
                candidate=compile_plan(question,revised,majors,provinces)
                audit['repair_issues']=errors(candidate)
                if not repair_preserves_requests(contract,candidate):audit['repair_issues'].append('repair_dropped_original_request_or_ready_scope')
                if not audit['repair_issues']:
                    contract=candidate;audit['repair_accepted']=True
            except Exception as exc:
                audit['repair_error_type']=type(exc).__name__
        audit['remaining_issues']=errors(contract)
    except Exception as exc:
        fallback=Plan.model_validate(dict(scopes=[],tasks=[dict(id='parse_review',source_text=question,role='requested',target='unsupported',operation='assess_evidence')]))
        contract=compile_plan(question,fallback)
        contract['cards']['parse_review:1']['issues'].append('proposal_validation_failed:'+type(exc).__name__)
        audit['remaining_issues']=contract['cards']['parse_review:1']['issues']
    return dict(plan=contract['plan'],plan_task_ids=contract['plan_task_ids'],task_contracts=contract['cards'],condition_scopes=contract['scopes'],task_contract_version=contract['contract_version'],planning_validation=audit)
