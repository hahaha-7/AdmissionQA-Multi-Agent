"""Collect results by parent, group and target without mixing evidence scopes."""
from copy import deepcopy
import json
from .planner import build_plan


def execute_card(card,store):
    return {'child_id':card['child_id'],'parent_task_id':card['parent_task_id'],
            'group_key':card['group_key'],'target':card['target'],'channel':card['channel'],
            'scope':deepcopy(card['scope']),'group_context':deepcopy(card['group_context']),
            'contract_state':card['contract']['state'],'evidence':store.execute(card)}


def summarize(plan,results):
    byid={r['child_id']:r for r in results}
    if len(byid)!=len(results) or set(byid)!={c['child_id'] for c in plan['cards']}:
        raise ValueError('Missing, duplicate or unrelated child results')
    for card in plan['cards']:
        result=byid[card['child_id']]
        if any(result[key]!=card[key] for key in ['parent_task_id','group_key','target','channel','scope']):
            raise ValueError('Child result scope or identity disagrees with the planned task')
    parents=[]
    for parent in plan['parents']:
        children=[byid[cid] for cid in parent['child_ids']]
        found=sum(r['evidence']['status']=='rows_returned' for r in children)
        if found==len(children):status='complete'
        elif found:status='partial'
        elif all(r['evidence']['status']=='no_evidence' for r in children):status='no_evidence'
        elif any(r['evidence']['status']=='tool_error' for r in children):status='tool_error'
        else:status='needs_resolution'
        parents.append({**parent,'status':status,'children':children})
    statuses=[p['status'] for p in parents]
    overall='complete' if all(s=='complete' for s in statuses) else 'partial' if any(
        r['evidence']['status']=='rows_returned' for r in results) else 'no_evidence' if all(s=='no_evidence' for s in statuses) else 'needs_resolution'
    return {'question':plan['question'],'status':overall,'parents':parents,
            'answer':render(parents),'final_llm_answer_generated':False}


def run_plan(plan,store):
    return summarize(plan,[execute_card(card,store) for card in plan['cards']])


def run_question(item,store):
    plan=build_plan(item)
    return {'plan':plan,'response':run_plan(plan,store)}


def render(parents):
    labels={'admission_min':'最低录取分','admitted_count':'实际录取人数','planned_count':'招生计划人数',
        'subject_requirement':'选科要求','tuition':'学费','policy_lodging':'住宿费','policy_reserve':'预留计划比例',
        'policy_broadcast':'广播电视编导录取规则','major_profile':'专业介绍'}
    lines=[]
    for parent in parents:
        for child in parent['children']:
            key=child['group_key'].removeprefix('name:')
            scope=child['scope'];label=labels.get(child['target'],child['target'])
            scope_text='、'.join('/'.join(v)+('年' if k=='year' else '') for k,v in scope.items())
            lines.append('【'+key+'】'+(' '+scope_text if scope_text else ''))
            evidence=child['evidence'];status=evidence['status']
            if status=='rows_returned':
                for row in evidence['results']:
                    semantic=row['semantic']
                    if child['target']=='major_profile':
                        lines.append(label+'：已取得官网介绍，原文发布日期为'+str(semantic['source_version'])+'；详见来源。')
                    else:
                        value=semantic.get('value','');unit=semantic.get('unit','')
                        if child['target']=='admission_min':unit='分'
                        elif child['target'] in ['admitted_count','planned_count']:unit='人'
                        elif child['target']=='tuition':unit='元/生/学年'
                        prefix='不超过' if semantic.get('operator')=='<=' else ''
                        lines.append(label+'：'+prefix+str(value)+unit+'。')
                for url in dict.fromkeys(p['url'] for p in evidence['provenance']):
                    lines.append('[官方资料]('+url+')')
            elif status=='no_evidence':lines.append('当前资料库未检索到适用于该条件的'+label+'依据。')
            elif status=='blocked':
                if evidence.get('reason')=='unsupported_metric':lines.append('该项数据暂时无法查询。')
                elif evidence.get('reason')=='unpaired_multi_field_scope':lines.append('请明确各年度与地区的对应关系。')
                else:lines.append('该组条件尚待确认，暂未查询。')
            else:lines.append('该部分资料暂时无法查询。')
            lines.append('')
    return '\n'.join(lines).strip()
