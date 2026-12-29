"""Whole-function word residency and split writeback spill cache.

The reference compiler uses scoped source accesses to score the same
audited physical-home model. It deliberately does not pretend to execute
the Monad machine-level allocator. Cycle 68 adds a separate mixed class plan and explicit opaque-step
synchronization. Variadic definitions still select the stack path.
"""
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from StaticLink import require, align

BANK=(3,12,13,14,15)
CACHE=(10,11)
BARRIERS=frozenset(('call','idivconst','ipopcount','ipopcount32'))


@dataclass(frozen=True)
class RegisterHome:
    offset:int
    register:int


@dataclass(frozen=True)
class CachedHome:
    offset:int
    cache:object


def move(destination,source):
    from ScalarFP import rex,modrm
    return b'' if destination==source else rex(1,source,b=destination)+b'\x89'+modrm(3,source,destination)


def eligible(f,frame):
    import ScalarFP as fp
    ops=set(fp.WORD_BINARY)|set(fp.WORD_UNARY)|{'bits','copy','call','icmp','load','store'}
    return not f.variadic and f.result=='i64' and all(t=='i64' for t in frame.types) and all(
        step['op'] in ops for b in f.blocks for step,_ in b.steps)


def score(f,frame,entry_live):
    from TypedCFG import _value_refs,checked_copies,edge_plan
    counts=Counter(frame.offset(i) for i in range(frame.count))
    counts.update(frame.offset(frame.count+i) for i in range(len(f.cells)) if entry_live is None or i in entry_live)
    for index,b in enumerate(f.blocks):
        local=0
        for step,t in b.steps:
            counts.update(frame.address(index,arg) for arg in _value_refs(step))
            if step['op'] in ('load','store'):counts[frame.offset(frame.count+step['cell'])]+=1
            if t is not None:counts[frame.address(index,('v',local))]+=1;local+=1
        for key in ('arg','cond'):
            if key in b.term:counts[frame.address(index,b.term[key])]+=1
        for key in ('edge','yes','no'):
            if key in b.term:
                for action in checked_copies(frame,edge_plan(frame,f,index,b.term[key])):
                    counts[frame.offset(action.source)]+=1
                    counts[frame.offset(action.destination)]+=1
    return counts


def valid_plan(frame,residents):
    return len(residents)<=len(BANK) and set(residents)<={frame.offset(i) for i,t in enumerate(frame.types) if t in ("i64","ptr")} and (
        len(set(residents.values()))==len(residents) and set(residents.values())<=set(BANK) and
        frame.size+align(8*len(residents),16)<=1048576)


def plan(f,frame,entry_live):
    if not eligible(f,frame):return None
    counts=score(f,frame,entry_live)
    # Tie break by smallest positive frame magnitude, matching raw key order.
    candidates=sorted((off for off,n in counts.items() if n>=5),key=lambda off:(-counts[off],-off))
    residents=dict(zip(candidates,BANK))
    return residents if valid_plan(frame,residents) else None


def global_home(offset,residents):
    return RegisterHome(offset,residents[offset]) if offset in residents else offset


def saved_frame(frame,residents):
    return frame.size+align(8*len(residents),16)


def save_restore(frame,residents,restore=False):
    from ScalarFP import word_mem
    return b''.join(word_mem(restore,r,5,-frame.size-8*(i+1)) for i,r in enumerate(residents.values()))


class SpillCache:
    """MRU order, dirty authority, explicit flush at control/call barriers.

    The cache only serves exact private i64 homes not in the global bank.
    It writes back evicted and live dirty entries; never reads an
    uninitialized home just to populate the cache.
    """
    def __init__(self,frame,residents):
        self.homes={frame.offset(i) for i,t in enumerate(frame.types) if t in ("i64","ptr")}-set(residents)
        self.entries=OrderedDict()
        self.future={}
        self.hits=self.evictions=self.writebacks=self.fills=0

    def validate(self):
        regs=[reg for reg,_ in self.entries.values()]
        require(set(self.entries)<=self.homes and len(regs)==len(set(regs)) and set(regs)<=set(CACHE),
                'invalid word cache state')

    def address(self,offset):
        require(offset in self.homes,'word cache home outside frame')
        return CachedHome(offset,self)

    def back(self,offset,reg,dirty):
        from ScalarFP import word_mem
        self.writebacks+=int(dirty)
        return word_mem(False,reg,5,offset) if dirty else b''

    def distance(self,offset):
        return self.future.get(offset,33) if isinstance(self.future,dict) else (1 if offset in self.future else 33)

    def take(self,candidate):
        used={reg for reg,_ in self.entries.values()}
        for reg in CACHE:
            if reg not in used:return reg,b''
        off=max(self.entries,key=self.distance)
        if self.distance(candidate)>=self.distance(off):return None
        reg,dirty=self.entries.pop(off)
        self.evictions+=1
        return reg,self.back(off,reg,dirty)

    def read(self,offset,target):
        from ScalarFP import word_mem
        require(target not in CACHE,'cache read clobbers allocator bank')
        if offset in self.entries:
            self.hits+=1
            reg,dirty=self.entries.pop(offset);self.entries[offset]=(reg,dirty)
            result=move(target,reg)
        elif offset in self.future:
            slot=self.take(offset)
            if slot is None:return word_mem(True,target,5,offset)
            reg,prefix=slot;self.entries[offset]=(reg,False);self.fills+=1
            result=prefix+word_mem(True,reg,5,offset)+move(target,reg)
        else:result=word_mem(True,target,5,offset)
        self.validate();return result

    def write(self,offset,source):
        from ScalarFP import word_mem
        require(source not in CACHE,'cache write source is allocator bank')
        if offset in self.entries:
            self.hits+=1;reg,_=self.entries.pop(offset);self.entries[offset]=(reg,True)
            result=move(reg,source)
        elif offset in self.future:
            slot=self.take(offset)
            if slot is None:return word_mem(False,source,5,offset)
            reg,prefix=slot;self.entries[offset]=(reg,True);self.fills+=1
            result=prefix+move(reg,source)
        else:result=word_mem(False,source,5,offset)
        self.validate();return result

    def flush(self):
        result=b''.join(self.back(off,reg,dirty) for off,(reg,dirty) in self.entries.items())
        self.entries.clear();self.future={}
        return result


def touch_rows(f,frame,index,b):
    from TypedCFG import _value_refs
    rows=[];local=0
    for step,t in b.steps:
        offsets={frame.address(index,arg) for arg in _value_refs(step)}
        if step['op'] in ('load','store'):offsets.add(frame.offset(frame.count+step['cell']))
        if t is not None:offsets.add(frame.address(index,('v',local)));local+=1
        rows.append(offsets)
    # Lookahead is a profitability heuristic only, not a correctness guard.
    future=[]
    for i in range(len(rows)):
        offsets={}
        for j in range(i+1,min(i+17,len(rows))):
            if b.steps[j][0]['op'] in BARRIERS:break
            for offset in rows[j]:offsets.setdefault(offset,j-i)
        future.append(offsets)
    return future


SIMD_BANK=(8,9)

@dataclass(frozen=True)
class MixedPlan:
    words:dict
    vectors:dict
    pairs:dict=field(default_factory=dict)

def private_types(frame):
    return {frame.offset(i):t for i,t in enumerate(frame.types)}

def vector_type(t):
    import ScalarFP as fp
    return t in ('f32','f64') or t in fp.packed.SHAPES

def opaque(step,t,frame,index):
    """Treat all address-requiring, wide and unknown selectors as atomic.
    Only explicitly inventoried narrow selectors may consume residents.
    """
    import ScalarFP as fp
    from TypedCFG import _value_refs
    if step['op'] in ('load','store'):
        return False
    if t in fp.wide.TYPES or any(frame.types[frame.ordinal(index,a)] in fp.wide.TYPES for a in _value_refs(step)):
        # These selectors read/write the two low XMM halves directly.
        # Wide literals, insertion and general arithmetic still use fixed
        # scratch (including XMM8/9) or require a canonical address.
        return step['op'] not in {'copy','vreinterpret','vextract64','vreduceadd','vsplit','vjoin','vsplat64'}
    safe=set(fp.WORD_BINARY)|set(fp.WORD_UNARY)|set(fp.ARITH)|set(fp.packed.BINARY)|{
        'bits','copy','icmp','cmp','sqrt','widen','narrow','sitofp','fptosi','bitin','bitout',
        'pfromword','ptoword','poffset','pload','pstore','ploadsmall','pstoresmall','idivconst','fnaddr','gotfnaddr','vicmp','vfcmp','vselect',
        'vsplat64','vreinterpret','vshift','vshuffle32','vroot','vextract64','vinsert64','vreduceadd'}
    return step['op'] not in safe

def valid_mixed(frame,plan):
    import ScalarFP as fp
    types=private_types(frame)
    keys=[*plan.words,*plan.vectors,*plan.pairs]
    if len(set(keys))!=len(keys) or not valid_plan(frame,plan.words):return False
    if not all(k in types and vector_type(types[k]) for k in plan.vectors):return False
    if not all(k in types and types[k] in fp.wide.TYPES and type(regs) is tuple and len(regs)==2
               for k,regs in plan.pairs.items()):return False
    colors=[*plan.vectors.values(),*(r for regs in plan.pairs.values() for r in regs)]
    return len(colors)==len(set(colors)) and set(colors)<=set(SIMD_BANK)

def pair_scores(f,frame,entry_live):
    """Count only direct, address-free pair transfers; opaque reads/writes
    do not improve residency profitability. Edge transfers use checked copies."""
    import ScalarFP as fp
    from TypedCFG import _value_refs,checked_copies,edge_plan
    types=private_types(frame);counts=Counter()
    for i,b in enumerate(f.blocks):
        local=0
        for step,t in b.steps:
            if not opaque(step,t,frame,i):
                counts.update(frame.address(i,a) for a in _value_refs(step))
                if step['op'] in ('load','store'):counts[frame.offset(frame.count+step['cell'])]+=1
                if t is not None:counts[frame.address(i,('v',local))]+=1
            if t is not None:local+=1
        if 'arg' in b.term:counts[frame.address(i,b.term['arg'])]+=1
        for key in ('edge','yes','no'):
            if key in b.term:
                for action in checked_copies(frame,edge_plan(frame,f,i,b.term[key])):
                    counts[frame.offset(action.source)]+=1
                    counts[frame.offset(action.destination)]+=1
    return {k:n for k,n in counts.items() if types[k] in fp.wide.TYPES}

def mixed_plan(f,frame,entry_live):
    if f.variadic:return None
    counts=score(f,frame,entry_live)
    types=private_types(frame)
    barriers=sum(opaque(step,t,frame,i) for i,b in enumerate(f.blocks) for step,t in b.steps)
    rank=lambda keys:sorted(keys,key=lambda off:(-counts[off],-off))
    words=dict(zip(rank(k for k,n in counts.items() if n>=5 and types[k] in ('i64','ptr')),BANK))
    minimum=5+2*barriers
    weighted={k:(n,1) for k,n in counts.items() if n>=minimum and vector_type(types[k])}
    weighted.update({k:(2*n,2) for k,n in pair_scores(f,frame,entry_live).items() if n>=minimum})
    vectors={};pairs={};free=list(SIMD_BANK)
    for k,(n,width) in sorted(weighted.items(),key=lambda item:(-item[1][0],-item[0])):
        if width>len(free):continue
        regs=tuple(free[:width]);del free[:width]
        if width==2:pairs[k]=regs
        else:vectors[k]=regs[0]
    result=MixedPlan(words,vectors,pairs)
    return result if valid_mixed(frame,result) else None

def mixed_home(offset,plan):
    from VectorAlloc import Resident
    if offset in plan.pairs:return Resident(plan.pairs[offset],offset)
    if offset in plan.vectors:return Resident((plan.vectors[offset],),offset)
    return global_home(offset,plan.words)

def initialize_vectors(plan):
    from ScalarFP import word_bits,bits_in
    colors=[*plan.vectors.values(),*(r for regs in plan.pairs.values() for r in regs)]
    return word_bits(0)+b''.join(bits_in('f64',reg,0) for reg in colors) if colors else b''

def synchronize_pairs(plan,offsets=None,restore=False):
    from ScalarFP import packed_memory
    return b''.join(packed_memory(restore,reg,5,off+16*i)
                    for off,regs in plan.pairs.items() if offsets is None or off in offsets
                    for i,reg in enumerate(regs))

def synchronize_vectors(frame,plan,restore=False):
    from ScalarFP import read_home,write_home
    types=private_types(frame)
    action=read_home if restore else write_home
    return b''.join(action(types[off],reg,off) for off,reg in plan.vectors.items())+synchronize_pairs(plan,restore=restore)

def synchronize_words(plan,offsets,restore=False):
    from ScalarFP import word_mem
    return b''.join(word_mem(restore,plan.words[off],5,off) for off in sorted(set(offsets)&set(plan.words)))

def word_step(step,t,frame,index):
    from TypedCFG import _value_refs
    from ScalarFP import WORD_BINARY,WORD_UNARY
    if t not in ('i64','ptr'):return False
    return step['op'] in set(WORD_BINARY)|set(WORD_UNARY)|{'bits','copy','icmp','load','store','pfromword','ptoword'} and all(
        frame.types[frame.ordinal(index,a)] in ('i64','ptr') for a in _value_refs(step))
