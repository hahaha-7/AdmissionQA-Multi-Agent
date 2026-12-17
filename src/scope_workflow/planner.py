"""Expand automatically detected references without flattening group tuples."""
from collections import Counter
from copy import deepcopy
from ._binding.open_parser import predict
from ._binding.open_aliases import OpenAliasRegistry
from ._binding.scope_compiler import compile_scopes

SQL_TARGETS={'admission_min','admitted_count','planned_count','subject_requirement','tuition'}
TEXT_TARGETS={'major_profile','policy_lodging','policy_reserve','policy_broadcast'}


def _channel(target):
    return 'sql' if target in SQL_TARGETS else 'text' if target in TEXT_TARGETS else 'unsupported'


def build_plan(item):
    clean={key:deepcopy(item[key]) for key in ['question','conditions','tasks']}
    parsed=predict(clean)
    registry=OpenAliasRegistry(clean)
    graph=parsed['graph'];frames={row['id']:row for row in graph['frames']}
    trace=parsed['parse_trace'];assignments=trace.get('condition_group_assignments',{})
    definitions=trace.get('definition_order',[])
    original_contracts={row['task']:row for row in parsed['contracts']}
    cmap={c['id']:c for c in clean['conditions']}
    cards=[];parents=[]

    def resolve_group(key):
        resolved=registry.resolve_relative(key,definitions) if key.startswith('relative:') else key
        if resolved is None:return None,'ambiguous_relative_reference'
        if resolved not in frames:return None,'undefined_group_reference'
        if resolved in registry.duplicate_keys:return None,'nonunique_group_definition'
        assigned=assignments.get(resolved,[])
        defined=bool(assigned) or resolved in definitions or resolved in registry.declared_keys
        if registry.unknown_literal(resolved,assigned):return None,'undefined_group_reference'
        if resolved.startswith('group:') and not defined:return None,'undefined_ordinal_reference'
        if resolved.startswith('item:') and not defined and int(resolved.split(':',1)[1])>len(clean['tasks']):
            return None,'undefined_ordinal_reference'
        return resolved,None

    def compile_one(task,key):
        sub={'question':clean['question'],'conditions':clean['conditions'],'tasks':[task]}
        one={'status':'automatically_expanded_from_predicted_graph','frames':graph['frames'],
             'task_links':[{'task':task['id'],'candidates':[key]}]}
        actual=compile_scopes(sub,one)['contracts'][0]
        context_task=deepcopy(task)
        context_task.update(accepted_fields=sorted({c['field'] for c in clean['conditions']}),required=[],single_valued=[])
        sub['tasks']=[context_task]
        context=compile_scopes(sub,one)['contracts'][0]
        return actual,context['slots']

    for task in clean['tasks']:
        tid=task['id'];target=task['target'];requested=trace.get('multi_group_requests',{}).get(tid)
        parent={'task_id':tid,'target':target,'task_span':[task['start'],task['end']],
                'requested_group_keys':requested,'child_ids':[]}
        candidates=[]
        if requested:
            for rawkey in requested:
                key,error=resolve_group(rawkey)
                if error:
                    contract={'task':tid,'target':target,'state':'clarify','reason':error,'slots':{},'condition_ids':[]}
                    candidates.append((rawkey,contract,{}))
                else:
                    actual,context=compile_one(task,key)
                    candidates.append((key,actual,context))
        else:
            actual=deepcopy(original_contracts[tid])
            keys=actual.get('reference_candidates',[])
            key=keys[0] if len(keys)==1 else 'unresolved'
            context={}
            if key in frames:
                _,context=compile_one(task,key)
            candidates=[(key,actual,context)]
        for key,contract,context in candidates:
            # More than one independent multi-valued field has no tuple pairing
            # in a flat contract. Do not invent a Cartesian product.
            multi=[f for f,values in contract['slots'].items() if len(values)>1]
            if contract['state']=='ready' and len(multi)>1:
                contract.update(state='review',reason='unpaired_multi_field_scope',slots={},condition_ids=[])
            variants=[(key,contract,context)]
            if contract['state']=='ready' and len(multi)==1:
                field=multi[0];variants=[]
                for value in contract['slots'][field]:
                    one=deepcopy(contract);one['slots'][field]=[value]
                    one['condition_ids']=[cid for cid in one['condition_ids']
                        if cmap[cid]['field']!=field or value in cmap[cid]['values']]
                    ctx=deepcopy(context);ctx[field]=[value]
                    variants.append((key+'|'+field+'='+value,one,ctx))
            for child_key,child_contract,child_context in variants:
                child_id=tid+'::'+str(len(parent['child_ids'])+1)
                channel=_channel(target)
                if channel=='unsupported':
                    child_contract.update(state='review',reason='unsupported_metric')
                card={'child_id':child_id,'parent_task_id':tid,'group_key':child_key,'target':target,'channel':channel,
                    'contract':child_contract,'group_context':child_context,
                    'scope':deepcopy(child_contract['slots']),
                    'upstream_mentions_and_tasks_supplied':True}
                cards.append(card);parent['child_ids'].append(child_id)
        parents.append(parent)
    if len(cards)>128:
        raise ValueError('Task expansion exceeds explicit execution budget; no partial silent truncation')
    return {'question':clean['question'],'parents':parents,'cards':cards,
            'parser_trace':trace,'predicted_graph':graph,'scope_version':'group-preserving-v1',
            'automatic_upstream_extraction':False}
