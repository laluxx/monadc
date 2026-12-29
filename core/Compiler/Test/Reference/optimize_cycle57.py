#!/usr/bin/env python3
"""Independent C/CPU, guard-page, structural and closed-link aggregate ABI tests."""
from pathlib import Path
import copy,itertools,json,random,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import WideVector as wide
import Aggregates as agg
from optimize_cycle55 import p,v,fun,bits,run,execute,reject

CT={'i64':'uint64_t','ptr':'void *','f32':'float','f64':'double'}
RECORDS={
 'I':['i64'],'P':['ptr'],'F':['f32'],'D':['f64'],'FF':['f32']*2,'FFF':['f32']*3,
 'FFFF':['f32']*4,'II':['i64']*2,'DD':['f64']*2,'ID':['i64','f64'],'DI':['f64','i64'],
 'FI':['f32','i64'],'IF':['i64','f32'],'FD':['f32','f64'],'DF':['f64','f32'],
 'FP':['f32','ptr'],'PI':['ptr','i64'],'F5':['f32']*5,'BIG':['i64','f64','ptr'],
 'B64':['i64','f64','ptr','i64','f32','f32','i64','f64'],
}
PRIME=1099511628211
INIT=14695981039346656037

def rec(t):return t in RECORDS
def rep(t):return {'fields':RECORDS[t]} if rec(t) else t
def ctype(t):return f'S_{t}' if rec(t) else CT[t]
def norm(t):return 'ptr' if rec(t) else t
def prototype(name,params,result):return dict(name=name,params=[rep(t) for t in params],result=rep(result))
def bridge(role,name,proto,body=None):
    row=dict(role=role,name=name,prototype=proto)
    if body is not None:row['body']=body
    return row
def names(types):return ','.join(f'{ctype(t)} a{i}' for i,t in enumerate(types)) or 'void'
def sig(types):return ','.join(ctype(t) for t in types) or 'void'
def norm_sig(types,result,ind=False):
    return ','.join(['void *']*int(ind)+['void *']*int(rec(result))+[CT[norm(t)] for t in types]) or 'void'
def norm_params(types,result,ind=False):
    return ['ptr']*int(ind)+['ptr']*int(rec(result))+[norm(t) for t in types]

class Body:
    def __init__(self):self.body=[]
    def bind(self,x):
        j=len(self.body);self.body.append(x);return v(j)
    def offset(self,ptr,off):
        if not off:return ptr
        return self.bind(dict(op='poffset',base=ptr,index=self.bind(bits(0)),scale=1,disp=off))
    def read(self,t,ptr,off):
        return self.bind(dict(op='pload',type=t,base=self.offset(ptr,off)))
    def write(self,t,ptr,off,value):
        return self.bind(dict(op='pstore',type=t,base=self.offset(ptr,off),value=value))
    def word(self,t,x):
        if t=='ptr':return self.bind(dict(op='ptoword',arg=x))
        if t in ('f32','f64'):return self.bind(dict(op='bitout',type=t,arg=x))
        return x
    def bin(self,op,a,b):return self.bind(dict(op=op,type='i64',left=a,right=b))
    def fn(self,name,params,result,ret):return fun(name,params,result,self.body,ret)

def positions(t):return agg.layout(RECORDS[t])[2]
def hash_body(name,types):
    b=Body();h=b.bind(bits(INIT));m=b.bind(bits(PRIME))
    for j,t in enumerate(types):
        values=[(f,b.read(f,p(j),off)) for f,off in positions(t)] if rec(t) else [(t,p(j))]
        for f,x in values:h=b.bin('imul',b.bin('ixor',h,b.word(f,x)),m)
    return b.fn(name,norm_params(types,'i64'),'i64',h)

def echo_body(name,types,result,index):
    b=Body();src=p(index+1)
    for t,off in positions(result):b.write(t,p(0),off,b.read(t,src,off))
    return b.fn(name,norm_params(types,result),'ptr',p(0))

def scalar_body(name,types,result,record_index,field_index):
    b=Body();t,off=positions(types[record_index])[field_index]
    assert t==result
    return b.fn(name,norm_params(types,result),result,b.read(t,p(record_index),off))

def wrapper(name,target,types,result,ind=False):
    params=norm_params(types,result,ind)
    return fun(name,params,norm(result),[dict(op='call',target=target,args=[p(i) for i in range(len(params))])],v(0))

def cword(t,x):
    return {'i64':f'({x})','ptr':f'((uintptr_t)({x}))','f32':f'fbits({x})','f64':f'dbits({x})'}[t]
def ccheck(t,x,y,label):
    return f'check({cword(t,x)},{cword(t,y)},"{label}");'
def cfields(t,x,y,label):
    return '\n'.join(ccheck(f,f'{x}.f{i}',f'{y}.f{i}',f'{label}.{i}') for i,f in enumerate(RECORDS[t]))
def cvalue(t):
    return {'i64':'next(&s)','ptr':'(void*)(buf+(next(&s)&127))',
            'f32':'mkf(next(&s))','f64':'mkd(next(&s))'}[t]
def cvars(types):
    lines=[]
    for i,t in enumerate(types):
        if rec(t):
            lines.append(f'{ctype(t)} x{i}; memset(&x{i},0,sizeof(x{i}));')
            lines.extend(f'x{i}.f{j}={cvalue(f)};' for j,f in enumerate(RECORDS[t]))
        else:lines.append(f'{ctype(t)} x{i}={cvalue(t)};')
    return lines
def cargs(types,normalized=False):
    return ','.join(('&' if normalized and rec(t) else '')+f'x{i}' for i,t in enumerate(types))
def c_hash(name,types):
    lines=[f'uint64_t {name}({names(types)}){{uint64_t h=UINT64_C({INIT});']
    for i,t in enumerate(types):
        if rec(t):
            lines.extend(f'h=(h^{cword(f,f"a{i}.f{j}")})*P;' for j,f in enumerate(RECORDS[t]))
        else:lines.append(f'h=(h^{cword(t,f"a{i}")})*P;')
    return '\n'.join(lines+['return h;}'])

HASH_TYPES=[
 ['I'],['P'],['F'],['D'],['FF','FFF','FFFF'],['II','DD','ID','DI','FI','IF','FD','DF','FP','PI'],
 ['F5','BIG','B64','i64','F','f64'],['i64']*5+['II','i64','ID','f64'],
 ['i64']*6+['ID','f64','DI','f32','i64'],['f64']*7+['DD','f64','DI','i64'],
 ['f64']*8+['DI','i64','ID','ptr','f32'],['i64']*6+['f64']*8+['FI','F5','F','BIG','B64','FF'],
 ['F','i64','FP','f32','P','f64','FFF','ptr','FD','BIG','II'],
 ['F','F','F','F','F','F','F','F','FFF','F','i64'],
 ['I','I','I','I','I','II','I','FI','IF','F','P'],
]
HEADER=f'''#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <sys/mman.h>
#include <unistd.h>
#define P UINT64_C({PRIME})
static uint64_t next(uint64_t *x){{*x^=*x<<13;*x^=*x>>7;*x^=*x<<17;return *x;}}
static uint64_t dbits(double x){{uint64_t u;memcpy(&u,&x,8);return u;}}
static uint64_t fbits(float x){{uint32_t u;memcpy(&u,&x,4);return u;}}
static float mkf(uint64_t x){{uint32_t u=(uint32_t)x;u=(u&0x807fffff)|((u>>23)%254<<23);float f;memcpy(&f,&u,4);return f;}}
static double mkd(uint64_t x){{uint64_t u=(x&UINT64_C(0x800fffffffffffff))|((x>>52)%2046<<52);double f;memcpy(&f,&u,8);return f;}}
static void check(uint64_t a,uint64_t b,const char *label){{if(a!=b){{fprintf(stderr,"%s: %llx != %llx\\n",label,(unsigned long long)a,(unsigned long long)b);abort();}}}}
'''
def fixture():
    fs=[];protos=[];bridges=[];cs=[HEADER];checks=[];groups=0
    for name,fields in RECORDS.items():
        cs.append(f'typedef struct {{'+''.join(f'{CT[t]} f{i};' for i,t in enumerate(fields))+f'}} S_{name};')
        size,alignment,placed=agg.layout(fields)
        cs.append(f'_Static_assert(sizeof(S_{name})=={size},"size");_Static_assert(_Alignof(S_{name})=={alignment},"align");')
        for i,(_,off) in enumerate(placed):
            cs.append(f'_Static_assert(offsetof(S_{name},f{i})=={off},"offset");')
    def connect(tag,types,result,body):
        c='c_'+tag;m='m_'+tag;bodyname=body['name'];di='direct_'+tag;ii='indirect_'+tag;mi='internal_'+tag
        protos.extend([prototype(c,types,result),prototype(m,types,result)])
        bridges.extend([bridge('import',di,c),bridge('indirect',ii,c),bridge('export',m,m,bodyname),bridge('import',mi,m)])
        fs.append(body)
        for tag2,target,ind in (('wrap_'+tag,di,False),('iwrap_'+tag,ii,True),('mwrap_'+tag,mi,False)):
            fs.append(wrapper(tag2,target,types,result,ind))
        cs.extend([f'extern {ctype(result)} {m}({sig(types)});',
            f'extern {CT[norm(result)]} {di}({norm_sig(types,result)});',
            f'extern {CT[norm(result)]} {ii}({norm_sig(types,result,True)});',
            f'extern {CT[norm(result)]} wrap_{tag}({norm_sig(types,result)});',
            f'extern {CT[norm(result)]} iwrap_{tag}({norm_sig(types,result,True)});',
            f'extern {CT[norm(result)]} mwrap_{tag}({norm_sig(types,result)});'])
        return c,m,di,ii
    for i,types in enumerate(HASH_TYPES):
        tag=f'hash{i}'
        c,m,di,ii=connect(tag,types,'i64',hash_body('body_'+tag,types))
        cs.append(c_hash(c,types))
        args=cargs(types);normargs=cargs(types,True)
        lines=['{',*cvars(types),f'uint64_t expect={c}({args});',
               f'check({m}({args}),expect,"{m}");',f'check({di}({normargs}),expect,"{di}");',
               f'check({ii}((void*){c},{normargs}),expect,"{ii}");',
               f'check(wrap_{tag}({normargs}),expect,"wrap {tag}");',
               f'check(iwrap_{tag}((void*){c},{normargs}),expect,"iwrap {tag}");',
               f'check(mwrap_{tag}({normargs}),expect,"mwrap {tag}");','}']
        checks.append('\n'.join(lines));groups+=6
    # Return every shape, with enough GP/FP arguments to force rollback
    # and stack placement after the hidden sret pointer consumes RDI.
    for i,result in enumerate(RECORDS):
        tag=f'echo{i}'
        types=(['i64']*5+['f64']*7+[result,'i64','f64','BIG']) if i%2 else [result,'i64','f32']
        index=types.index(result)
        c,m,di,ii=connect(tag,types,result,echo_body('body_'+tag,types,result,index))
        cs.append(f'{ctype(result)} {c}({names(types)}){{return a{index};}}')
        args=cargs(types);nargs=cargs(types,True)
        lines=['{',*cvars(types),f'{ctype(result)} expected={c}({args}), got={m}({args}), out;']
        lines.append(cfields(result,'got','expected',m))
        for callee,pre in ((di,''),(ii,f'(void*){c},'),(f'wrap_{tag}',''),(f'iwrap_{tag}',f'(void*){c},'),(f'mwrap_{tag}','')):
            lines.append(f'memset(&out,0xaa,sizeof(out));check((uintptr_t){callee}({pre}&out,{nargs}),(uintptr_t)&out,"return pointer {callee}");')
            lines.append(cfields(result,'out','expected',callee))
        checks.append('\n'.join(lines+['}']));groups+=len(RECORDS[result])*6+5
    # Scalar returns from aggregate parameters exercise the ordinary ABI
    # result class and low-width float return independent from record return.
    for i,(record,j) in enumerate([('P',0),('F',0),('DI',0),('ID',0),('BIG',2)]):
        tag=f'scalar{i}';r=RECORDS[record][j];types=[record,'i64','f64']
        c,m,di,ii=connect(tag,types,r,scalar_body('body_'+tag,types,r,0,j))
        cs.append(f'{ctype(r)} {c}({names(types)}){{return a0.f{j};}}')
        lines=['{',*cvars(types),f'{ctype(r)} want={c}({cargs(types)});']
        lines.append(ccheck(r,f'{m}({cargs(types)})','want',m))
        for callee,pre in ((di,''),(ii,f'(void*){c},'),(f'wrap_{tag}',''),(f'iwrap_{tag}',f'(void*){c},'),(f'mwrap_{tag}','')):
            lines.append(ccheck(r,f'{callee}({pre}{cargs(types,True)})','want',callee))
        checks.append('\n'.join(lines+['}']));groups+=6
    # A pointer alias to the original C object must still observe the
    # original bytes after the normalized body mutates its by-value copy.
    # This covers one/two register records and a MEMORY-class argument.
    for i,record in enumerate(['I','II','ID','BIG']):
        tag=f'mutate{i}';types=[record,'ptr'];body=Body()
        changed=body.bind(bits(0x8877665544332211))
        body.write('i64',p(0),0,changed)
        ret=body.read('i64',p(1),0)
        c,m,di,ii=connect(tag,types,'i64',body.fn('body_'+tag,['ptr','ptr'],'i64',ret))
        cs.append(f'uint64_t {c}({ctype(record)} a0,void *a1){{a0.f0=UINT64_C(0x8877665544332211);uint64_t x;memcpy(&x,a1,8);return x;}}')
        lines=['{',*cvars([record]),'uint64_t original=x0.f0;']
        lines.append(f'check({m}(x0,&x0),original,"private exported copy");check(x0.f0,original,"unchanged export");')
        for callee,pre in ((di,''),(ii,f'(void*){c},'),(f'wrap_{tag}',''),(f'iwrap_{tag}',f'(void*){c},'),(f'mwrap_{tag}','')):
            lines.append(f'check({callee}({pre}&x0,&x0),original,"private normalized copy");check(x0.f0,original,"unchanged import");')
        checks.append('\n'.join(lines+['}']));groups+=12
    # Dedicated thin-tail objects ending exactly at a guard page.  A qword
    # overread or overwrite of a 4-byte tail would fault. Verify unaligned
    # addresses and that copying an aggregate does not mutate input.
    guard=[]
    for i,t in enumerate(['F','FFF','F5']):
        tag=f'guard{i}';c,m,di,ii=connect(tag,[t],t,echo_body('body_'+tag,[t],t,0))
        cs.append(f'{ctype(t)} {c}({ctype(t)} a0){{return a0;}}')
        guard.append(f'''{{size_t n=sizeof({ctype(t)});unsigned char *a=guard_page(),*b=guard_page();
unsigned char *in=a+pagesz-n,*out=b+pagesz-n;{ctype(t)} x;memset(&x,0,sizeof(x));
'''+''.join(f'x.f{j}=(float){j+1}.25;' for j in range(len(RECORDS[t])))+f'''
memcpy(in,&x,n);memset(out,0xa5,n);check((uintptr_t){di}(out,in),(uintptr_t)out,"guard return");
check(memcmp(in,&x,n)==0,1,"guard source");check(memcmp(out,&x,n)==0,1,"guard output");
unsigned char tmp[80],dst[80];memset(dst,0x77,sizeof(dst));memcpy(tmp+1,&x,n);
check((uintptr_t){ii}((void*){c},dst+1,tmp+1),(uintptr_t)(dst+1),"unaligned return");
check(memcmp(dst+1,&x,n)==0,1,"unaligned content");check(dst[0]==0x77&&dst[n+1]==0x77,1,"exact write");
munmap(a,2*pagesz);munmap(b,2*pagesz);}}''')
    cs.append('static size_t pagesz;static unsigned char *guard_page(void){unsigned char *p=mmap(0,pagesz*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(p==MAP_FAILED||mprotect(p+pagesz,pagesz,PROT_NONE))abort();return p;}')
    cs.append('int main(void){uint64_t s=UINT64_C(123456789);unsigned char buf[128];pagesz=sysconf(_SC_PAGESIZE);for(int i=0;i<256;i++){')
    cs.extend(checks);cs.append('}');cs.extend(guard);cs.append('return 0;}')
    return dict(functions=fs,aggregate_prototypes=protos,aggregate_bridges=bridges),'\n'.join(cs),groups*256+len(guard)*6

def closed():
    types=['II'];result='II';proto='foreign57'
    body=echo_body('body57',types,result,0)
    main=fun('main',[],'i64',[dict(op='gaddr',target='out57'),dict(op='gaddr',target='in57'),
        dict(op='call',target='adapt57',args=[v(0),v(1)]),dict(op='call',target='address57',args=[]),
        dict(op='call',target='indirect57',args=[v(3),v(0),v(1)]),dict(op='pload',type='i64',base=v(4))],v(5))
    return dict(functions=[body,main],globals=[
        dict(name='in57',type='v2i64',writable=False,init=dict(bits=73+(99<<64))),
        dict(name='out57',type='v2i64',writable=True,init=dict(bits=0))],
        aggregate_prototypes=[prototype(proto,types,result)],aggregate_bridges=[
            bridge('export',proto,proto,'body57'),bridge('import','adapt57',proto),
            bridge('address','address57',proto),bridge('indirect','indirect57',proto)])

def audit_checks():
    count=0;rng=random.Random(570057)
    types=[agg.representation(rep(t)) for t in list(RECORDS)+list(CT)]
    for _ in range(4096):
        params=tuple(rng.choice(types) for _ in range(rng.randrange(1,30)))
        proto=agg.Prototype('x',params,rng.choice(types));plan=agg.plan(proto)
        assert agg.audit(proto,plan)
        assert not agg.audit(proto,agg.Plan(plan.locations,plan.stack+1))
        i=rng.randrange(len(params));location=plan.locations[i]
        wrong=agg.Stack(location.slot+1) if isinstance(location,agg.Stack) else agg.Registers(location.pieces+(('gp',0),))
        corrupt=agg.Plan(plan.locations[:i]+(wrong,)+plan.locations[i+1:],plan.stack)
        assert not agg.audit(proto,corrupt)
        reject(lambda:agg.encode_import(proto,proposal=corrupt))
        reject(lambda:agg.encode_export(proto,proposal=corrupt))
        regions=agg.export_regions(proto)
        assert agg.audit_regions(proto,regions)
        wrong_region=(regions[0]+8,regions[1],regions[2])
        assert not agg.audit_regions(proto,wrong_region)
        reject(lambda:agg.encode_export(proto,region_proposal=wrong_region))
        count+=6
    return count

def negative_checks():
    count=0
    for route in (fp,cfg):
        mutations=[
            lambda d:d['aggregate_prototypes'][0].update(result={'fields':[]}),
            lambda d:d['aggregate_prototypes'][0].update(result={'fields':['v2i64']}),
            lambda d:d['aggregate_prototypes'][0].update(result={'fields':['i64']*9}),
            lambda d:d['aggregate_prototypes'][0].update(params=['i64']*255),
            lambda d:d['aggregate_prototypes'][0].update(name='body57'),
            lambda d:d['aggregate_prototypes'][0].update(name='out57'),
            lambda d:d['aggregate_prototypes'].append(copy.deepcopy(d['aggregate_prototypes'][0])),
            lambda d:d['aggregate_bridges'][0].update(body='main'),
            lambda d:d['aggregate_bridges'][0].update(name='different'),
            lambda d:d['aggregate_bridges'][1].update(name='body57'),
            lambda d:d['aggregate_bridges'][1].update(prototype='absent'),
            lambda d:d['aggregate_bridges'].append(copy.deepcopy(d['aggregate_bridges'][0])),
            lambda d:d['functions'][1]['body'][2].update(target='foreign57'),
            lambda d:d['functions'][1]['body'][2].update(args=[v(0)]),
            lambda d:d['functions'][0].update(variadic=True),
        ]
        for change in mutations:
            d=copy.deepcopy(closed());change(d)
            reject(lambda:route.compile_objects(d,packed_enabled=True));count+=1
    return count

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    groups=images=cases=0;doc,source,n=fixture()
    cfg_doc=copy.deepcopy(doc)
    # A true CFG body, not merely a lift of straight-line source. The two
    # paths take a by-value record pointer through phi handoffs and publish
    # it to the caller's result buffer. Both paths have the same C oracle.
    for i,body in enumerate(cfg_doc['functions']):
        if body['name']=='body_echo0':
            cfg_doc['functions'][i]=dict(name=body['name'],params=body['params'],result='ptr',cells=[],blocks=[
                dict(params=[],body=[],term=dict(op='branch',cond=p(2),yes=dict(target=1,args=[p(1)]),no=dict(target=2,args=[p(1)]))),
                *[dict(params=['ptr'],body=[dict(op='pload',type='i64',base=p(4)),dict(op='pstore',type='i64',base=p(0),value=v(0))],
                    term=dict(op='jump',edge=dict(target=3,args=[v(1)]))) for _ in range(2)],
                dict(params=['ptr'],body=[],term=dict(op='return',arg=p(4)))])
            break
    (root/'host.c').write_text(source)
    run(['cc','-O2','-fno-strict-aliasing','-fno-pie','-c','host.c','-o','host.o'],root)
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        objects,_,_=route.compile_objects(cfg_doc if route is cfg else doc,True,True,obs,allocated)
        paths=[]
        for i,raw in enumerate(objects):
            sl.parse_object(raw);path=root/f'case{i}.o';path.write_bytes(raw);paths.append(path.name)
        run(['cc','-no-pie','-Wl,-z,noexecstack','host.o',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        image,_=route.compile_executable(closed(),packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,73)
        groups+=n;cases+=1;images+=1
    return dict(campaigns=cases,oracle_comparisons=groups,closed_images=images,guard_cases=cases*3)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle57-') as name:
        metrics=campaigns(Path(name))
    metrics['audit_negative_checks']=audit_checks()
    metrics['source_negative_checks']=negative_checks()
    print(json.dumps(metrics,sort_keys=True))
