#!/usr/bin/env python3
"""C/CPU oracle for aggregate varargs, all-or-none cursor transitions and va_copy."""
from pathlib import Path
import copy,itertools,json,random,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import WideVector as wide
import Aggregates as agg
from optimize_cycle55 import p,v,fun,bits,run,execute,reject
from optimize_cycle57 import (CT,RECORDS,INIT,PRIME,HEADER,Body,rec,rep,ctype,norm,prototype,bridge,
    names,sig,norm_sig,norm_params,positions,cword,cvars,cargs,cfields,wrapper)

def variadic(name,named,result):
    return dict(prototype(name,named,result),variadic=True)
def varbridge(role,name,proto,tail):
    return dict(bridge(role,name,proto),tail=list(map(rep,tail)))
def promoted(t):return 'f64' if t=='f32' else t
def step_hash(body,h,m,t,x):
    if rec(t):
        values=[(f,body.read(f,x,off)) for f,off in positions(t)]
    else:
        values=[(t,x)]
    for f,x in values:h=body.bin('imul',body.bin('ixor',h,body.word(f,x)),m)
    return h
def read(body,t,cursor,scratch):
    if rec(t):return body.bind(dict(op='call',target='read_'+t,args=[cursor,scratch]))
    return body.bind(dict(op='vaarg',type=promoted(t),arg=cursor))

# Named prefixes include the caller-owned temporary result and va_copy
# destination. Exercise both rollback directions, exact-fit and exhausted
# banks, mixed named pieces, float promotion on both register and stack,
# and named MEMORY records that must be skipped by overflow_arg_area.
CASES=[
 ([],['F','FFF','F5','I','P','FF','FFFF','II','DD','ID','DI','FI','IF','FD','DF','FP','PI','BIG','B64','f32','f64']),
 (['ID'],['II','i64','DI','f32','i64','DD','f64']),
 (['i64']*3,['II','ID','f64','i64','DI','f32']),
 (['i64']*4,['ID','f32','DD','DI','i64']),
 (['f64']*7,['DD','f64','DI','i64','ID','f32']),
 (['f64']*8,['ID','i64','II','F','f32','BIG']),
 (['BIG','F5','FFF','i64'],['B64','ID','f32','F','i64']),
 (['f32','FF','DD','F','F','F','F'],['f32','F','f64','i64','DI']),
 (['i64']*7+['f64']*10+['BIG'],['F','FFF','F5','ID','B64','i64','f32']),
 (['i64']*2,['II','ID','f64','i64']), # failed mixed allocation follows exact GP fit
 (['f64']*6,['DD','DI','i64','f64']), # exact SSE fit then failed mixed
 ([],[]), # empty specialized tail
]
def fixture():
    fs=[];protos=[];bridges=[];cs=[HEADER,'#include <stdarg.h>'];checks=[];groups=0
    for t,fields in RECORDS.items():
        cs.append(f'typedef struct {{'+''.join(f'{CT[f]} f{i};' for i,f in enumerate(fields))+f'}} S_{t};')
        sz,al,_=agg.layout(fields)
        cs.append(f'_Static_assert(sizeof(S_{t})=={sz}&&_Alignof(S_{t})=={al},"layout");')
        protos.append(prototype('shape_'+t,[],t));bridges.append(bridge('varead','read_'+t,'shape_'+t))
        cs.append(f'extern void *read_{t}(void*,void*);')
    fs.append(fun('copy58',['ptr','ptr'],'ptr',[dict(op='vacopy',dest=p(0),src=p(1))],v(0)))
    cs.append('extern void *copy58(void*,void*);')
    def connect(tag,named,tail,result,body):
        c='c_'+tag;m='m_'+tag;di='di_'+tag;ii='ii_'+tag;mi='mi_'+tag
        protos.extend([variadic(c,named,result),variadic(m,named,result)])
        bridges.extend([varbridge('varimport',di,c,tail),varbridge('varindirect',ii,c,tail),
                        bridge('export',m,m,body['name']),varbridge('varimport',mi,m,tail)])
        fs.append(body)
        for w,adapter,ind in (('wd_'+tag,di,False),('wi_'+tag,ii,True),('wm_'+tag,mi,False)):
            fs.append(wrapper(w,adapter,named+tail,result,ind))
            cs.append(f'extern {CT[norm(result)]} {w}({norm_sig(named+tail,result,ind)});')
        cs.append(f'extern {ctype(result)} {m}({sig(named)},...);')
        return c,m
    for i,(prefix,tail) in enumerate(CASES):
        named=['ptr','ptr']+prefix;types=named+tail;tag=f'h{i}'
        body=Body();cursor=p(len(named));copied=body.bind(dict(op='vacopy',dest=p(1),src=cursor))
        h=body.bind(bits(INIT));m=body.bind(bits(PRIME))
        for j,t in enumerate(named[2:],2):h=step_hash(body,h,m,t,p(j))
        # Interleave two independent cursors rather than read one to
        # completion and restart. This detects accidental descriptor alias.
        for t in tail:
            h=step_hash(body,h,m,promoted(t),read(body,t,cursor,p(0)))
            h=step_hash(body,h,m,promoted(t),read(body,t,copied,p(0)))
        c,m=connect(tag,named,tail,'i64',body.fn('body_'+tag,norm_params(named,'i64')+['ptr'],'i64',h))
        cc=[f'uint64_t {c}({names(named)},...){{va_list a,b;va_start(a,a{len(named)-1});va_copy(b,a);uint64_t h=UINT64_C({INIT});']
        def ch(t,x):
            if rec(t):return [f'h=(h^{cword(f,x+".f"+str(j))})*P;' for j,f in enumerate(RECORDS[t])]
            return [f'h=(h^{cword(t,x)})*P;']
        for j,t in enumerate(named[2:],2):cc+=ch(t,f'a{j}')
        for j,t0 in enumerate(tail):
            t=promoted(t0)
            for ap in ('a','b'):
                x=f'tail_{ap}{j}'
                cc.append(f'{ctype(t)} {x}=va_arg({ap},{ctype(t)});');cc+=ch(t,x)
        cs.extend(cc+['va_end(a);va_end(b);return h;}'])
        lines=['{',*cvars(types),'_Alignas(16) unsigned char scratch[64];va_list dest;',
               'x0=scratch;x1=dest;',f'uint64_t want={c}({cargs(types)});',
               f'check({m}({cargs(types)}),want,"export {tag}");',
               f'check(wd_{tag}({cargs(types,True)}),want,"direct {tag}");',
               f'check(wi_{tag}((void*){c},{cargs(types,True)}),want,"indirect {tag}");',
               f'check(wm_{tag}({cargs(types,True)}),want,"internal {tag}");','}']
        checks+=lines;groups+=4
    # Hidden sret consumes RDI; small mixed records use independent
    # return banks. Read into the normalized return destination itself.
    for i,result in enumerate(['F','FFF','II','ID','DI','BIG','B64']):
        tag=f'r{i}';named=['i64']*5+['f64']*7;tail=['f32',result];types=named+tail
        body=Body();cursor=p(len(named)+1);read(body,'f32',cursor,p(0))
        got=read(body,result,cursor,p(0))
        c,m=connect(tag,named,tail,result,body.fn('body_'+tag,norm_params(named,result)+['ptr'],'ptr',got))
        cs.append(f'{ctype(result)} {c}({names(named)},...){{va_list a;va_start(a,a{len(named)-1});(void)va_arg(a,double);{ctype(result)} r=va_arg(a,{ctype(result)});va_end(a);return r;}}')
        lines=['{',*cvars(types),f'{ctype(result)} want={c}({cargs(types)}),out={m}({cargs(types)});',cfields(result,'out','want',m)]
        for w,pre in (('wd_'+tag,''),('wi_'+tag,f'(void*){c},'),('wm_'+tag,'')):
            lines.append(f'check((uintptr_t){w}({pre}&out,{cargs(types,True)}),(uintptr_t)&out,"return pointer {w}");')
            lines.append(cfields(result,'out','want',w))
        checks+=lines+['}'];groups+=4*len(RECORDS[result])+3
    # Exact AL count: assembly provider reads AL before any prologue.
    for i,(prefix,tail) in enumerate(CASES):
        named=['i64']+prefix;types=named+tail;raw=f'al{i}';di='count_'+raw;ii='icount_'+raw
        spec=agg.Prototype(raw,tuple(agg.representation(rep(t)) for t in named),'i64',True)
        count=agg.occupied(agg.plan(agg.call_shape(spec,tuple(agg.representation(rep(t)) for t in tail),True)),'sse')
        protos.append(variadic(raw,named,'i64'))
        bridges.extend([varbridge('varimport',di,raw,tail),varbridge('varindirect',ii,raw,tail)])
        cs.extend([f'__asm__(".globl {raw}\\n{raw}:\\nmovzbl %al,%eax\\nret");',
                   f'extern uint64_t {raw}({sig(named)},...);',
                   f'extern uint64_t {di}({norm_sig(types,"i64")});',
                   f'extern uint64_t {ii}({norm_sig(types,"i64",True)});'])
        checks+=['{',*cvars(types),f'check({di}({cargs(types,True)}),{count},"AL direct");',
                 f'check({ii}((void*){raw},{cargs(types,True)}),{count},"AL indirect");','}'];groups+=2
    # Guard the exact destination bytes of both register and overflow
    # records. Compare C's va_arg with the generated adapter and verify
    # the cursor fields/overflow pointer agree after each read.
    guards=[]
    for t in ('F','FFF','F5','ID','B64'):
        tag='guard_'+t
        cs.append(f'''static void {tag}(void *dst,int marker,...) {{
va_list src,oracle;va_start(src,marker);va_copy(oracle,src);
{ctype(t)} x=va_arg(oracle,{ctype(t)});check((uintptr_t)read_{t}(src,dst),(uintptr_t)dst,"cursor destination");
{ctype(t)} y;memcpy(&y,dst,sizeof(y));{cfields(t,'y','x',tag)}
check(memcmp(src,oracle,16)==0,1,"cursor transition");va_end(src);va_end(oracle);
}}''')
        guards.extend(['{',*cvars([t]),f'unsigned char *q=guard_page();{tag}(q+pagesz-sizeof(x0),0,x0);munmap(q,2*pagesz);','}'])
    cs.append('static size_t pagesz;static unsigned char *guard_page(void){unsigned char *p=mmap(0,pagesz*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(p==MAP_FAILED||mprotect(p+pagesz,pagesz,PROT_NONE))abort();return p;}')
    cs.append('int main(void){uint64_t s=UINT64_C(123456789);unsigned char buf[128];pagesz=sysconf(_SC_PAGESIZE);for(int i=0;i<256;i++){')
    cs+=checks+['}']+guards+['unsigned char a[40],b[40];memset(a,0x7e,40);memset(b,0x91,40);for(int i=0;i<24;i++)a[i+5]=i;check((uintptr_t)copy58(b+5,a+5),(uintptr_t)(b+5),"copy result");check(memcmp(a+5,b+5,24)==0,1,"copy exact");check(b[4]==0x91&&b[29]==0x91,1,"copy guard");check((uintptr_t)copy58(b+5,b+5),(uintptr_t)(b+5),"self copy");return 0;}']
    return dict(functions=fs,aggregate_prototypes=protos,aggregate_bridges=bridges),'\n'.join(cs),groups*256+sum(len(RECORDS[t])+2 for t in ('F','FFF','F5','ID','B64'))+4

def closed():
    # A fully closed call through raw address + indirect variadic adapter.
    # The body consumes a mixed register record and returns its integer.
    body=Body();got=read(body,'ID',p(1),p(0));ret=body.read('i64',got,0)
    main=fun('main',[],'i64',[dict(op='gaddr',target='scratch58'),dict(op='gaddr',target='input58'),
        dict(op='call',target='address58',args=[]),dict(op='call',target='indirect58',args=[v(2),v(0),v(1)])],v(3))
    return dict(functions=[body.fn('body58',['ptr','ptr'],'i64',ret),main],
        globals=[dict(name='scratch58',type='v2i64',writable=True,init=dict(bits=0)),
                 dict(name='input58',type='v2i64',writable=False,init=dict(bits=73+(0x3ff0000000000000<<64)))],
        aggregate_prototypes=[variadic('foreign58',['ptr'],'i64'),prototype('shape_ID',[],'ID')],
        aggregate_bridges=[bridge('export','foreign58','foreign58','body58'),bridge('address','address58','foreign58'),
                           varbridge('varindirect','indirect58','foreign58',['ID']),bridge('varead','read_ID','shape_ID')])

def negatives():
    count=0
    for route in (fp,cfg):
        for change in (
            lambda d:d['aggregate_prototypes'][0].pop('variadic'),
            lambda d:d['aggregate_prototypes'][0].update(variadic=False),
            lambda d:d['aggregate_bridges'][2].update(tail=['v2i64']),
            lambda d:d['aggregate_bridges'][2].update(tail=['i64']*254),
            lambda d:d['aggregate_bridges'][2].update(role='indirect'),
            lambda d:d['aggregate_bridges'][3].update(prototype='foreign58'),
            lambda d:d['functions'][0].update(params=['ptr']),
            lambda d:d['functions'][0]['body'][0].update(args=[p(1),p(1),p(0)]),
            lambda d:d['functions'][0]['body'][0].update(op='vacopy',dest=p(0),src=p(1)),
        ):
            d=closed();change(d);reject(lambda:route.compile_objects(d,packed_enabled=True));count+=1
        for bad in (dict(op='vacopy',dest=p(0),src=p(1)),dict(op='vacopy',dest=p(1),src=p(0))):
            d=dict(functions=[fun('bad',['ptr','i64'],'ptr',[bad],v(0))])
            reject(lambda:route.compile_objects(d));count+=1
    return count

def audit_checks():
    rng=random.Random(580058);count=0
    types=[agg.representation(rep(t)) for t in list(RECORDS)+list(CT)]
    for _ in range(4096):
        named=tuple(rng.choice(types) for _ in range(rng.randrange(1,20)))
        tail=tuple(rng.choice(types) for _ in range(rng.randrange(1,20)))
        spec=agg.Prototype('x',named,rng.choice(types),True)
        foreign=agg.call_shape(spec,tail,True);plan=agg.plan(foreign)
        assert agg.audit(foreign,plan)
        reject(lambda:agg.encode_import(spec,tail=tail,proposal=agg.Plan(plan.locations,plan.stack+1)))
        i=rng.randrange(len(plan.locations));loc=plan.locations[i]
        wrong=agg.Stack(loc.slot+1) if isinstance(loc,agg.Stack) else agg.Registers(loc.pieces+(('gp',0),))
        reject(lambda:agg.encode_import(spec,tail=tail,proposal=agg.Plan(plan.locations[:i]+(wrong,)+plan.locations[i+1:],plan.stack)))
        named_plan=agg.plan(spec);gp,fp_off,stack=agg.cursor_layout(spec,named_plan)
        assert 0<=gp<=48 and 48<=fp_off<=176 and stack==named_plan.stack
        reject(lambda:agg.encode_export(spec,proposal=agg.Plan(named_plan.locations,named_plan.stack+1)))
        reject(lambda:agg.encode_import(spec))
        count+=4
    return count

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    doc,source,n=fixture();(root/'host.c').write_text(source)
    cfg_doc=copy.deepcopy(doc)
    # Copy both pointer operands via a real CFG edge, not just a scalar
    # lift. The exact effect audit/selector must use the block homes.
    for i,func in enumerate(cfg_doc['functions']):
        if func['name']=='copy58':
            cfg_doc['functions'][i]=dict(name='copy58',params=['ptr','ptr'],result='ptr',cells=[],blocks=[
                dict(params=[],body=[],term=dict(op='jump',edge=dict(target=1,args=[p(0),p(1)]))),
                dict(params=['ptr','ptr'],body=[dict(op='vacopy',dest=p(2),src=p(3))],
                     term=dict(op='return',arg=v(0)))])
            break
    run(['cc','-O2','-fno-strict-aliasing','-fno-pie','-c','host.c','-o','host.o'],root)
    count=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        objects,_,_=route.compile_objects(cfg_doc if route is cfg else doc,True,True,obs,allocated)
        paths=[]
        for i,raw in enumerate(objects):
            sl.parse_object(raw);path=root/f'case{i}.o';path.write_bytes(raw);paths.append(path.name)
        run(['cc','-no-pie','-Wl,-z,noexecstack','host.o',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        image,_=route.compile_executable(closed(),packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,73);count+=1
    return dict(campaigns=count,oracle_comparisons=count*n,closed_images=count,guard_cases=count*5)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle58-') as name:
        metrics=campaigns(Path(name))
    metrics['audit_negative_checks']=audit_checks();metrics['source_negative_checks']=negatives()
    print(json.dumps(metrics,sort_keys=True))
