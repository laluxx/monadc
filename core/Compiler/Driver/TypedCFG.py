"""Portable Cycle 47 reference compiler: typed CFG + shared word/SSE2 selector.

The input is explicit represented SSA JSON. Function parameters + the current
block parameters use p; prior value-producing steps use v. Stores do not
produce values. Private cells are zero-initialized once. Edge arguments are
parallel, with typed staging separate from shared block-prefix homes. Internal rel32
branches bind only checked block labels; external calls remain ELF relocations.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from collections import deque
import struct
import sys
import ScalarFP as fp
import WordRegisters as wr
from StaticLink import (LinkError, require, align, symbol_name, read_contracts,
                        link_objects, reference_parts, reference_prefix, MAX_OBJECTS, MAX_TEXT)

MAX_BLOCKS, MAX_HOMES = 256, 16384


@dataclass(frozen=True)
class CheckedBlock:
    params: tuple[str, ...]
    steps: tuple[tuple[dict, str | None], ...]
    locals: tuple[str, ...]
    term: dict


@dataclass(frozen=True)
class CheckedCFG:
    name: str
    params: tuple[str, ...]
    cells: tuple[str, ...]
    result: str
    blocks: tuple[CheckedBlock, ...]
    variadic: bool = False


def representations(types,limit,label):
    require(isinstance(types,list) and len(types)<=limit and all(t in fp.TYPES for t in types),
            f'{label} representations or limit')
    return tuple(types)


def lift_linear(f):
    fp.variadic.fields(f,('name','params','result','body','return'),'straight-line function')
    result=dict(name=f['name'],params=f['params'],result=f['result'],cells=[],
                blocks=[dict(params=[],body=f['body'],term=dict(op='return',arg=f['return']))])
    if 'variadic' in f: result['variadic']=f['variadic']
    return result


def checked_cell(expr,cells):
    cell=expr['cell']
    require(type(cell) is int and 0<=cell<len(cells),'unknown private cell')
    return cells[cell]


def check_module(document, enabled=True, packed_enabled=False, wide_abi=False,fma_enabled=False):
    require(enabled is True,'SSE2 feature disabled')
    signatures=fp.module_declarations(document,wide_abi,packed_enabled)
    raw=document['functions']
    require(isinstance(raw,list) and 0<len(raw)<=MAX_OBJECTS,'function count')
    require(len(raw)+len(signatures)<=MAX_OBJECTS,'combined function limit')
    functions=[]
    for source in raw:
        require(isinstance(source,dict),'invalid function')
        f=source if 'blocks' in source else lift_linear(source)
        fp.variadic.fields(f,('name','params','result','cells','blocks'),'CFG function')
        name, result=f['name'],f['result']
        require(symbol_name(name) and name not in signatures,'invalid or duplicate function')
        params=representations(f['params'],fp.MAX_PARAMS,'function params')
        cells=representations(f['cells'],fp.MAX_PARAMS,'private cells')
        require(result in fp.TYPES,'unknown function result')
        require(wide_abi or not any(t in fp.wide.TYPES for t in (*params,result)), 'wide SysV function ABI requires AVX')
        require(isinstance(f['blocks'],list) and 0<len(f['blocks'])<=MAX_BLOCKS,'block limit')
        functions.append((f,params,cells))
        signatures[name]=fp.variadic.declaration(f,params,result)
    fp.glob.validate_initializers(document,signatures)
    checked=[]
    for f,params,cells in functions:
        name,result,blocks=f['name'],f['result'],f['blocks']
        param_types=[]
        for block in blocks:
            fp.record(block,('params','body','term'),'block')
            param_types.append(representations(block['params'],fp.MAX_PARAMS,'block params'))
            require(isinstance(block['body'],list) and len(block['body'])<=fp.MAX_LOCALS,'block step limit')
        require(not param_types[0],'entry block cannot have phi parameters')
        require(sum(len(b['body']) for b in blocks)<=MAX_HOMES,'function step limit')
        homes=list(params+cells); check_blocks=[]; successors=[]
        for ordinal,block in enumerate(blocks):
            context=params+param_types[ordinal]
            local_types=[]; steps=[]
            try:
                for step in block['body']:
                    require(isinstance(step,dict) and isinstance(step.get('op'),str),'invalid CFG step')
                    op=step['op']
                    if op=='load':
                        fp.record(step,('op','cell'),op)
                        t=checked_cell(step,cells)
                    elif op=='store':
                        fp.record(step,('op','cell','arg'),op)
                        require(fp.lookup(step['arg'],context,local_types)==checked_cell(step,cells),'cell store type mismatch')
                        t=None
                    else:
                        fp.variadic.source_scope(step,f.get("variadic",False),params)
                        t=fp.check_expr(step,context,local_types,signatures,fma_enabled)
                    if t is not None:
                        local_types.append(t)
                    steps.append((step,t))
                term=block['term']
                require(isinstance(term,dict) and isinstance(term.get('op'),str),'invalid terminator')
                op=term['op']
                def check_edge(edge):
                    fp.record(edge,('target','args'),'edge')
                    target=edge['target']; args=edge['args']
                    require(type(target) is int and 0<=target<len(blocks),'unknown block target')
                    require(isinstance(args,list) and len(args)==len(param_types[target]),'edge arity')
                    require(tuple(fp.lookup(arg,context,local_types) for arg in args)==param_types[target],'edge argument type')
                    return target
                if op=='return':
                    fp.record(term,('op','arg'),op)
                    require(fp.lookup(term['arg'],context,local_types)==result,'return type mismatch')
                    succ=[]
                elif op=='jump':
                    fp.record(term,('op','edge'),op); succ=[check_edge(term['edge'])]
                elif op=='branch':
                    fp.record(term,('op','cond','yes','no'),op)
                    require(fp.lookup(term['cond'],context,local_types)=='i64','branch condition is not i64')
                    succ=[check_edge(term['yes']),check_edge(term['no'])]
                elif op=='trap':
                    fp.record(term,('op',),op); succ=[]
                else:
                    raise LinkError('unknown terminator')
            except (TypeError,KeyError,LinkError) as err:
                raise LinkError(f'{name} block {ordinal}: {err}') from err
            check_blocks.append(CheckedBlock(param_types[ordinal],tuple(steps),tuple(local_types),term))
            successors.append(succ)
            homes.extend((*param_types[ordinal],*local_types,*param_types[ordinal]))
            require(len(homes)<=MAX_HOMES,'function home limit')
        seen=set(); queue=[0]
        while queue:
            b=queue.pop()
            if b not in seen:
                seen.add(b);queue.extend(successors[b])
        require(len(seen)==len(blocks),'unreachable block')
        require(packed_enabled is True or not any(t in (*fp.packed.SHAPES,*fp.wide.TYPES) for t in (*homes,result)),'packed SSE2 feature disabled')
        checked.append(CheckedCFG(name,params,cells,result,tuple(check_blocks),f.get("variadic",False)))
    return checked,signatures


@dataclass(frozen=True)
class Placement:
    base: int
    locals: int
    stage: int
    param_map: tuple[int,...] | None = None
    local_map: tuple[int,...] | None = None

    def params(self,n):
        return self.param_map if self.param_map is not None else tuple(range(self.base,self.base+n))

    def values(self,n):
        return self.local_map if self.local_map is not None else tuple(range(self.locals,self.locals+n))


@dataclass(frozen=True)
class Frame:
    count: int
    cells: int
    types: tuple[str,...]
    stride: int
    placements: tuple[Placement,...]

    def offset(self,index):
        require(type(index) is int and 0<=index<len(self.types),'physical home out of range')
        return -(index+1)*self.stride

    def ordinal(self,block,arg):
        space,i=arg
        place=self.placements[block]
        if space=='p':
            if i<self.count: return i
            return place.param_map[i-self.count] if place.param_map is not None else place.base+i-self.count
        return place.local_map[i] if place.local_map is not None else place.locals+i

    def address(self,block,arg):
        return self.offset(self.ordinal(block,arg))

    @property
    def size(self):
        return align(len(self.types)*self.stride,16)


def _bank_plan(base, shapes):
    """Reuse prefix-compatible typed homes in disjoint block lifetimes."""
    homes=[]; banks=[]; offsets=[]
    for shape in shapes:
        bank=next((at for at,types in banks if types[:len(shape)]==shape),None)
        if bank is None:
            representative=shape
            for other in shapes:
                if other[:len(representative)]==representative:
                    representative=other
            bank=base+len(homes)
            banks.append((bank,representative)); homes.extend(representative)
        offsets.append(bank)
    return tuple(homes),tuple(offsets)


def _value_refs(value):
    """Project checked represented operands, including call targets/args."""
    if isinstance(value,dict):
        for item in value.values():
            yield from _value_refs(item)
    elif isinstance(value,(tuple,list)):
        if len(value)==2 and value[0] in ('p','v') and type(value[1]) is int:
            yield tuple(value)
        else:
            for item in value: yield from _value_refs(item)


@dataclass(frozen=True)
class ValueBlock:
    base: int
    params: tuple[str,...]
    locals: tuple[str,...]
    steps: tuple
    terminal: frozenset
    edges: tuple


def value_inventory(f):
    globals_=len(f.params);base=globals_;blocks=[]
    for b in f.blocks:
        phis=len(b.params)
        def name(arg):
            space,i=arg
            return i if space=='p' and i<globals_ else (
                base+i-globals_ if space=='p' else base+phis+i)
        local=0;steps=[]
        for step,t in b.steps:
            reads=frozenset(name(arg) for arg in _value_refs(step))
            writes=frozenset() if t is None else frozenset((base+phis+local,))
            if t is not None:local+=1
            steps.append((reads,writes))
        require(local==len(b.locals),'SSA value inventory mismatch')
        terminal=frozenset(name(arg) for key in ('arg','cond') if key in b.term
                           for arg in _value_refs(b.term[key]))
        edges={}
        for key in ('edge','yes','no'):
            if key in b.term:
                edge=b.term[key];edges.setdefault(edge['target'],set()).update(name(arg) for arg in _value_refs(edge['args']))
        blocks.append(ValueBlock(base,b.params,b.locals,tuple(steps),terminal,
                                 tuple((target,frozenset(uses)) for target,uses in sorted(edges.items()))))
        base+=phis+len(b.locals)
    return tuple(blocks)


def value_liveness(blocks):
    """Least fixed point: phi inputs are edge uses, phi outputs entry defs."""
    summaries=[]; preds=[set() for _ in blocks]
    for i,b in enumerate(blocks):
        defs=set(range(b.base,b.base+len(b.params))); uses=set()
        for reads,writes in b.steps:
            uses.update(reads-defs);defs.update(writes)
        uses.update(b.terminal-defs);summaries.append((uses,defs))
        for target,_ in b.edges:preds[target].add(i)
    incoming=[set() for _ in blocks];outgoing=[set() for _ in blocks]
    work=deque(reversed(range(len(blocks))));queued=set(work)
    while work:
        i=work.popleft();queued.remove(i);b=blocks[i]
        out=set().union(*(incoming[target]|gens for target,gens in b.edges))
        use,defs=summaries[i];new=use|(out-defs)
        require(incoming[i]<=new and outgoing[i]<=out,'nonmonotone value liveness')
        changed=new!=incoming[i];incoming[i]=new;outgoing[i]=out
        if changed:
            for pred in sorted(preds[i]-queued):
                queued.add(pred);work.append(pred)
    return tuple(map(frozenset,incoming)),tuple(map(frozenset,outgoing))


def replay_value_liveness(blocks):
    """Independent synchronous reverse-step replay, starting at bottom."""
    incoming=tuple(frozenset() for _ in blocks)
    universe=set().union(*(set(range(b.base,b.base+len(b.params+b.locals)))|set(b.terminal)|
                           set().union(*(reads|writes for reads,writes in b.steps))|
                           set().union(*(uses for _,uses in b.edges)) for b in blocks))
    for _ in range(len(blocks)*len(universe)+1):
        outgoing=tuple(frozenset().union(*(incoming[target]|uses for target,uses in b.edges)) for b in blocks)
        next_in=[]
        for b,out in zip(blocks,outgoing):
            live=set(out|b.terminal)
            for reads,writes in reversed(b.steps):live=(live-writes)|reads
            next_in.append(frozenset(live-set(range(b.base,b.base+len(b.params)))))
        next_in=tuple(next_in)
        if next_in==incoming:return incoming,outgoing
        incoming=next_in
    raise LinkError('SSA liveness certificate exceeded finite lattice height')


def value_points(block,outgoing):
    """Instruction-boundary liveness, useful for call-crossing inspection."""
    live=set(outgoing|block.terminal);points=[]
    for reads,writes in reversed(block.steps):
        after=frozenset(live);live=(live-writes)|reads
        points.append((frozenset(live),after))
    return tuple(reversed(points))


def value_ranges(b,outgoing):
    start={i:0 for i in range(b.base,b.base+len(b.params))}
    end={}
    for pos,(reads,writes) in enumerate(b.steps,1):
        for name in reads:end[name]=pos
        for name in writes:start[name]=pos
    for name in outgoing|b.terminal:end[name]=len(b.steps)+1
    return tuple((name,t,start[name],end.get(name,start[name])) for name,t in
                 enumerate(b.params+b.locals,b.base))


def _colored_plan(f):
    blocks=value_inventory(f);rows=value_liveness(blocks)
    require(rows==replay_value_liveness(blocks),'SSA liveness certificate mismatch')
    types=list(f.params+f.cells);persistent=len(types);maps=[]
    for b,out in zip(blocks,rows[1]):
        active={};homes=[]
        for _,t,start,end in value_ranges(b,out):
            home=next((i for i in range(persistent,len(types))
                       if types[i]==t and active.get(i,-1)<start),None)
            if home is None:
                home=len(types);types.append(t)
            active[home]=end;homes.append(home)
        maps.append((tuple(homes[:len(b.params)]),tuple(homes[len(b.params):])))
    stages,offsets=_bank_plan(len(types),tuple(b.params for b in f.blocks))
    types.extend(stages)
    placements=[Placement(ps[0] if ps else ls[0] if ls else stage,
                          ls[0] if ls else stage,stage,ps,ls)
                for (ps,ls),stage in zip(maps,offsets)]
    return types,placements


def frame_plan(f,overlay=True,color=True):
    types=list(f.params+f.cells); placements=[]
    if overlay and color:
        types,placements=_colored_plan(f)
    elif overlay:
        bodies,bases=_bank_plan(len(types),tuple(b.params+b.locals for b in f.blocks))
        stages,offsets=_bank_plan(len(types)+len(bodies),tuple(b.params for b in f.blocks))
        types.extend(bodies+stages)
        placements=[Placement(base,base+len(b.params),stage)
                    for b,base,stage in zip(f.blocks,bases,offsets)]
    else:
        for b in f.blocks:
            base=len(types);types.extend(b.params)
            locals_=len(types);types.extend(b.locals)
            stage=len(types);types.extend(b.params)
            placements.append(Placement(base,locals_,stage))
    require(len(types)<=MAX_HOMES,'frame ownership limit')
    frame=Frame(len(f.params),len(f.cells),tuple(types),fp.home_stride(types),tuple(placements))
    require(audit_frame(f,frame),'invalid CFG frame ownership')
    return frame


def _replay_owners(frame,index,b,params,locals_):
    """Forward symbolic ownership: reject stale reads, overwritten values,
    operand/result alias at one instruction, and aliased incoming phis."""
    owners={home:('p',i+frame.count) for i,home in enumerate(params)}
    def reads(value):
        return tuple(_value_refs(value))
    def valid(args):
        return all((a[0]=='p' and a[1]<frame.count) or owners.get(frame.ordinal(index,a))==a for a in args)
    local=0
    for step,t in b.steps:
        args=reads(step)
        if not valid(args):return False
        if t is not None:
            if local>=len(locals_):return False
            home=locals_[local]
            if home in {frame.ordinal(index,a) for a in args}:return False
            owners[home]=('v',local);local+=1
    return local==len(locals_) and valid(reads(b.term))


def audit_frame(f,frame):
    """Independent typed ownership check, not a reconstruction of coloring."""
    persistent=len(f.params)+len(f.cells)
    if (frame.count!=len(f.params) or frame.cells!=len(f.cells)
            or frame.types[:persistent]!=f.params+f.cells
            or len(frame.placements)!=len(f.blocks)
            or frame.stride!=fp.home_stride(frame.types)
            or len(frame.types)>MAX_HOMES):
        return False
    bodies=set();stages=set()
    def typed(ids,types):
        return len(ids)==len(types) and all(type(home) is int and persistent<=home<len(frame.types)
            and frame.types[home]==t for home,t in zip(ids,types))
    for i,(b,p) in enumerate(zip(f.blocks,frame.placements)):
        ps=p.params(len(b.params));ls=p.values(len(b.locals))
        ss=tuple(range(p.stage,p.stage+len(b.params)))
        if not (typed(ps,b.params) and typed(ls,b.locals) and typed(ss,b.params)):return False
        if len(set(ps))!=len(ps):return False
        if p.param_map is None and p.local_map is None:
            if p.locals!=p.base+len(b.params) or min(p.base,p.stage)<persistent:return False
            if len(set(ps+ls))!=len(ps+ls):return False
        elif p.param_map is None or p.local_map is None or not _replay_owners(frame,i,b,ps,ls):
            return False
        bodies.update(ps+ls);stages.update(ss)
    return not bodies&stages


def cell_successors(b):
    return tuple(sorted({b.term[key]['target'] for key in ('edge','yes','no') if key in b.term}))


def cell_liveness(f):
    """Backward least fixed point for private activation cells (not aliasable)."""
    facts=[]; succ=[]; pred=[set() for _ in f.blocks]
    for i,b in enumerate(f.blocks):
        uses=set();defs=set()
        for step,t in b.steps:
            if step['op']=='load' and step['cell'] not in defs:
                uses.add(step['cell'])
            elif step['op']=='store':
                defs.add(step['cell'])
        facts.append((uses,defs))
        succ.append(cell_successors(b))
        for target in succ[-1]: pred[target].add(i)
    live_in=[set() for _ in f.blocks]; live_out=[set() for _ in f.blocks]
    work=deque(reversed(range(len(f.blocks))));queued=set(work)
    while work:
        i=work.popleft();queued.remove(i)
        out=set().union(*(live_in[j] for j in succ[i]))
        uses,defs=facts[i]; incoming=uses|(out-defs)
        require(live_in[i]<=incoming and live_out[i]<=out,'nonmonotone cell liveness')
        changed=incoming!=live_in[i]
        live_in[i]=incoming;live_out[i]=out
        if changed:
            for j in sorted(pred[i]-queued):
                queued.add(j);work.append(j)
    return tuple(map(frozenset,live_in)),tuple(map(frozenset,live_out))


def replay_cell_liveness(f):
    """Independent synchronous replay directly over individual source steps."""
    incoming=tuple(frozenset() for _ in f.blocks)
    # Finite powerset height: each nonstable round grows at least one set.
    for _ in range(len(f.blocks)*len(f.cells)+1):
        outgoing=tuple(frozenset().union(*(incoming[j] for j in cell_successors(b))) for b in f.blocks)
        next_in=[]
        for b,out in zip(f.blocks,outgoing):
            live=set(out)
            for step,_ in reversed(b.steps):
                if step['op']=='load': live.add(step['cell'])
                elif step['op']=='store': live.discard(step['cell'])
            next_in.append(frozenset(live))
        next_in=tuple(next_in)
        if next_in==incoming:
            return incoming,outgoing
        incoming=next_in
    raise LinkError('cell liveness replay exceeded finite lattice height')


def _prune_with_entry(f):
    if not f.cells: return f,frozenset()
    rows=cell_liveness(f)
    require(rows==replay_cell_liveness(f),'cell liveness certificate mismatch')
    blocks=[]
    for b,out in zip(f.blocks,rows[1]):
        live=set(out);kept=[]
        for step,t in reversed(b.steps):
            if step['op']=='store':
                if step['cell'] not in live: continue
                live.remove(step['cell'])
            elif step['op']=='load':
                live.add(step['cell'])
            kept.append((step,t))
        blocks.append(replace(b,steps=tuple(reversed(kept))))
    return replace(f,blocks=tuple(blocks)),rows[0][0]


def prune_cells(f):
    return _prune_with_entry(f)[0]


@dataclass(frozen=True)
class Move:
    type: str
    source: int
    stage: int
    destination: int


def edge_plan(frame,f,block,edge):
    target=edge['target']; placement=frame.placements[target]
    moves=tuple(Move(t,frame.ordinal(block,arg),placement.stage+i,frame.ordinal(target,('p',frame.count+i)))
                for i,(t,arg) in enumerate(zip(f.blocks[target].params,edge['args'])))
    require(len(moves)==len(edge['args']),'edge shape')
    stages={m.stage for m in moves}; dests={m.destination for m in moves}; sources={m.source for m in moves}
    require(len(stages)==len(dests)==len(moves) and not stages&dests and not stages&sources,'overlapping handoff staging')
    for m in moves:
        require(frame.types[m.source]==frame.types[m.stage]==frame.types[m.destination]==m.type,'edge home type')
    return moves


@dataclass(frozen=True)
class CopyAction:
    type: str
    source: int
    destination: int


def schedule_copies(moves):
    """Dependency-aware parallel copy; use one typed stage per cycle."""
    pending=[m for m in moves if m.source!=m.destination]
    actions=[]
    fuel=2*len(pending)+1
    while pending and fuel:
        fuel-=1
        sources={m.source for m in pending}
        ready=next((i for i,m in enumerate(pending) if m.destination not in sources),None)
        if ready is not None:
            m=pending.pop(ready)
            actions.append(CopyAction(m.type,m.source,m.destination))
            continue
        m=pending[0]
        actions.append(CopyAction(m.type,m.source,m.stage))
        pending=[Move(x.type,m.stage if x.source==m.source else x.source,x.stage,x.destination) for x in pending]
    return None if pending else tuple(actions)


def verify_copies(types,moves,actions):
    sources={m.source for m in moves}|{m.stage for m in moves}
    destinations={m.destination for m in moves}|{m.stage for m in moves}
    origins={}
    for c in actions:
        if c.source not in sources or c.destination not in destinations:
            return False
        if types[c.source]!=c.type or types[c.destination]!=c.type:
            return False
        origins[c.destination]=origins.get(c.source,c.source)
    return all(origins.get(m.destination,m.destination)==m.source for m in moves)


def checked_copies(frame,moves):
    actions=schedule_copies(moves)
    if actions is not None and verify_copies(frame.types,moves,actions):
        return actions
    # Audited stage bank is disjoint from all sources and destinations.
    safe=(tuple(CopyAction(m.type,m.source,m.stage) for m in moves)+
          tuple(CopyAction(m.type,m.stage,m.destination) for m in moves))
    require(verify_copies(frame.types,moves,safe),'parallel copy replay failed')
    return safe


@dataclass(frozen=True)
class Patch:
    field: int
    label: int
    opcode: bytes


class Emitter:
    def __init__(self):
        self.code=bytearray();self.labels={};self.patches=[];self.refs=[];self.calls={}

    def mark(self,label):
        require(label not in self.labels,'duplicate local label')
        self.labels[label]=len(self.code)

    def branch(self,label,zero=False):
        opcode=b'\x0f\x84' if zero else b'\xe9'
        self.code.extend(opcode)
        self.patches.append(Patch(len(self.code),label,opcode))
        self.code.extend(bytes(4))

    def resolve(self):
        require(len(self.code)<=MAX_TEXT,'function text limit exceeded')
        previous=0
        for p in self.patches:
            field=p.field
            require(field>=previous and field+4<=len(self.code),'overlapping or escaped local patch')
            require(p.label in self.labels and self.labels[p.label]<len(self.code),'missing or escaped local target')
            require(self.code[field-len(p.opcode):field]==p.opcode and self.code[field:field+4]==bytes(4),'invalid local patch hole')
            require(all(field+4<=off-len(reference_prefix(kind)) or off+4<=field-len(p.opcode)
                        for off,_,kind in map(reference_parts,self.refs)),'local patch overlaps symbol instruction')
            delta=self.labels[p.label]-(field+4)
            require(-(1<<31)<=delta<(1<<31),'rel32 out of range')
            self.code[field:field+4]=struct.pack('<i',delta);previous=field+4
        # Independently read back resolved fields and prove each lands at
        # the labelled block or false-edge stub, never into its middle.
        for p in self.patches:
            require(p.field+4+struct.unpack_from('<i',self.code,p.field)[0]==self.labels[p.label],
                    'local patch readback mismatch')
        return bytes(self.code)


def compile_function(f,signatures,mode=fp.wide.SPLIT,allocate_vectors=True,popcnt=False,fma_enabled=False,overlay=True,optimize_cells=True,color=True,allocate_words=True,cache_words=True,word_stats=None,bmi1=False,bmi2=False):
    # Use original checked source for placement; DSE cannot change the certificate.
    frame=frame_plan(f,overlay,color); entry_live=None
    if optimize_cells: f,entry_live=_prune_with_entry(f)
    e=Emitter();code=e.code
    residents=wr.plan(f,frame,entry_live) if allocate_words else None
    mixed=wr.mixed_plan(f,frame,entry_live) if allocate_words and residents is None else None
    if mixed is not None and not (mixed.words or mixed.vectors or mixed.pairs):mixed=None
    register_mode=residents is not None or mixed is not None
    residents=mixed.words if mixed is not None else ({} if residents is None else residents)
    def physical(offset):return wr.mixed_home(offset,mixed) if mixed is not None else wr.global_home(offset,residents)
    allocated_frame=wr.saved_frame(frame,residents)
    if word_stats is not None:word_stats.update(residents=len(residents),frame=allocated_frame,hits=0,evictions=0,writebacks=0,fills=0,vectors=(len(mixed.vectors)+len(mixed.pairs)) if mixed else 0,pairs=len(mixed.pairs) if mixed else 0,sync=0)
    code.extend(b'\x55\x48\x89\xe5'+fp.stack_adjust(allocated_frame+(fp.variadic.EXTRA if f.variadic else 0),True))
    code.extend(wr.save_restore(frame,residents))
    if mixed:code.extend(wr.initialize_vectors(mixed))
    if f.variadic: code.extend(fp.variadic.reg_save(frame.size,fp))
    # First capture wide incoming YMMs without disturbing live ABI registers.
    # Reload both low halves only after every incoming argument is captured.
    code.extend(fp.snapshot_parameters(f.params,lambda i:frame.offset(i) if mixed and frame.offset(i) in mixed.pairs else physical(frame.offset(i)),mode))
    if mixed:code.extend(wr.synchronize_pairs(mixed,{frame.offset(i) for i in range(len(f.params))},restore=True))
    # Only zeros observable before an explicit write require initialization.
    for i,t in enumerate(f.cells,frame.count):
        if entry_live is not None and i-frame.count not in entry_live: continue
        if t in fp.wide.TYPES:
            # Unlike the general 256-bit literal selector, these two zero
            # moves never clobber the global XMM8/9 bank.
            code.extend(fp.packed.integer('pxor',0,0)+fp.packed.integer('pxor',10,10))
        else:fp.emit_expression(dict(op='bits',type=t,bits=0),t,None,code,e.refs,e.calls,signatures,mode)
        code.extend(fp.write_home(t,0,physical(frame.offset(i)),mode))

    for index,b in enumerate(f.blocks):
        e.mark(index)
        place=frame.placements[index]
        term=b.term
        edges=[term[key] for key in ('edge','yes','no') if key in term]
        plan=fp.va.allocate(b.steps,b.locals,term,edges) if allocate_vectors else {}
        if mixed:
            # Local vector colors remain separate from the global bank.
            # An opaque selector consumes canonical addresses, so no local
            # resident may be defined, used or live at such a position.
            opaque_positions={pos for pos,(step,t) in enumerate(b.steps) if wr.opaque(step,t,frame,index)}
            intervals={x.local:x for x in fp.va.intervals(b.steps,b.locals,term,edges)}
            plan={i:regs for i,regs in plan.items() if frame.address(index,('v',i)) not in mixed.vectors and frame.address(index,('v',i)) not in mixed.pairs and
                  not any(intervals[i].start<=pos<=intervals[i].end for pos in opaque_positions)}
        cache=wr.SpillCache(frame,residents) if register_mode and cache_words else None
        futures=wr.touch_rows(f,frame,index,b) if cache else []
        active_cache=False
        opaque_step=False
        def location(offset):
            if opaque_step:return offset
            selected=physical(offset)
            return cache.address(offset) if active_cache and isinstance(selected,int) and offset in cache.homes else selected
        def address(arg):
            offset=frame.address(index,arg)
            return fp.va.Resident(plan[arg[1]],offset) if arg[0]=='v' and arg[1] in plan else location(offset)
        local=0;facts={};origins={}
        for position,(step,t) in enumerate(b.steps):
            op=step['op']
            specialized=fp.bmi.specialize(fp.magic.specialize(step,facts),facts,origins) if t is not None and op!='load' else step
            if op=='store':t=f.cells[step['cell']]
            opaque_step=mixed is not None and wr.opaque(specialized,t,frame,index)
            if cache:
                active_cache=not opaque_step and specialized['op'] not in wr.BARRIERS and (
                    mixed is None or wr.word_step(specialized,t,frame,index))
                if not active_cache:code.extend(cache.flush())
                else:cache.future=futures[position]
            if opaque_step:
                code.extend(wr.synchronize_words(mixed,(frame.address(index,arg) for arg in _value_refs(step))))
                code.extend(wr.synchronize_vectors(frame,mixed))
                if word_stats is not None:word_stats['sync']+=1
            if op=='store':
                code.extend(fp.copy_home(t,address(step['arg']),location(frame.offset(frame.count+step['cell'])),mode))
            else:
                target=address(('v',local))
                if op=='load':
                    code.extend(fp.copy_home(t,location(frame.offset(frame.count+step['cell'])),target,mode))
                else:
                    fp.emit_binding(specialized,t,address,target,code,e.refs,e.calls,signatures,mode,popcnt,fma_enabled,frame.size if f.variadic else None,bmi1,bmi2)
                if opaque_step:
                    code.extend(wr.synchronize_words(mixed,[frame.address(index,('v',local))],True))
                    code.extend(wr.synchronize_vectors(frame,mixed,True))
                fp.magic.observe(step,t,facts,local);origins[local]=step
                local+=1
            opaque_step=False
            require(len(code)<=MAX_TEXT,'function text limit exceeded')
        require(local==len(b.locals),'local numbering mismatch')
        if cache:
            code.extend(cache.flush())
            if word_stats is not None:
                for key in ('hits','evictions','writebacks','fills'):word_stats[key]+=getattr(cache,key)
        active_cache=False
        def transfer(edge):
            moves=edge_plan(frame,f,index,edge)
            for action in checked_copies(frame,moves):
                code.extend(fp.copy_home(action.type,physical(frame.offset(action.source)),physical(frame.offset(action.destination)),mode))
            e.branch(edge['target'])
        term=b.term; op=term['op']
        if op=='return':
            code.extend(fp.return_home(f.result,address(term['arg']),mode)+wr.save_restore(frame,residents,True)+b'\xc9\xc3')
        elif op=='trap':
            code.extend(b'\x0f\x0b')
        elif op=='jump':
            transfer(term['edge'])
        else:
            code.extend(fp.read_home('i64',0,address(term['cond']))+b'\x48\x85\xc0')
            false_label=len(f.blocks)+index
            e.branch(false_label,True)
            transfer(term['yes'])
            e.mark(false_label)
            transfer(term['no'])
    return e.resolve(),e.refs,e.calls


def compile_objects(document,enabled=True,packed_enabled=False,observation=None,allocate_vectors=True):
    if isinstance(document,dict) and ('aggregate_prototypes' in document or 'aggregate_bridges' in document):
        import Aggregates
        return Aggregates.compile_objects(document,sys.modules[__name__],enabled,packed_enabled,observation,allocate_vectors)
    mode=fp.wide.target_mode(observation)
    checked,signatures=check_module(document,enabled,packed_enabled,mode!=fp.wide.SPLIT,observation.fma if observation else False)
    objects=[];manifest={};total=0
    for f in checked:
        code,refs,calls=compile_function(f,signatures,mode,allocate_vectors,observation.popcnt if observation else False,observation.fma if observation else False,bmi1=observation.bmi1 if observation else False,bmi2=observation.bmi2 if observation else False)
        total+=len(code)
        require(total<=MAX_TEXT,'CFG module text limit')
        objects.append(fp.canonical_object(f.name,code,refs))
        manifest[f.name]=fp.object_contract(len(f.params),calls,refs)
    objects.extend(fp.glob.compile_data_objects(document,signatures))
    return objects,read_contracts(manifest),signatures


def compile_executable(document,entry='main',enabled=True,packed_enabled=False,observation=None,allocate_vectors=True):
    if isinstance(document,dict) and ('aggregate_prototypes' in document or 'aggregate_bridges' in document):
        require(isinstance(document.get('functions'),list) and any(isinstance(f,dict) and f.get('name')==entry for f in document['functions']),
                'aggregate entry must be an ordinary defined function')
    objects,contracts,signatures=compile_objects(document,enabled,packed_enabled,observation,allocate_vectors)
    require(entry in signatures and signatures[entry]==((),'i64'),'entry must have () -> i64 contract')
    if document.get('globals') or any(c.got or c.tls_gd for c in contracts.values()):
        from GlobalLink import link_global_objects
        return link_global_objects(objects,entry,contracts)
    return link_objects(objects,entry,contracts)
