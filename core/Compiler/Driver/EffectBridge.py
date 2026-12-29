"""Checked nominal word EffectSSA adapter for the typed CFG reference driver.

No source register is read implicitly across a block boundary. Phi inputs are
edge-specific, and all other dominating live-through registers are passed in
a deterministic order. This reference does not execute the Monad bridge.
"""
from collections import deque
import ScalarFP as fp
import TypedCFG as cfg
from StaticLink import require, symbol_name, MAX_OBJECTS

MASK = (1 << 64) - 1
OPS = dict(add='iadd',sub='isub',mul='imul',and_='iand',or_='ior',xor='ixor',
           sdiv='isdiv',srem='isrem',udiv='iudiv',urem='iurem',
           shl='ishl',lshr='ilshr',ashr='iashr',rol='irotl',ror='irotr')
OPS['and'] = OPS.pop('and_')
OPS['or'] = OPS.pop('or_')
ARITY = {**{op: 2 for op in OPS}, 'copy': 1, 'neg': 1, 'eq': 2, 'lt': 2}


def nominal(x):
    return type(x) is int and x >= 0


def sequence(x,limit,label):
    require(isinstance(x,list) and len(x)<=limit,label)
    return x


def unique_ids(xs,label):
    require(all(nominal(x) for x in xs) and len(set(xs))==len(xs),label)
    return xs


def inventory(document):
    fp.record(document,('effect_functions',),'effect module')
    functions=sequence(document['effect_functions'],MAX_OBJECTS,'function count')
    require(functions,'empty effect module')
    signatures={}
    for f in functions:
        fp.record(f,('name','entry','params','blocks'),'effect function')
        name=f['name']
        require(symbol_name(name) and name not in signatures,'duplicate/invalid effect symbol')
        signatures[name]=len(unique_ids(sequence(f['params'],fp.MAX_PARAMS,'parameter limit'),'parameter identities'))
    return functions,signatures


def convert(f,signatures):
    params=f['params'];entry=f['entry']
    raw=sequence(f['blocks'],cfg.MAX_BLOCKS,'block limit')
    for b in raw:
        fp.record(b,('id','phis','body','term'),'effect block')
    ids=unique_ids([b['id'] for b in raw],'duplicate/invalid block')
    require(nominal(entry) and entry in ids,'missing entry')
    ids=[entry]+[i for i in ids if i!=entry]
    blocks={b['id']:b for b in raw}
    preds={i:set() for i in ids}; succ={}; definitions={}
    phi_defs={}; edge_uses={}; local_uses={}; local_defs={}
    def define(x,i,n):
        require(nominal(x) and x not in definitions,'duplicate/invalid register')
        definitions[x]=(i,n)
    for i in ids:
        b=blocks[i]
        phis=sequence(b['phis'],fp.MAX_PARAMS,'phi limit')
        require(i!=entry or not phis,'entry phi')
        for phi in phis:
            fp.record(phi,('id','incoming'),'phi')
            define(phi['id'],i,-1)
        phi_defs[i]={p['id'] for p in phis}
        for n,s in enumerate(sequence(b['body'],fp.MAX_LOCALS,'effect body limit')):
            require(isinstance(s,dict) and isinstance(s.get('op'),str),'invalid instruction')
            op=s['op']
            fp.record(s,('id','op','args','target') if op=='call' else ('id','op','args'),'effect instruction')
            args=sequence(s['args'],fp.MAX_PARAMS,'operand count')
            if op=='call':
                target=s['target']
                require(isinstance(target,str) and target in signatures and signatures[target]==len(args),'effect call contract')
            else:
                require(op in ARITY and ARITY[op]==len(args),'unsupported primitive/arity')
            define(s['id'],i,n)
        t=b['term']
        require(isinstance(t,dict) and isinstance(t.get('op'),str),'invalid effect terminator')
        op=t['op']
        if op=='jump':
            fp.record(t,('op','target'),'jump'); targets=[t['target']]
        elif op=='branch':
            fp.record(t,('op','cond','yes','no'),'branch'); targets=[t['yes'],t['no']]
        elif op=='return':
            fp.record(t,('op','arg'),'return');targets=[]
        elif op=='trap':
            fp.record(t,('op','reason'),'trap');require(nominal(t['reason']),'trap reason');targets=[]
        else:
            require(False,'unsupported effect terminator')
        require(all(nominal(j) and j in blocks for j in targets),'missing target')
        succ[i]=set(targets)
        for j in targets:preds[j].add(i)
    reached={entry};todo=deque([entry])
    while todo:
        for j in succ[todo.popleft()]-reached:reached.add(j);todo.append(j)
    require(reached==set(ids),'unreachable effect block')
    dom={i:({entry} if i==entry else set(ids)) for i in ids}
    while True:
        next_dom={i:({entry} if i==entry else {i}|set.intersection(*(dom[j] for j in preds[i]))) for i in ids}
        if next_dom==dom:break
        dom=next_dom
    def validate(a,i,n):
        require(isinstance(a,list) and len(a)==2 and type(a[1]) is int,'invalid effect operand')
        kind,x=a
        if kind=='p':require(x in params,'unknown parameter')
        elif kind=='c':require(-(1<<63)<=x<(1<<63),'signed literal range')
        elif kind=='r':
            require(x in definitions,'unknown register')
            d,k=definitions[x]
            require(d in dom[i] and (d!=i or k<n),'register does not dominate use')
        else:require(False,'unknown operand category')
        return {x} if kind=='r' else set()
    incoming={}
    for i in ids:
        b=blocks[i];defs=set(phi_defs[i]);uses=set()
        for phi in b['phis']:
            row={}
            for pair in sequence(phi['incoming'],cfg.MAX_BLOCKS,'incoming limit'):
                require(isinstance(pair,list) and len(pair)==2,'invalid phi incoming')
                j,a=pair
                require(nominal(j) and j in preds[i] and j not in row,'wrong phi predecessor')
                row[j]=a
                edge_uses.setdefault((j,i),set()).update(validate(a,j,len(blocks[j]['body'])))
            require(set(row)==preds[i],'missing phi predecessor')
            incoming[i,phi['id']]=row
        for n,s in enumerate(b['body']):
            for a in s['args']:uses.update(validate(a,i,n)-defs)
            defs.add(s['id'])
        t=b['term']
        for field in ('arg','cond'):
            if field in t:uses.update(validate(t[field],i,len(b['body']))-defs)
        local_uses[i]=uses;local_defs[i]=defs
    # Propagate from the bottom. Phi input use belongs to the source edge,
    # never to a different predecessor or to the phi's own block entry.
    live={i:set() for i in ids}
    pending=deque(ids);queued=set(ids)
    def equation(i,rows):
        out=set()
        for j in succ[i]:out.update((rows[j]-phi_defs[j]) | edge_uses.get((i,j),set()))
        return local_uses[i] | (out-local_defs[i])
    while pending:
        i=pending.popleft();queued.remove(i);new=equation(i,live)
        if new!=live[i]:
            live[i]=new
            for j in preds[i]-queued:pending.append(j);queued.add(j)
    require(all(equation(i,live)==live[i] for i in ids),'effect liveness certificate')
    require(not live[entry],'entry has unbound live-through value')
    payload={i:[p['id'] for p in blocks[i]['phis']]+sorted(live[i]-phi_defs[i]) for i in ids}
    require(all(len(p)<=fp.MAX_PARAMS for p in payload.values()),'effect payload limit')
    ordinal={i:n for n,i in enumerate(ids)}
    output=[]
    for i in ids:
        b=blocks[i];body=[]
        bindings={x:['p',len(params)+n] for n,x in enumerate(payload[i])}
        def put(expr):
            a=['v',len(body)];body.append(expr);return a
        def operand(a):
            k,x=a
            if k=='p':return ['p',params.index(x)]
            if k=='r':
                require(x in bindings,'missing live-through register')
                return bindings[x]
            return put(dict(op='bits',type='i64',bits=x&MASK))
        for s in b['body']:
            op=s['op'];args=[operand(a) for a in s['args']]
            if op=='call':expr=dict(op=op,target=s['target'],args=args)
            elif op=='copy':expr=dict(op='copy',arg=args[0])
            elif op=='neg':expr=dict(op='ineg',type='i64',arg=args[0])
            elif op in ('eq','lt'):expr=dict(op='icmp',type='i64',pred='eq' if op=='eq' else 'slt',left=args[0],right=args[1])
            else:expr=dict(op=OPS[op],type='i64',left=args[0],right=args[1])
            bindings[s['id']]=put(expr)
        def edge(j):
            args=[operand(incoming[j,p['id']][i]) for p in blocks[j]['phis']]
            args.extend(operand(['r',x]) for x in sorted(live[j]-phi_defs[j]))
            return dict(target=ordinal[j],args=args)
        t=b['term'];op=t['op']
        if op=='return':term=dict(op=op,arg=operand(t['arg']))
        elif op=='trap':term=dict(op=op)
        elif op=='jump':term=dict(op=op,edge=edge(t['target']))
        else:term=dict(op=op,cond=operand(t['cond']),yes=edge(t['yes']),no=edge(t['no']))
        output.append(dict(params=['i64']*len(payload[i]),body=body,term=term))
    return dict(name=f['name'],params=['i64']*len(params),result='i64',cells=[],blocks=output)


def bridge_module(document):
    functions,signatures=inventory(document)
    return dict(functions=[convert(f,signatures) for f in functions])


def compile_executable(document,entry='main',enabled=True,packed_enabled=False,observation=None,allocate_vectors=True):
    return cfg.compile_executable(bridge_module(document),entry,enabled,packed_enabled,observation,allocate_vectors)
