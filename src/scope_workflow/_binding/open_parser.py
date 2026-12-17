"""Open-identifier rule parser from text + supplied mention/task spans.

No reference labels, database, example IDs, split IDs or supplied semantic graphs.
This is an automatic engineering baseline, not a trained or novel NLP model.
"""
from collections import defaultdict
from copy import deepcopy
import re

from .scope_compiler import compile_scopes
from .open_aliases import OpenAliasRegistry

PUNCT = re.compile(r'[，,；;。！？!?：:]')
SHARED = re.compile(r'共用|共同范围|均为|两项都|都按|都选|都用|都是|只围绕|两项共')
DEFAULT = re.compile(r'先设为|为起点|共同范围先设')


def local_task(condition, tasks, question):
    def score(task):
        if condition['end'] <= task['start']:
            between = question[condition['end']:task['start']]
            gap = task['start'] - condition['end']
        else:
            between = question[task['end']:condition['start']]
            gap = condition['start'] - task['end']
        return (bool(re.search(r'和|与|以及|及|再看|再查', between)), gap, task['start'])
    return min(tasks, key=score)


def segments(question):
    result = []
    start = 0
    for match in PUNCT.finditer(question):
        if start < match.start():
            result.append({'start': start, 'end': match.start(), 'text': question[start:match.start()]})
        start = match.end()
    if start < len(question):
        result.append({'start': start, 'end': len(question), 'text': question[start:]})
    return result


def inactive_mentions(item):
    """Local polarity and explicitly superseded/background mention detection."""
    q = item['question']
    clauses = segments(q)
    cs = sorted(item['conditions'], key=lambda c: c['start'])
    excluded, reasons = set(), {}
    for c in cs:
        seg = next(s for s in clauses if s['start'] <= c['start'] < s['end'])
        previous = max([seg['start']] + [p['end'] for p in cs if seg['start'] <= p['end'] <= c['start'] and p['id'] != c['id']])
        following = min([seg['end']] + [p['start'] for p in cs if c['end'] <= p['start'] < seg['end'] and p['id'] != c['id']])
        before, after = q[previous:c['start']], q[c['end']:following]
        reason = None
        if re.search(r'(?<!是)不是|并非|不要(?:查|返回|拿)?|先排除|不查', before):
            reason = 'explicit_negative_before'
        elif re.search(r'不在本次|那份不用|仅是背景|仅作背景|只是背景|不用于查询', after):
            reason = 'explicit_negative_or_background_after'
        elif re.search(r'留着|留存|原先想用|原来想用|之前.*写成', before):
            later = q[c['end']:]
            if re.search(r'我问的是|这次只查|更正|完全不用|最终', later):
                reason = 'superseded_or_background_with_explicit_new_request'
        if reason:
            excluded.add(c['id'])
            reasons[c['id']] = reason
    return excluded, reasons


def _validate(item):
    q = item['question']
    if not item['tasks']:
        raise ValueError('at least one upstream task is required')
    for kind in ['conditions', 'tasks']:
        rows = item[kind]
        if len({r['id'] for r in rows}) != len(rows):
            raise ValueError('duplicate upstream ID')
        for row in rows:
            if not 0 <= row['start'] < row['end'] <= len(q):
                raise ValueError('invalid upstream span')


def parse_graph(item, use_reference=True, use_inheritance=True, use_override=True):
    _validate(item)
    q = item['question']
    tasks = sorted(item['tasks'], key=lambda t: t['start'])
    cs = sorted(item['conditions'], key=lambda c: c['start'])
    cmap = {c['id']: c for c in cs}
    excluded, negative_reasons = inactive_mentions(item)
    active = [c for c in cs if c['id'] not in excluded]
    registry = OpenAliasRegistry(item)
    parts = segments(q)
    for s in parts:
        s['conditions'] = [c for c in active if s['start'] <= c['start'] < s['end']]
        s['tasks'] = [t for t in tasks if s['start'] <= t['start'] < s['end']]
        s['aliases'] = registry.aliases(s['start'],s['end'])
    multi_group_requests = registry.multiple_group_task_requests(parts)
    # Single task can legitimately request two provinces/tracks/years. Keep explicit
    # alternatives; the compiler checks the task's supplied single-valued schema.
    has_symbolic_scope = bool(registry.definition_evidence or any(s['aliases'] for s in parts))
    if len(tasks) == 1 and not has_symbolic_scope:
        graph = {'status': 'automatic_text_rules', 'frames': [{'id': 'common',
            'mentions': [c['id'] for c in active], 'excludes': sorted(excluded)}],
            'task_links': [{'task': tasks[0]['id'], 'candidates': ['common']}]}
        return graph, {'inactive_reasons': negative_reasons, 'mode': 'single_task_with_schema', 'unresolved': [],
                       'registry_definitions':registry.definition_evidence,'multi_group_requests':{}}
    first_task = tasks[0]['start'] if tasks else len(q)
    task_default = {t['id']: f'item:{i+1}' for i, t in enumerate(tasks)}
    assigned = defaultdict(list)
    frame_start = {}
    explicit_frames = set()
    common = []
    reasons = defaultdict(list)
    task_keys = {}
    definition_keys = []
    relative_task_refs = {}
    unresolved = []
    warnings = []

    def put(key, c, reason):
        if c['id'] not in assigned[key]:
            assigned[key].append(c['id'])
            reasons[key].append(reason)
        frame_start[key] = min(frame_start.get(key, c['start']), c['start'])

    # Anonymous complete packets before any task, as in "先记两组: ...; ...".
    # Only split when repeated fields establish distinct packets. Shared singleton
    # fields outside those packets are not cloned into a guessed group.
    prefix = [c for c in active if c['end'] <= first_task]
    field_count = defaultdict(int)
    for c in prefix:
        field_count[c['field']] += 1
    global_count = defaultdict(int)
    for c in active:
        global_count[c['field']] += 1
    anonymous_members = {}
    prefix_has_alias = any(s['aliases'] and s['conditions'] for s in parts if s['end'] <= first_task)
    explicit_group_intro = bool(re.search(r'(?:[0-9一二两三四五六七八九十百]+|多)组(?:条件)?', q[:first_task]))
    if explicit_group_intro and not prefix_has_alias:
        packets, packet, seen = [], [], set()
        for c in prefix:
            if field_count[c['field']] <= 1:
                continue
            if c['field'] in seen:
                packets.append(packet)
                packet, seen = [], set()
            packet.append(c)
            seen.add(c['field'])
        if packet:
            packets.append(packet)
        if len(packets) >= 2:
            for i, packet in enumerate(packets):
                key = f'group:{i+1}'
                definition_keys.append(key)
                for c in packet:
                    anonymous_members[c['id']] = key

    # Identify task-local aliases first; conditions in later clauses can attach
    # to the same explicit item even when the metric anchor appears much later.
    for s in parts:
        for t in s['tasks']:
            if not s['aliases']:
                continue
            previous_end = max([s['start']] + [v['end'] for v in s['tasks'] if v['end'] <= t['start']])
            next_start = min([s['end']] + [v['start'] for v in s['tasks'] if v['start'] >= t['end']])
            before = [a for a in s['aliases'] if previous_end <= a[1] < t['start']]
            after = [a for a in s['aliases'] if t['end'] <= a[1] < next_start]
            if not before and not after:
                continue
            alias = before[-1] if before else after[0]
            if alias[0].startswith('relative:'):
                relative_task_refs[t['id']] = alias[0]
            else:
                task_keys[t['id']] = alias[0]

    # Stateful clause analysis uses text position, not semantic task IDs.
    carry = None
    root_default_active = False
    for s in parts:
        conditions = s['conditions']
        aliases = s['aliases']
        local_tasks = s['tasks']
        shared = bool(SHARED.search(s['text']))
        if aliases:
            # Multiple same-clause item/label declarations require a finer parse;
            # preserve uncertainty instead of arbitrarily assigning the first.
            distinct_aliases = list(dict.fromkeys(a[0] for a in aliases))
            if len(distinct_aliases) == 1:
                key = distinct_aliases[0]
                if key.startswith('relative:') and conditions:
                    key = 'group:1' if key.endswith('first') else 'group:2'
                if not key.startswith('relative:'):
                    carry = key
                    explicit_frames.add(key)
                    if conditions and key not in definition_keys:
                        definition_keys.append(key)
            elif conditions:
                carry = None
                warnings.append({'span': [s['start'], s['end']], 'reason': 'multiple_aliases_split_by_condition_position'})
        if local_tasks:
            if len(local_tasks) == 1:
                t = local_tasks[0]
                if t['id'] not in relative_task_refs:
                    carry = task_keys.get(t['id'], task_default[t['id']])
            else:
                carry = None
        if DEFAULT.search(s['text']) or (conditions and '为起点' in s['text']):
            root_default_active = True
        if not conditions:
            continue
        if shared:
            for c in conditions:
                if c['id'] not in common:
                    common.append(c['id'])
            # Shared declaration does not erase an earlier explicit item mapping.
            continue
        for c in conditions:
            if len(aliases) > 1:
                before = [a for a in aliases if a[1] <= c['start']]
                if before:
                    key = before[-1][0]
                    if key.startswith('relative:'):
                        key = 'group:1' if key.endswith('first') else 'group:2'
                    put(key, c, 'multiple_explicit_alias_definitions')
                    explicit_frames.add(key)
                    if key not in definition_keys:
                        definition_keys.append(key)
                else:
                    unresolved.append({'condition': c['id'], 'reason': 'no_resolved_alias_in_multi_alias_clause'})
            elif c['id'] in anonymous_members:
                put(anonymous_members[c['id']], c, 'ordered_condition_packet')
            elif aliases and carry is not None:
                put(carry, c, 'explicit_alias_condition_scope')
            elif c['end'] <= first_task and not aliases:
                # A default introductory scope may later be overridden by local
                # clauses. Otherwise only singleton fields are implicit shared.
                if root_default_active or global_count[c['field']] == 1:
                    common.append(c['id'])
                elif len(local_tasks) > 1:
                    nearest = local_task(c, local_tasks, q)
                    put(task_default[nearest['id']], c, 'local_condition_in_multi_task_clause')
                elif carry is not None:
                    put(carry, c, 'continued_group_definition')
                else:
                    # Before a locally anchored first task, repeated fields are
                    # provisionally attached to that first request, not all tasks.
                    put(task_default[tasks[0]['id']], c, 'prefix_local_request')
            elif local_tasks and len(local_tasks) == 1 and not root_default_active:
                put(carry or task_default[local_tasks[0]['id']], c, 'same_clause_as_task')
            elif len(local_tasks) > 1:
                nearest = local_task(c, local_tasks, q)
                put(task_default[nearest['id']], c, 'local_condition_in_multi_task_clause')
            elif carry is not None:
                put(carry, c, 'continued_local_scope')
            else:
                common.append(c['id'])
    common = list(dict.fromkeys(common))
    # Conditions physically located in explicitly named frames never become a
    # universal singleton merely because no second occurrence was supplied.
    local_ids = {cid for key in explicit_frames for cid in assigned[key]}
    common = [cid for cid in common if cid not in local_ids]
    # Definition order and request order remain distinct. Pair-relative forms
    # require two candidates; first/last forms may refer to an arbitrary count.
    definitions = sorted(set(definition_keys), key=lambda key: frame_start.get(key, len(q)))
    if (len(definitions) == len(tasks) and re.search(r'分别对应|顺序不变|依次对应', q)):
        for t, key in zip(tasks, definitions):
            task_keys.setdefault(t['id'], key)
    for tid, relative in relative_task_refs.items():
        task_keys[tid] = registry.resolve_relative(relative,definitions)
        if task_keys[tid] is None:
            unresolved.append({'task': tid, 'reason': 'relative_reference_without_unique_antecedent_set'})
    if not use_reference:
        # Explicit definitions remain; replace symbolic task references by the
        # naive same-order mapping. This is a declared diagnostic ablation.
        if len(definitions) == len(tasks):
            task_keys = {t['id']: key for t, key in zip(tasks, definitions)}
        else:
            task_keys = {t['id']: task_default[t['id']] for t in tasks}
    for tid,keys in multi_group_requests.items():
        task_keys[tid]=None
        unresolved.append({'task':tid,'reason':'grouped_multi_target_needs_task_decomposition','requested_groups':keys})
    common_fields = {cmap[cid]['field'] for cid in common}
    # Inactive mention != globally forbidden canonical value. A local "not
    # 2024" must not prohibit another task's positively stated 2024. Apply a
    # value ban only when its local task/item or universal scope is explicit.
    scoped_bans = defaultdict(list)
    for s in parts:
        denied = [c for c in cs if c['id'] in excluded and s['start'] <= c['start'] < s['end']
                  and negative_reasons[c['id']] != 'superseded_or_background_with_explicit_new_request']
        aliases = list(dict.fromkeys(a[0] for a in s['aliases']))
        if len(aliases) == 1 and not aliases[0].startswith('relative:'):
            scoped_bans[aliases[0]].extend(c['id'] for c in denied)
        elif len(s['tasks']) == 1:
            t = s['tasks'][0]
            key = task_keys.get(t['id'], task_default[t['id']])
            if key is not None:
                scoped_bans[key].extend(c['id'] for c in denied)
        elif re.search(r'两项都不|均不|一律不', s['text']):
            scoped_bans['common'].extend(c['id'] for c in denied)
    frames = [{'id': 'common', 'mentions': common, 'excludes': sorted(scoped_bans['common'])}]
    all_keys = set(assigned) | {key for key in task_keys.values() if key is not None}
    all_keys |= set(task_default.values()) | (set(scoped_bans) - {'common'})
    for key in sorted(all_keys):
        ids = assigned[key]
        byfield = defaultdict(list)
        for cid in ids:
            byfield[cmap[cid]['field']].append(cid)
        frame = {'id': key, 'mentions': [], 'excludes': sorted(scoped_bans[key])}
        if use_inheritance:
            frame['parent'] = 'common'
        for field, field_ids in byfield.items():
            if use_override and use_inheritance and field in common_fields:
                frame.setdefault('overrides', []).append({'field': field, 'conditions': field_ids,
                    'reason': 'explicit/local field scope: ' + ','.join(sorted(set(reasons[key])))})
            else:
                frame['mentions'].extend(field_ids)
        if not use_inheritance:
            frame['excludes'] = sorted(set(frame['excludes']) | set(scoped_bans['common']))
        frames.append(frame)
    links = []
    for t in tasks:
        key = task_keys.get(t['id'], task_default[t['id']])
        ordinal_undefined = False
        if key is not None and key.startswith(('group:','item:')):
            explicitly_defined = bool(assigned[key]) or key in definition_keys or key in registry.declared_keys
            ordinal_undefined = (not explicitly_defined and
                (key.startswith('group:') or int(key.split(':',1)[1]) > len(tasks)))
        if key is None or ordinal_undefined or key in registry.duplicate_keys or registry.unknown_literal(key,assigned[key]):
            candidates = []
            if key is not None:
                unresolved.append({'task':t['id'],'reference':key,'reason':
                    'undefined_ordinal_reference' if ordinal_undefined else
                    'nonunique_group_definition' if key in registry.duplicate_keys else 'undefined_group_reference'})
        elif not assigned[key] and not scoped_bans[key] and key not in explicit_frames and not relative_task_refs.get(t['id']):
            # A truly common-only request uses the common frame directly.
            candidates = ['common']
        else:
            candidates = [key]
        links.append({'task': t['id'], 'candidates': candidates})
    graph = {'status': 'automatic_text_rules', 'frames': frames, 'task_links': links}
    trace = {'inactive_reasons': negative_reasons, 'definition_order': definitions,
             'task_references': task_keys, 'common_condition_ids': common,
             'condition_group_assignments': dict(assigned), 'unresolved': unresolved,
             'warnings':warnings,'registry_definitions':registry.definition_evidence,
             'multi_group_requests':multi_group_requests,
             'operations': {'reference': use_reference, 'inheritance': use_inheritance, 'override': use_override}}
    return graph, trace


def predict(item, use_reference=True, use_inheritance=True, use_override=True):
    # Only the explicitly listed upstream inputs are forwarded to the parser.
    clean = {'question': item['question'], 'conditions': deepcopy(item['conditions']), 'tasks': deepcopy(item['tasks'])}
    graph, trace = parse_graph(clean, use_reference, use_inheritance, use_override)
    compiled = compile_scopes(clean, graph)
    contracts = {r['task']: r for r in compiled['contracts']}
    for tid,groups in trace.get('multi_group_requests',{}).items():
        # A fully specified grouped request is a system decomposition issue,
        # not missing user information. Never flatten tuples into cross-product IN.
        contracts[tid].update(state='review',reason='requires_grouped_task_decomposition',
                              requested_group_candidates=groups,slots={},condition_ids=[])
    edges = [{'condition': c['id'], 'task': t['id'],
              'label': int(c['id'] in contracts[t['id']]['condition_ids'])}
             for c in item['conditions'] for t in item['tasks']]
    # Unknown contributes false negatives in binary metrics, and is separately
    # reported. Execution always obeys the compiled unresolved/review state.
    return {'id': item.get('id'), 'edges': edges, 'graph': graph, 'parse_trace': trace,
            'contracts': list(contracts.values()), 'automatic_group_and_reference_prediction': True,
            'upstream_mentions_and_tasks_supplied': True, 'method_family': 'deterministic_open_alias_rules'}


def flat_clause_predict(item):
    """Stronger direct-edge rule baseline sharing polarity and clause analysis.

    No symbolic group/reference matching or inheritance graph. Every eligible
    field chooses the nearest same-clause mention, else nearest mention overall;
    singleton/multivalued fields are shared. Values are never database-selected.
    """
    excluded, _ = inactive_mentions(item)
    parts = segments(item['question'])
    edges = []
    for t in item['tasks']:
        s = next(s for s in parts if s['start'] <= t['start'] < s['end'])
        selected = set()
        for field in t['accepted_fields']:
            same = [c for c in item['conditions'] if c['field'] == field and c['id'] not in excluded]
            if field not in t['single_valued'] or len(same) <= 1:
                selected.update(c['id'] for c in same)
            elif same:
                local = [c for c in same if s['start'] <= c['start'] < s['end']]
                chosen = min(local or same, key=lambda c: (min(abs(c['start']-t['end']), abs(c['end']-t['start'])), c['start']))
                selected.add(chosen['id'])
        edges.extend({'condition': c['id'], 'task': t['id'], 'label': int(c['id'] in selected)} for c in item['conditions'])
    return {'id': item['id'], 'edges': edges}
