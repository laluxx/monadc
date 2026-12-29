"""Block-local shared XMM allocation, before checked typed instruction selection.

The stack frame remains canonical; resident SSA values need no stack traffic.
XMM1..5 are disjoint from the expression selectors' scratch registers.
V256 uses two independent low 128-bit halves (safe across vzeroupper).
Calls and CFG edge transfers are deliberately stack-only.
"""
from dataclasses import dataclass

BANK = (1, 2, 3, 4, 5)
WIDTH = {'f32': 1, 'f64': 1, 'v2i64': 1, 'v2f64': 1, 'v4f32': 1, 'v16i8': 1, 'v8i16': 1, 'v4i32': 1,
         'v4i64': 2, 'v4f64': 2}
PAIR_READS = {'copy', 'vreinterpret', 'vextract64', 'vinsert64',
              'vreduceadd', 'vsplit', 'store', 'return'}

@dataclass(frozen=True)
class Interval:
    local: int
    start: int
    end: int
    width: int
    reason: str = ''

@dataclass(frozen=True)
class Resident:
    registers: tuple
    home: int

def refs(value):
    """Checked SSA operand references; don't mistake literal integers for refs."""
    if isinstance(value, dict):
        for v in value.values():
            yield from refs(v)
    elif isinstance(value, (tuple, list)):
        if len(value) == 2 and value[0] == 'v' and type(value[1]) is int:
            yield value[1]
        else:
            for v in value:
                yield from refs(v)

def intervals(steps, types, terminal, edges=()):
    start, end, why = {}, {}, {}
    calls = []
    # Store steps don't define a local. Keep machine-order positions distinct.
    local = 0
    for pos, (expr, _) in enumerate(steps):
        op = expr['op']
        if op in ('call','icall','callvar','icallvar') or op.startswith('tlsgd'):
            calls.append(pos)
        for v in refs(expr):
            end[v] = pos
            if op in ('call','icall','callvar','icallvar'):
                why[v] = 'call-argument'
            elif WIDTH.get(types[v]) and op in ('pstore','pgather','gstore','tlsstore','gotstore','tlsiestore','tlsgdstore'):
                why[v] = 'external-memory-input-home'
            elif WIDTH.get(types[v]) and (op in ('vqudiv','vqurem','vqsdiv','vqsrem','vqshl','vqlshr','vqashr','vqdivconst','uitofp','fptoui','sin','cos','vqsitofp','vquitofp','vqfptosi','vqfptoui') or WIDTH.get(types[v]) == 2 and op not in PAIR_READS):
                why[v] = 'address-required'
        if op != 'store':
            start[local] = pos
            local += 1
    for v in refs(terminal):
        end[v] = len(steps)
    for v in refs(edges):
        end[v] = len(steps)
        why[v] = 'edge'
    result = []
    for v, t in enumerate(types):
        width = WIDTH.get(t)
        if not width:
            continue
        a, b = start[v], end.get(v, start[v])
        reason = why.get(v, '')
        if b == a:
            reason = 'unused'
        elif any(a < c <= b for c in calls):
            reason = 'call-live'
        result.append(Interval(v, a, b, width, reason))
    return result

def overlaps(a, b):
    # Inclusive positions: reads and result writes at the same instruction
    # cannot overlap, even though some operations would allow coalescing.
    return a.start <= b.end and b.start <= a.end

def valid(intervals_, plan):
    known = {i.local: i for i in intervals_}
    for v, colors in plan.items():
        i = known.get(v)
        if (not i or i.reason or len(colors) != i.width or
                len(set(colors)) != len(colors) or not set(colors) <= set(BANK)):
            return False
    assigned = list(plan.items())
    return all(not (set(c) & set(d) and overlaps(known[v], known[w]))
               for k, (v, c) in enumerate(assigned) for w, d in assigned[k+1:])

def allocate(steps, types, terminal, edges=()):
    ranges = intervals(steps, types, terminal, edges)
    plan, active = {}, []
    for i in sorted(ranges, key=lambda x: (x.start, x.local)):
        if i.reason:
            continue
        active = [(j, c) for j, c in active if j.end >= i.start]
        used = {r for _, colors in active for r in colors}
        free = tuple(r for r in BANK if r not in used)
        if len(free) >= i.width:
            plan[i.local] = free[:i.width]
            active.append((i, free[:i.width]))
    # No partial or unverified plan ever enters the selector.
    return plan if valid(ranges, plan) else {}
