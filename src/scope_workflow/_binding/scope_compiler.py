"""Compile SUPPLIED semantic frames, never infer them from a reference matrix.

Conventional, deterministic baseline infrastructure, not an originality claim.
No language parser, classifier, learned reference resolver or DB is implemented here.
Unknown reference/field stays unknown; there is no nearest/evidence-based fallback.
"""
from copy import deepcopy


def _index(rows, kind):
    result = {}
    for row in rows:
        key = row['id']
        if key in result:
            raise ValueError(f'duplicate {kind} id: {key}')
        result[key] = row
    return result


def compile_scopes(item, graph):
    """Return traced contracts from externally supplied group/reference semantics.

    frames: id, parent?, mentions?, overrides?, excludes?, uncertain_fields?.
    Overrides need field/conditions/reason; only that field is replaced.
    task_links: {task: task_id, candidates: [frame_id, ...]}.
    A 0- or multi-candidate reference never becomes a unique binding.
    """
    conditions = _index(item['conditions'], 'condition')
    tasks = _index(item['tasks'], 'task')
    frames = _index(graph['frames'], 'frame')
    links = {}
    for link in graph['task_links']:
        tid = link['task']
        if tid not in tasks or tid in links:
            raise ValueError('unknown or duplicate task link')
        if len(set(link['candidates'])) != len(link['candidates']):
            raise ValueError('duplicate reference candidate')
        if any(fid not in frames for fid in link['candidates']):
            raise ValueError('unknown frame reference')
        links[tid] = link
    if set(links) != set(tasks):
        raise ValueError('one explicit link entry is required for every supplied task')
    for condition in conditions.values():
        if not condition['values'] or not all(isinstance(v, str) for v in condition['values']):
            raise ValueError('condition values must be nonempty strings')
    cache, visiting = {}, set()

    def resolve(fid):
        if fid in cache:
            return deepcopy(cache[fid])
        if fid in visiting:
            raise ValueError('cyclic frame inheritance')
        if fid not in frames:
            raise ValueError('unknown parent frame')
        visiting.add(fid)
        frame = frames[fid]
        if frame.get('parent'):
            state = resolve(frame['parent'])
            state['trace'].append({'event': 'inherit', 'frame': fid, 'parent': frame['parent']})
        else:
            state = {'supports': {}, 'excluded': [], 'unknown': set(), 'trace': []}
        for cid in frame.get('mentions', []):
            if cid not in conditions:
                raise ValueError('unknown condition mention')
            field = conditions[cid]['field']
            if cid not in state['supports'].setdefault(field, []):
                state['supports'][field].append(cid)
            state['trace'].append({'event': 'add_support', 'frame': fid, 'condition': cid, 'field': field})
        overridden = set()
        for operation in frame.get('overrides', []):
            field, ids = operation['field'], operation['conditions']
            if field in overridden:
                raise ValueError('two same-level overrides of one field need explicit adjudication')
            if (not ids or len(ids) != len(set(ids)) or not isinstance(operation.get('reason'), str)
                    or not operation['reason'].strip()):
                raise ValueError('override requires explicit new support and a stated linguistic reason')
            if any(cid not in conditions or conditions[cid]['field'] != field for cid in ids):
                raise ValueError('override field mismatch or unknown condition')
            old = state['supports'].get(field, [])
            state['supports'][field] = list(ids)
            # An explicit, resolved override can discharge an inherited uncertainty.
            state['unknown'].discard(field)
            state['trace'].append({'event': 'override', 'frame': fid, 'field': field,
                                   'superseded_condition_ids': old, 'active_condition_ids': list(ids),
                                   'reason': operation['reason']})
            overridden.add(field)
        for cid in frame.get('excludes', []):
            if cid not in conditions:
                raise ValueError('unknown excluded mention')
            if cid not in state['excluded']:
                state['excluded'].append(cid)
            state['trace'].append({'event': 'exclude', 'frame': fid, 'condition': cid})
        for field in frame.get('uncertain_fields', []):
            state['unknown'].add(field)
            state['trace'].append({'event': 'unresolved_field', 'frame': fid, 'field': field})
        visiting.remove(fid)
        cache[fid] = deepcopy(state)
        return state

    # Validate every supplied frame, even if unused, so a hidden cycle cannot pass.
    for fid in frames:
        resolve(fid)
    results = []
    for tid, task in tasks.items():
        required, accepted = set(task['required']), set(task['accepted_fields'])
        if not required <= accepted:
            raise ValueError('required field is not accepted by task')
        candidates = links[tid]['candidates']
        if len(candidates) != 1:
            results.append({'task': tid, 'target': task['target'], 'state': 'clarify',
                'reason': 'unresolved_reference', 'reference_candidates': list(candidates),
                'slots': {}, 'condition_ids': [], 'missing_fields': sorted(required),
                'conflict_fields': [], 'unknown_fields': [], 'trace': []})
            continue
        state = resolve(candidates[0])
        slots, active_ids = {}, []
        unknown = sorted(state['unknown'] & accepted)
        for field, ids in state['supports'].items():
            if field not in accepted or field in unknown:
                continue
            active_ids.extend(ids)
            slots[field] = sorted({value for cid in ids for value in conditions[cid]['values']})
        bans = {(conditions[cid]['field'], value) for cid in state['excluded'] for value in conditions[cid]['values']}
        exclusion_hits = sorted({field for field, values in slots.items() for value in values if (field, value) in bans})
        conflict = sorted(set(exclusion_hits) | {field for field in task['single_valued'] if len(slots.get(field, [])) > 1})
        missing = sorted(required - set(slots))
        status = 'review' if conflict else 'clarify' if missing or unknown else 'ready'
        results.append({'task': tid, 'target': task['target'], 'state': status,
            'reason': 'conflicting_effective_constraints' if conflict else
                      'missing_or_unknown_scope' if missing or unknown else 'resolved_supplied_graph',
            'reference_candidates': list(candidates), 'slots': slots,
            'condition_ids': sorted(set(active_ids)), 'missing_fields': missing,
            'conflict_fields': conflict, 'unknown_fields': unknown, 'exclusion_conflicts': exclusion_hits,
            'excluded_condition_ids': sorted(state['excluded']), 'trace': state['trace']})
    return {'contracts': results, 'automatic_semantic_extraction': False,
            'input_graph_status': graph.get('status', 'externally_supplied_unverified'),
            'learned_model_or_db_used': False}
