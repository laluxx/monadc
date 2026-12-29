#!/usr/bin/env python3
"""Independent reciprocal certificates, actual generated AMD64 code,
GNU assembler byte comparison and C/libm FMA oracle. Native Monad laws
are separate and cannot be discharged by this test."""
import ctypes
import itertools
import json
import mmap
import random
import resource
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import MagicDivide as md
import FusedFP as ff
import WideVector as w
from StaticLink import LinkError, parse_object

MASK=md.MAX
def p(i):return ['p',i]
def v(i):return ['v',i]
def lit(n):return dict(op='bits',type='i64',bits=n)
def binop(op,a,b):return dict(op=op,type='i64',left=a,right=b)
def fun(name,params,result,body,ret):return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def document(*fs):return dict(functions=list(fs))
def run(args,root):
    
    r=subprocess.run(args,cwd=root,capture_output=True,text=True)
    if r.returncode:raise AssertionError(f"{args[0]} failed: {r.stderr[:3000]}")
    return r.stdout
def reject(fn):
    try:fn()
    except LinkError:return
    raise AssertionError('invalid program was accepted')

def oracle(op,n,d):
    if op[1]=='s':
        n=n if n<1<<63 else n-(1<<64)
        d=d if d<1<<63 else d-(1<<64)
    if d==0 or (n==-(1<<63) and d==-1):return None
    q=abs(n)//abs(d)
    if (n<0)!=(d<0):q=-q
    return ((n-q*d) if op.endswith('rem') else q)&MASK

def plan_checks():
    rng=random.Random(520052)
    ds=set(range(1,1024)) | {MASK,1<<63}
    for b in range(1,64):
        ds.update(x for x in ((1<<b)-1,1<<b,(1<<b)+1) if x<=MASK)
    ds.update(rng.randrange(1,1<<64) for _ in range(6000))
    counts={};nchecks=0
    for d in sorted(ds):
        plan=md.plan(d)
        assert plan.mode!='hardware' and md.valid(d,plan),(d,plan)
        counts[plan.mode]=counts.get(plan.mode,0)+1
        ns=[0,1,d-1,d,d+1 if d<MASK else d,MASK,MASK-1,1<<63,(MASK//d)*d]
        ns.extend(rng.getrandbits(64) for _ in range(48))
        for n in ns:
            assert md.quotient(n,d,plan)==n//d,(d,n,plan)
            for op in md.OPS:
                assert md.model(op,n,d)==oracle(op,n,d)
            nchecks+=1
    assert not md.valid(7,md.Plan('multiply',1,2))
    assert not md.valid(3,md.Plan('add',1,64))
    assert md.encode('iudiv',7,md.Plan('multiply',1,2)).endswith(fp.WORD_BINARY['iudiv'])
    assert md.model('isrem',1<<63,MASK) is None
    return dict(divisors=len(ds),quotient_observations=nchecks,semantic_observations=4*nchecks,plans=counts)

def bytes_checks(root):
    asm=['.intel_syntax noprefix','.text'];expected=bytearray();count=0
    def add(line,data):
        nonlocal count
        asm.append(line);expected.extend(data);count+=1
    names={'f32':'ss','f64':'sd','v4f32':'ps','v2f64':'pd','v4f64':'pd'}
    for t,suffix in names.items():
        reg='ymm' if t=='v4f64' else 'xmm'
        size={'f32':'DWORD','f64':'QWORD','v4f32':'XMMWORD','v2f64':'XMMWORD','v4f64':'YMMWORD'}[t]
        for op in (ff.SCALAR if t in ('f32','f64') else ff.PACKED):
            name='v'+('fmadd' if op.lstrip('v')=='fma' else op.lstrip('v'))+'213'+suffix
            for a,b,c in itertools.product(range(16),repeat=3):
                add(f'{name} {reg}{a},{reg}{b},{reg}{c}',ff.register(op,t,a,b,c,True))
            for a,b,off in itertools.product((0,7,8,15),(0,7,8,15),(-129,-128,0,127,128)):
                add(f'{name} {reg}{a},{reg}{b},{size} PTR [r12+r13*4{off:+}]',
                    ff.memory(op,t,a,b,12,off,True,13,4))
    (root/'fused.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','fused.o','fused.s'],root)
    run(['objcopy','-O','binary','-j','.text','fused.o','fused.bin'],root)
    actual=(root/'fused.bin').read_bytes()
    assert actual==expected, 'GNU FMA encoding disagreement'
    return dict(forms=count,bytes=len(actual))

def magic_code_checks():
    rng=random.Random(520053)
    ds=sorted({0,1,2,3,5,7,9,10,31,63,64,65,127,128,129,255,256,257,1<<31,(1<<32)-1,1<<32,(1<<63)-1,1<<63,(1<<63)+1,MASK-1,MASK}|
              {(-x)&MASK for x in (2,3,5,7,31,256,257)}|{rng.getrandbits(64) for _ in range(88)})
    fs=[];cases=[]
    for op,d in itertools.product(md.OPS,ds):
        k=len(fs); variant=k%3
        explicit=dict(op='idivconst',type='i64',kind=op,arg=p(0),divisor=d)
        body=[explicit] if variant==0 else [lit(d),binop(op,p(0),v(0))] if variant==1 else [lit(d),dict(op='copy',arg=v(0)),binop(op,p(0),v(1))]
        fs.append(fun('magic'+str(k),['i64'],'i64',body,v(len(body)-1)))
        cases.append((op,d))
    # Parameter and cell values must remain unknown. Phi parameters also
    # remain unknown even if another predecessor supplied a literal.
    for op in md.OPS:
        fs.append(fun('dynamic'+op,['i64','i64'],'i64',[binop(op,p(0),p(1))],v(0)))
    cfs=fs+[
        dict(name='cellunknown',params=['i64','i64'],result='i64',cells=['i64'],blocks=[
            dict(params=[],body=[lit(7),dict(op='store',cell=0,arg=p(1)),dict(op='load',cell=0),binop('iudiv',p(0),v(1))],term=dict(op='return',arg=v(2)))]),
        dict(name='phiunknown',params=['i64','i64'],result='i64',cells=[],blocks=[
            dict(params=[],body=[lit(3)],term=dict(op='jump',edge=dict(target=1,args=[p(1)]))),
            dict(params=['i64'],body=[binop('iurem',p(0),p(2))],term=dict(op='return',arg=v(0)))])]
    calls=0
    for route,functions in ((fp,fs),(cfg,cfs)):
        objs=route.compile_objects(document(*functions))[0]
        codes=[parse_object(o).text for o in objs]
        allcode=b''.join(codes)
        # Seal mapping RX before calling it.
        mm=mmap.mmap(-1,len(allcode),prot=mmap.PROT_READ|mmap.PROT_WRITE)
        mm.write(allcode)
        addr=ctypes.addressof(ctypes.c_char.from_buffer(mm))
        libc=ctypes.CDLL(None,use_errno=True)
        libc.mprotect.argtypes=(ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int)
        assert libc.mprotect(addr,len(allcode),mmap.PROT_READ|mmap.PROT_EXEC)==0
        at=0
        for code,(op,d) in zip(codes,cases):
            f=ctypes.CFUNCTYPE(ctypes.c_uint64,ctypes.c_uint64)(addr+at);at+=len(code)
            fallback=d==0 or (op[1]=='s' and d==MASK)
            assert (fp.WORD_BINARY[op] in code)==fallback,(op,d,code.hex())
            for n in [0,1,2,d,(d-1)&MASK,(d+1)&MASK,MASK,MASK-1,1<<63,(1<<63)-1]+[rng.getrandbits(64) for _ in range(120)]:
                q=oracle(op,n,d)
                if q is None:continue
                got=f(n);assert got==q,(route.__name__,op,n,d,got,q)
                calls+=1
        for i,code in enumerate(codes[len(cases):]):
            op=md.OPS[i] if i<4 else 'iudiv' if i==4 else 'iurem'
            assert fp.WORD_BINARY[op] in code
            f=ctypes.CFUNCTYPE(ctypes.c_uint64,ctypes.c_uint64,ctypes.c_uint64)(addr+at);at+=len(code)
            for n,d in ((100,7),(100,9),(MASK,3),(1<<63,7),(47,11)):
                assert f(n,d)==oracle(op,n,d)
                calls+=1
        del f
        mm.close()
    return dict(cpu_observations=calls,function_variants=len(fs)+len(cfs))

def faults(root):
    seen=0
    for route,op,(n,d) in itertools.product((fp,cfg),md.OPS,((42,0),(1<<63,MASK))):
        if oracle(op,n,d) is not None:continue
        f=fun('main',[],'i64',[lit(n),lit(d),binop(op,v(0),v(1))],v(2))
        raw=route.compile_executable(document(f))[0]
        exe=root/'fault';exe.write_bytes(raw);exe.chmod(0o700)
        proc=subprocess.run([str(exe)],capture_output=True,preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
        assert proc.returncode==-8,(route.__name__,op,proc.returncode)
        seen+=1
    return seen

def fused_document():
    fs=[];decl=[];checks=[]
    data=(('f32','float','float',1),('f64','double','double',1),
          ('v4f32','VF','float',4),('v2f64','VD','double',2),('v4f64','VW','double',4))
    for t,ctype,base,lanes in data:
        for i,op in enumerate(ff.SCALAR if lanes==1 else ff.PACKED):
            name=f'fn_{t}_{i}'
            # Local operand copies exercise both XMM residency and forced
            # wide address homes. Result is copied to test pair publication.
            body=[dict(op='copy',arg=p(j)) for j in range(3)]
            body += [dict(op=op,type=t,left=v(0),right=v(1),addend=v(2)),dict(op='copy',arg=v(3))]
            fs.append(fun(name,[t]*3,t,body,v(4)))
            direct=name+'_home'
            direct_body=body[:4]+[dict(op=op,type=t,left=v(3),right=v(1),addend=v(2))]
            fs.append(fun(direct,[t]*3,t,direct_body,v(4)))
            decl+= [f'extern {ctype} {x}({ctype},{ctype},{ctype});' for x in (name,direct)]
            oracle_name='of' if base=='float' else 'od'
            same='samef' if base=='float' else 'samed'
            if lanes==1:
                checks.append(f'{{ {base} a={base[0]}a[0], b={base[0]}b[0], c={base[0]}c[0]; if(!{same}({name}(a,b,c),{oracle_name}({i},a,b,c))) fail("{name}",j); if(!{same}({direct}(a,b,c),{oracle_name}({i},{oracle_name}({i},a,b,c),b,c))) fail("{direct}",j); }}')
            else:
                checks.append(f'{{ {ctype} a,b,c; memcpy(&a,{base[0]}a,sizeof a); memcpy(&b,{base[0]}b,sizeof b); memcpy(&c,{base[0]}c,sizeof c); {ctype} out={name}(a,b,c), out2={direct}(a,b,c); for(int k=0;k<{lanes};k++) {{ if(!{same}(out[k],{oracle_name}({i},a[k],b[k],c[k]))) fail("{name}",j); if(!{same}(out2[k],{oracle_name}({i},{oracle_name}({i},a[k],b[k],c[k]),b[k],c[k]))) fail("{direct}",j); }} }}')
    # Deliberately separate ordinary arithmetic: no implicit contraction.
    fs.append(fun('nonfused',['f64']*3,'f64',[dict(op='mul',type='f64',left=p(0),right=p(1)),dict(op='add',type='f64',left=v(0),right=p(2))],v(1)))
    decl.append('extern double nonfused(double,double,double);')
    source=r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <fenv.h>
typedef float VF __attribute__((vector_size(16)));
typedef double VD __attribute__((vector_size(16)));
typedef double VW __attribute__((vector_size(32)));
'''+ '\n'.join(decl) + r'''
static uint64_t state=0x9e3779b97f4a7c15ULL;
static uint64_t next(void){state^=state<<13;state^=state>>7;state^=state<<17;return state;}
static double bd(uint64_t u){double x;memcpy(&x,&u,8);return x;}
static float bf(uint32_t u){float x;memcpy(&x,&u,4);return x;}
static double od(int k,double a,double b,double c){return fma(k>=2?-a:a,b,k&1?-c:c);}
static float of(int k,float a,float b,float c){return fmaf(k>=2?-a:a,b,k&1?-c:c);}
static int samed(double a,double b){return (isnan(a)&&isnan(b))||!memcmp(&a,&b,8);}
static int samef(float a,float b){return (isnan(a)&&isnan(b))||!memcmp(&a,&b,4);}
static void fail(const char*n,int i){fprintf(stderr,"%s sample %d\n",n,i);exit(1);}
int main(void){
 int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
 if(fn_f64_0(1+0x1p-27,1-0x1p-27,-1)==nonfused(1+0x1p-27,1-0x1p-27,-1)) fail("contraction",0);
 uint64_t e[]={0,1,0x8000000000000000ULL,0x7ff0000000000000ULL,0xfff0000000000000ULL,0x7ff8000000000001ULL,0x7fefffffffffffffULL,0x0010000000000000ULL,0x3ff0000000000000ULL,0xbff0000000000000ULL};
 uint32_t f[]={0,1,0x80000000U,0x7f800000U,0xff800000U,0x7fc00001U,0x7f7fffffU,0x00800000U,0x3f800000U,0xbf800000U};
 for(int m=0;m<4;m++){if(fesetround(modes[m])) return 2;
 for(int j=0;j<800;j++){ double da[4],db[4],dc[4];float fa[4],fb[4],fc[4];
 for(int k=0;k<4;k++){
   da[k]=bd(j<200?e[next()%10]:next());db[k]=bd(j<200?e[next()%10]:next());dc[k]=bd(j<200?e[next()%10]:next());
   fa[k]=bf(j<200?f[next()%10]:next());fb[k]=bf(j<200?f[next()%10]:next());fc[k]=bf(j<200?f[next()%10]:next());
 }
'''+ '\n'.join(checks) + r'''
 }}return 0;
}
'''
    return document(*fs),source

def fma_checks(root):
    doc,source=fused_document()
    actual=w.host_state()
    feature=w.VectorState(1,(1<<12)|(1<<26)|(1<<27)|(1<<28),0,6)
    assert feature.fma and feature.avx and not feature.avx2
    for state in (None,w.VectorState(1,feature.leaf1_ecx&~(1<<12),0,6),
                  w.VectorState(1,feature.leaf1_ecx,0,2),
                  w.VectorState(1,feature.leaf1_ecx&~(1<<27),0,6)):
        for route in (fp,cfg):
            reject(lambda:route.compile_objects(document(doc['functions'][0]),True,True,state))
    reject(lambda:ff.register('fma','f64',0,1,2,False))
    bad=fun('bad',['i64']*3,'i64',[dict(op='fma',type='i64',left=p(0),right=p(1),addend=p(2))],v(0))
    reject(lambda:fp.compile_objects(document(bad),True,True,feature))
    bad=fun('bad',['f64','f64','f32'],'f64',[dict(op='fma',type='f64',left=p(0),right=p(1),addend=p(2))],v(0))
    reject(lambda:cfg.compile_objects(document(bad),True,True,feature))
    executions=0;cfg_observations=0
    # True multi-block path: opaque wide operands cross typed phi and a
    # private cell, then the result passes through a second cell load.
    cfg_fn=dict(name='cfg_fused',params=['v4f64']*3,result='v4f64',cells=['v4f64'],blocks=[
        dict(params=[],body=[dict(op='store',cell=0,arg=p(0))],
             term=dict(op='jump',edge=dict(target=1,args=[p(1),p(2)]))),
        dict(params=['v4f64']*2,body=[dict(op='load',cell=0),
             dict(op='vfma',type='v4f64',left=v(0),right=p(3),addend=p(4)),
             dict(op='store',cell=0,arg=v(1)),dict(op='load',cell=0)],
             term=dict(op='return',arg=v(2)))])
    cfg_doc=document(*doc['functions'],cfg_fn)
    source=source.replace('static uint64_t state=', '#ifdef CFG_ROUTE\nextern VW cfg_fused(VW,VW,VW);\n#endif\nstatic uint64_t state=')
    source=source.replace(' }}return 0;', r'''
#ifdef CFG_ROUTE
 VW a,b,c;memcpy(&a,da,32);memcpy(&b,db,32);memcpy(&c,dc,32);
 VW z=cfg_fused(a,b,c);for(int k=0;k<4;k++)if(!samed(z[k],od(0,a[k],b[k],c[k])))fail("cfg_fused",j);
#endif
 }}return 0;''')
    (root/'host.c').write_text(source)
    for route,allocated,state in itertools.product((fp,cfg),(False,True),(feature,actual)):
        if state is None or not state.fma:continue
        objs=route.compile_objects(cfg_doc if route is cfg else doc,True,True,state,allocated)[0]
        names=[]
        for i,raw in enumerate(objs):
            path=root/f'case{i}.o';path.write_bytes(raw);names.append(path.name)
        if actual and actual.fma:
            run(['cc','-O2','-mavx','-ffp-contract=off','-frounding-math','-fno-builtin-fma','-fno-builtin-fmaf',*(['-DCFG_ROUTE'] if route is cfg else []),'host.c',*names,'-lm','-o','host'],root)
            run([str(root/'host')],root);executions+=1
            if route is cfg:cfg_observations+=4*800*4
    return dict(cpu_campaigns=executions,lane_observations=executions*4*800*4*2*12+cfg_observations,cfg_cell_phi_observations=cfg_observations,host_fma=bool(actual and actual.fma))

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        print(json.dumps(dict(reciprocal=plan_checks(),gnu=bytes_checks(root),magic_cpu=magic_code_checks(),faults=faults(root),fused=fma_checks(root)),indent=2))
if __name__=='__main__':main()
