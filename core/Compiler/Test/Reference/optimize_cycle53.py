#!/usr/bin/env python3
"""Raw pointer ABI, exact memory widths, scaled LEA and VSIB verification.
Independent GNU as byte comparison and C/CPU tests, including guard pages.
No native Monad evaluator is implied by these reference campaigns."""
from pathlib import Path
import itertools
import json
import random
import resource
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import PointerMemory as pm
import WideVector as w
from StaticLink import LinkError, parse_object

MASK=(1<<64)-1
R64=['rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi']+[f'r{i}' for i in range(8,16)]
R32=['eax','ecx','edx','ebx','esp','ebp','esi','edi']+[f'r{i}d' for i in range(8,16)]
R16=['ax','cx','dx','bx','sp','bp','si','di']+[f'r{i}w' for i in range(8,16)]
R8=['al','cl','dl','bl','spl','bpl','sil','dil']+[f'r{i}b' for i in range(8,16)]
def p(i):return ['p',i]
def v(i):return ['v',i]
def fun(name,params,result,body,ret):return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def document(*fs):return dict(functions=list(fs))
def load(t,base):return dict(op='pload',type=t,base=base)
def store(t,base,value):return dict(op='pstore',type=t,base=base,value=value)
def small(width,signed,base):return dict(op='ploadsmall',width=width,signed=signed,base=base)
def smallstore(width,base,value):return dict(op='pstoresmall',width=width,base=base,value=value)
def offset(scale,disp,base,index):return dict(op='poffset',scale=scale,disp=disp,base=base,index=index)
def gather(policy,base,offsets):return dict(op='pgather',policy=policy,base=base,offsets=offsets)
def run(args,root):
    r=subprocess.run(args,cwd=root,capture_output=True,text=True)
    if r.returncode:raise AssertionError(f'{args[0]} returned {r.returncode}: {r.stderr[:3000]} {r.stdout[:1000]}')
    return r.stdout
def reject(fn):
    try:fn()
    except LinkError:return
    raise AssertionError('invalid program accepted')

def bytes_checks(root):
    asm=['.intel_syntax noprefix','.text'];expected=bytearray();counts={}
    def add(kind,line,code):
        asm.append(line);expected.extend(code);counts[kind]=counts.get(kind,0)+1
    disps=(-2147483648,-129,-128,0,127,128,2147483647)
    for width,r,base,disp in itertools.product(pm.SMALL,range(16),range(16),disps):
        size={1:'BYTE',2:'WORD',4:'DWORD'}[width]
        addr=f'{size} PTR [{R64[base]}{disp:+}]'
        for signed in (False,True):
            mn='movsxd' if width==4 and signed else 'mov' if width==4 else 'movsx' if signed else 'movzx'
            dest=R32[r] if width==4 and not signed else R64[r]
            add('narrow',f'{mn} {dest},{addr}',pm.small_load(width,signed,r,base,disp))
        reg={1:R8,2:R16,4:R32}[width][r]
        add('narrow',f'mov {addr},{reg}',pm.small_store(width,r,base,disp))
    # R12 is a valid GPR index. RSP is not. YMM4 is valid VSIB,
    # including when X=0: never reuse ordinary SIB's no-index sentinel.
    for width,r,base,idx,scale,disp in itertools.product(pm.SMALL,(0,4,8,15),(4,5,12,13),(0,12,15),(1,2,4,8),(-129,0,127,128)):
        addr=f'{ {1:"BYTE",2:"WORD",4:"DWORD"}[width] } PTR [{R64[base]}+{R64[idx]}*{scale}{disp:+}]'
        add('narrow-index',f'mov {addr},{ {1:R8,2:R16,4:R32}[width][r] }',pm.small_store(width,r,base,disp,idx,scale))
        add('narrow-index',f'{ "movsxd" if width==4 else "movsx" } {R64[r]},{addr}',pm.small_load(width,True,r,base,disp,idx,scale))
    for d,i,m in itertools.permutations(range(16),3):
        add('vsib-triple',f'vpgatherqq ymm{d},QWORD PTR [rax+ymm{i}*1],ymm{m}',pm.vsib(d,0,i,1,0,m))
    for base,i,scale,disp in itertools.product(range(16),range(16),(1,2,4,8),disps):
        d,m=[x for x in (0,7,15) if x!=i][:2]
        add('vsib-address',f'vpgatherqq ymm{d},QWORD PTR [{R64[base]}+ymm{i}*{scale}{disp:+}],ymm{m}',pm.vsib(d,base,i,scale,disp,m))
    for base,idx,scale,disp in itertools.product(range(16),(0,1,8,12,15),(1,2,4,8),disps):
        add('lea',f'lea rax,[{R64[base]}+{R64[idx]}*{scale}{disp:+}]',fp.mem(b'',1,b'\x8d',0,base,disp,idx,scale))
    (root/'forms.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','forms.o','forms.s'],root)
    run(['objcopy','-O','binary','-j','.text','forms.o','forms.bin'],root)
    actual=(root/'forms.bin').read_bytes()
    if bytes(expected)!=actual:
        at=next((i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b),min(len(expected),len(actual)))
        raise AssertionError(f'GNU assembly divergence at {at}: {expected[at:at+22].hex()} vs {actual[at:at+22].hex()}')
    for args in ((0,0,0,1,0,15),(0,0,4,1,0,4),(0,0,4,3,0,15),(0,0,4,1,1<<31,15)):
        reject(lambda:pm.vsib(*args))
    reject(lambda:pm.small_store(1,0,0,0,4,1))
    return dict(forms=sum(counts.values()),groups=counts,bytes=len(actual))

def make_document(wide_abi,is_cfg):
    fs=[];decl=[];checks=[];guard_good=[];guard_bad=[]
    c_types={'i64':'uint64_t','ptr':'void*','f32':'float','f64':'double',
             'v2i64':'VI','v2f64':'VD','v4f32':'VF','v16i8':'VB','v8i16':'VH','v4i32':'VL',
             'v4i64':'WI','v4f64':'WD'}
    # Unaligned arbitrary bit copies for all 12 representations, plus
    # pointer identity and exact overlapping stores (snapshot before write).
    for t in fp.TYPES:
        width=fp.WIDTHS[t];name='copy_'+t
        fs.append(fun(name,['ptr','ptr'],'ptr',[load(t,p(0)),store(t,p(1),v(0))],v(1)))
        decl.append(f'extern void* {name}(void*,void*);')
        checks.append(f'checkcopy({name},{width},src,dst,j);')
        guard_good.append(f'if({name}(edge-{width},dst)!=dst)fail("edge {name}",0);')
        guard_good.append(f'if({name}(src,edge-{width})!=edge-{width})fail("edge store {name}",0);')
        for side in ('read','write'):
            args=f'edge-{width}+1,dst' if side=='read' else f'src,edge-{width}+1'
            guard_bad.append(f'{name}({args});')
        if t in w.TYPES and not wide_abi:continue
        ctype=c_types[t];readname='read_'+t;writename='write_'+t
        fs.append(fun(readname,['ptr'],t,[load(t,p(0))],v(0)))
        fs.append(fun(writename,['ptr',t],'ptr',[store(t,p(0),p(1))],v(0)))
        decl.extend([f'extern {ctype} {readname}(void*);',f'extern void* {writename}(void*,{ctype});'])
        # Valid pointer representation for direct C pointer ABI.
        setup='void* q=src+17;memcpy(src+1,&q,8);' if t=='ptr' else ''
        checks.append(f'{{ {setup} {ctype} qv={readname}(src+1); unsigned char bits[{width}]; memcpy(bits,&qv,{width});'
                      f' if(memcmp(bits,src+1,{width}))fail("{readname}",j);memset(dst,0xaa,128);'
                      f' if({writename}(dst+3,qv)!=dst+3||memcmp(dst+3,bits,{width})||dst[2]!=0xaa||dst[3+{width}]!=0xaa)fail("{writename}",j); }}')
    for width in pm.SMALL:
        for signed in (False,True):
            name=f'small_{width}_{int(signed)}'
            fs.append(fun(name,['ptr'],'i64',[small(width,signed,p(0))],v(0)))
            decl.append(f'extern uint64_t {name}(void*);')
            checks.append(f'if({name}(src+1)!=smalloracle(src+1,{width},{int(signed)}))fail("{name}",j);')
            guard_good.append(f'if({name}(edge-{width})!=smalloracle(edge-{width},{width},{int(signed)}))fail("edge {name}",0);')
            if width>1:guard_bad.append(f'(void){name}(edge-{width}+1);')
            else:guard_bad.append(f'(void){name}(edge);')
        name=f'small_store_{width}'
        fs.append(fun(name,['ptr','i64'],'ptr',[smallstore(width,p(0),p(1))],v(0)))
        decl.append(f'extern void* {name}(void*,uint64_t);')
        checks.append(f'{{ uint64_t q=next();memset(dst,0xaa,128);if({name}(dst+1,q)!=dst+1||memcmp(dst+1,&q,{width})||dst[0]!=0xaa||dst[{width}+1]!=0xaa)fail("{name}",j); }}')
        guard_good.append(f'if({name}(edge-{width},0xfedcba9876543210ULL)!=edge-{width})fail("edge {name}",0);')
        guard_bad.append(f'{name}(edge-{width}+1,123);')
    # Pointer arithmetic is modulo 2^64. A noncanonical result is never
    # dereferenced in this arithmetic-only test.
    for scale,disp in itertools.product((1,2,4,8),(-2147483648,-129,-128,-1,0,127,128,2147483647)):
        name=f'addr_{len(fs)}'
        fs.append(fun(name,['i64','i64'],'i64',[dict(op='pfromword',arg=p(0)),offset(scale,disp,v(0),p(1)),dict(op='ptoword',arg=v(1))],v(2)))
        decl.append(f'extern uint64_t {name}(uint64_t,uint64_t);')
        checks.append(f'{{uint64_t a=next(),b=next();if({name}(a,b)!=a+b*{scale}+(uint64_t)({disp}LL))fail("{name}",j);}}')
    # Gather includes duplicated and negative byte offsets, unaligned reads
    # and signed offset extremes in the mathematical address-only oracle.
    for policy in ('scalar','auto'):
        name='gather_'+policy
        body=[load('v4i64',p(1)),dict(op='copy',arg=v(0)),gather(policy,p(0),v(1)),dict(op='copy',arg=v(2)),store('v4i64',p(2),v(3))]
        fs.append(fun(name,['ptr','ptr','ptr'],'ptr',body,v(4)))
        decl.append(f'extern void* {name}(void*,void*,void*);')
        checks.append(f'{{int64_t indices[4]={{(int64_t)(next()%80)-40,0,-1,(int64_t)(next()%80)-40}}; if(j&1)indices[1]=indices[0];'
                      f'uint64_t oracle[4];for(int k=0;k<4;k++)memcpy(&oracle[k],src+48+indices[k],8);'
                      f'if({name}(src+48,indices,dst+3)!=dst+3||memcmp(dst+3,oracle,32))fail("{name}",j); }}')
        guard_good.append(f'{{int64_t ix[4]={{-24,-8,-16,-8}};if({name}(edge,ix,dst)!=dst)fail("edge {name}",0);}}')
        guard_bad.append(f'{{int64_t ix[4]={{-24,-8,0,-16}};{name}(edge,ix,dst);}}')
        # A scalar value live across a gather must survive the fixed mask/
        # index clobbers and vzeroupper.
        name='live_'+policy
        body=[load('f64',p(0)),load('v4i64',p(1)),gather(policy,p(2),v(1)),store('v4i64',p(3),v(2)),store('f64',p(4),v(0))]
        fs.append(fun(name,['ptr']*5,'ptr',body,v(4)))
        decl.append(f'extern void* {name}(void*,void*,void*,void*,void*);')
        checks.append(f'{{int64_t ix[4]={{-7,1,8,-2}};uint64_t orc[4];for(int k=0;k<4;k++)memcpy(&orc[k],src+40+ix[k],8);'
                      f'if({name}(src+1,ix,src+40,dst+3,dst+48)!=dst+48||memcmp(dst+48,src+1,8)||memcmp(dst+3,orc,32))fail("{name}",j);}}')
    # Independent integer and FP argument banks, pointer stack overflow,
    # pointer-valued return and the direct closed internal call route.
    params=['ptr']*8+['f64','i64']
    body=[store('i64',p(7),p(9)),load('i64',p(7)),store('i64',p(6),v(1)),store('f64',p(5),p(8))]
    fs.append(fun('pointer_target',params,'ptr',body,v(2)))
    fs.append(fun('pointer_wrapper',params,'ptr',[dict(op='call',target='pointer_target',args=[p(i) for i in range(len(params))])],v(0)))
    for name in ('pointer_target','pointer_wrapper'):
        decl.append(f'extern void* {name}('+','.join(['void*']*8+['double','uint64_t'])+');')
        checks.append(f'{{uint64_t q=next();double d;memcpy(&d,src+1,8);'
                      f'if({name}(dst,dst,dst,dst,dst,dst+16,dst+24,dst+40,d,q)!=dst+24||memcmp(dst+24,&q,8)||memcmp(dst+40,&q,8)||memcmp(dst+16,&d,8))fail("{name}",j);}}')
    # Observe memory effects across an internal call that aliases the same
    # address: initial store -> callee load/modify/store -> caller reload.
    fs.append(fun('alias_callee',['ptr','i64'],'i64',[load('i64',p(0)),
        dict(op='iadd',type='i64',left=v(0),right=p(1)),store('i64',p(0),v(1))],v(1)))
    fs.append(fun('alias_caller',['ptr','i64','i64'],'i64',[store('i64',p(0),p(1)),
        dict(op='call',target='alias_callee',args=[v(0),p(2)]),load('i64',p(0)),
        dict(op='iadd',type='i64',left=v(1),right=v(2))],v(3)))
    decl.append('extern uint64_t alias_caller(void*,uint64_t,uint64_t);')
    checks.append('{uint64_t a=next(),b=next(),q=a+b; if(alias_caller(dst+3,a,b)!=q+q||memcmp(dst+3,&q,8))fail("alias_caller",j);}')
    # A true CFG: pointer cell round trip + phi, address calculation and
    # external memory effect in the successor. Store result is a pointer.
    if is_cfg:
        fs.append(dict(name='cfg_pointer',params=['ptr','ptr','i64'],result='ptr',cells=['ptr'],blocks=[
            dict(params=[],body=[dict(op='store',cell=0,arg=p(0))],term=dict(op='jump',edge=dict(target=1,args=[p(1)]))),
            dict(params=['ptr'],body=[dict(op='load',cell=0),offset(1,-1,v(0),p(2)),load('i64',v(1)),store('i64',p(3),v(2))],
                 term=dict(op='return',arg=v(3)))]))
        decl.append('extern void* cfg_pointer(void*,void*,uint64_t);')
        checks.append('if(cfg_pointer(src+16,dst+3,7)!=dst+3||memcmp(dst+3,src+22,8))fail("cfg_pointer",j);')
    source=r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
typedef uint64_t VI __attribute__((vector_size(16)));
typedef double VD __attribute__((vector_size(16)));
typedef float VF __attribute__((vector_size(16)));
typedef unsigned char VB __attribute__((vector_size(16)));
typedef uint16_t VH __attribute__((vector_size(16)));
typedef uint32_t VL __attribute__((vector_size(16)));
typedef uint64_t WI __attribute__((vector_size(32)));
typedef double WD __attribute__((vector_size(32)));
'''+ '\n'.join(decl) + r'''
static uint64_t state=0x9e3779b97f4a7c15ULL;
static uint64_t next(void){state^=state<<13;state^=state>>7;state^=state<<17;return state;}
static void fail(const char*n,int i){fprintf(stderr,"%s sample %d\n",n,i);exit(1);}
static uint64_t smalloracle(void*p,int w,int sign){uint64_t q=0;memcpy(&q,p,w);if(sign&&(q&(1ULL<<(8*w-1))))q|=UINT64_MAX<<(8*w);return q;}
static void checkcopy(void*(*f)(void*,void*),int w,unsigned char*src,unsigned char*dst,int j){
 unsigned char original[128], expected[128];memcpy(original,src,128);memcpy(expected,src,128);
 memset(dst,0xaa,128);if(f(src+1,dst+3)!=dst+3||memcmp(dst+3,src+1,w)||dst[2]!=0xaa||dst[3+w]!=0xaa)fail("copy",j);
 memmove(expected+3,expected+1,w);
 if(f(src+1,src+3)!=src+3||memcmp(src,expected,128))fail("overlap",j);
 memcpy(src,original,128);
}
int main(int argc,char**argv){
 unsigned char src[128],dst[128];for(int k=0;k<128;k++)src[k]=(unsigned char)next();
 size_t page=(size_t)sysconf(_SC_PAGESIZE);
 unsigned char*area=mmap(0,2*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(area==MAP_FAILED||mprotect(area+page,page,PROT_NONE))return 2;
 unsigned char*edge=area+page;memset(area,0x93,page);
 if(argc==2){switch(atoi(argv[1])){
'''+ '\n'.join(f'case {i}: {stmt} return 0;' for i,stmt in enumerate(guard_bad)) + r'''
 default:return 3;}}
'''+ '\n'.join(guard_good) + r'''
 for(int j=0;j<768;j++){for(int k=0;k<128;k++)src[k]=(unsigned char)next();
'''+ '\n'.join(checks) + r'''
 }munmap(area,2*page);return 0;
}
'''
    return document(*fs),source,len(checks),len(guard_good),len(guard_bad)

def cpu_checks(root):
    actual=w.host_state()
    feature=w.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6)
    modes=[None]
    if actual.avx:modes.append(feature)
    if actual.avx2:modes.append(actual)
    campaigns=observations=guard_success=faults=0
    counts={}
    for route,state,allocated in itertools.product((fp,cfg),modes,(False,True)):
        mode=w.target_mode(state)
        doc,source,n,edge_cases,trap_cases=make_document(mode!=w.SPLIT,route is cfg)
        objs=route.compile_objects(doc,True,True,state,allocated)[0]
        names=[]
        for i,raw in enumerate(objs):
            obj=parse_object(raw)
            if obj.name=='gather_auto':
                has=pm.vsib(0,0,13,1,0,15) in obj.text
                assert has==(mode==w.AVX2),'gather dispatch mismatch'
            if obj.name=='gather_scalar':assert pm.vsib(0,0,13,1,0,15) not in obj.text
            path=root/f'case{i}.o';path.write_bytes(raw);names.append(path.name)
        (root/'host.c').write_text(source)
        run(['cc','-O2','-fno-strict-aliasing',*(['-mavx'] if mode!=w.SPLIT else ['-msse2']),'host.c',*names,'-o','host'],root)
        run([str(root/'host')],root)
        for i in range(trap_cases):
            proc=subprocess.run([str(root/'host'),str(i)],capture_output=True,preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
            assert proc.returncode==-11,(route.__name__,mode,allocated,i,proc.returncode)
        # Closed canonical ELF path: only arithmetic on a synthetic
        # address, no dereference. The native process exits with 110.
        pure=fun('main',[],'i64',[dict(op='bits',type='i64',bits=100),dict(op='pfromword',arg=v(0)),
            dict(op='bits',type='i64',bits=3),offset(4,-2,v(1),v(2)),dict(op='ptoword',arg=v(3))],v(4))
        image,_=route.compile_executable(document(pure),packed_enabled=True,observation=state,allocate_vectors=allocated)
        exe=root/'closed';exe.write_bytes(image);exe.chmod(0o700)
        assert subprocess.run([str(exe)],capture_output=True).returncode==110
        campaigns+=1;observations+=768*n;guard_success+=edge_cases;faults+=trap_cases
        counts[mode]=counts.get(mode,0)+1
    return dict(campaigns=campaigns,mode_campaigns=counts,oracle_groups=observations,guard_success=guard_success,faults=faults,closed_images=campaigns)

def admission():
    invalid=[
        fun('bad',['i64'],'i64',[load('i64',p(0))],v(0)),
        fun('bad',['ptr'],'ptr',[dict(op='bits',type='ptr',bits=1)],v(0)),
        fun('bad',['ptr','ptr'],'i64',[dict(op='iadd',type='i64',left=p(0),right=p(1))],v(0)),
        fun('bad',['ptr','ptr'],'ptr',[store('i64',p(0),p(1))],v(0)),
        fun('bad',['ptr','i64'],'ptr',[offset(3,0,p(0),p(1))],v(0)),
        fun('bad',['ptr','i64'],'ptr',[offset(1,1<<31,p(0),p(1))],v(0)),
        fun('bad',['ptr','i64'],'ptr',[smallstore(8,p(0),p(1))],v(0)),
        fun('bad',['ptr'],'i64',[small(1,1,p(0))],v(0)),
        fun('bad',['ptr'],'i64',[dict(op='pfromword',arg=p(0))],v(0)),
        fun('bad',['ptr'],'v4i64',[dict(op='bits',type='v4f64',bits=0),gather('auto',p(0),v(0))],v(1)),
        fun('bad',['ptr'],'v4i64',[dict(op='bits',type='v4i64',bits=0),gather('wrong',p(0),v(0))],v(1))]
    count=0;state=w.VectorState(7,(1<<26)|(1<<27)|(1<<28),32,6)
    for route,f in itertools.product((fp,cfg),invalid):
        reject(lambda:route.compile_objects(document(f),True,True,state));count+=1
    bad_phi=dict(name='bad',params=['i64'],result='ptr',cells=[],blocks=[
        dict(params=[],body=[],term=dict(op='jump',edge=dict(target=1,args=[p(0)]))),
        dict(params=['ptr'],body=[],term=dict(op='return',arg=p(1)))])
    reject(lambda:cfg.compile_objects(document(bad_phi)));count+=1
    plan=fp.classify(('ptr',)*7+('f64',))[0]
    assert plan[6]==('stack',0) and plan[7]==('fp',0)
    rng=random.Random(530053)
    for _ in range(16000):
        a,b=rng.getrandbits(64),rng.getrandbits(64);s=rng.choice((1,2,4,8));d=rng.randrange(-(1<<31),1<<31)
        assert pm.address_model(a,b,s,d)==(ct_mask(a+b*s+d))
        for width in pm.SMALL:
            raw=(a&MASK).to_bytes(8,'little')[:width]
            for signed in (False,True):
                assert pm.small_model(a,width,signed)==int.from_bytes(raw,'little',signed=signed)&MASK
    return dict(rejections=count,arithmetic_observations=16000*7)
def ct_mask(x):return x% (1<<64)
def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        print(json.dumps(dict(admission=admission(),gnu=bytes_checks(root),cpu=cpu_checks(root)),indent=2))
if __name__=='__main__':main()
