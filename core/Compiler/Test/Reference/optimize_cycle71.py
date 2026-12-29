#!/usr/bin/env python3
"""Cycle 71: real AMD64 scalar/packed conversion and x87 intrinsic checks.
Reference execution, not native Monad evaluation.
"""
import ctypes as C
import json
import math
import random
import struct
import subprocess
import tempfile
from pathlib import Path
from optimize_cycle64 import (cfg,fp,p,v,bits,word,block,function,ret,entry_stub,MappedCode,WORD,MASK)
from StaticLink import link_objects,read_contracts,LinkError
from optimize_cycle70 import assemble
import FloatConvert as convert

MODES={'nearest':0x000,'down':0x400,'up':0x800,'zero':0xc00}
FENV=C.CDLL(None)
FENV.fesetround.argtypes=[C.c_int]
FENV.fesetround.restype=C.c_int
FENV.fegetround.restype=C.c_int

def mode_observation(mode):
    return {fp.wide.SPLIT:None,fp.wide.AVX:fp.wide.VectorState(7,0x1c000000,0,6),
            fp.wide.AVX2:fp.wide.VectorState(7,0x1c000000,32,6)}[mode]

def fbits(t,x):
    return int.from_bytes(struct.pack('<f' if t=='f32' else '<d',x),'little')

def fvalue(t,x):
    return struct.unpack('<f' if t=='f32' else '<d',x.to_bytes(4 if t=='f32' else 8,'little'))[0]

def scalar_fixture(t,op):
    body=[]
    if op=='uitofp':arg=p(0)
    else:
        body.append(dict(op='bitin',type=t,arg=p(0)));arg=v(0)
    body.append(dict(op=op,type=t,arg=arg));result=v(len(body)-1)
    if op!='fptoui':
        body.append(dict(op='bitout',type=t,arg=result));result=v(len(body)-1)
    return function(t+'_'+op,[WORD],WORD,[block([],body,ret(result))])

def vector_fixture(n,op):
    to=op in ('vqsitofp','vquitofp');src=f'v{n}'+('i64' if to else 'f64');dst=f'v{n}'+('f64' if to else 'i64')
    body=[dict(op='pload',type=src,base=p(0)),dict(op=op,type=dst,arg=v(0)),
          dict(op='pstore',type=dst,base=p(1),value=v(1)),bits(WORD,0)]
    return function(f'v{n}_{op}',['ptr','ptr'],WORD,[block([],body,ret(v(3)))])

def hot_vector():
    t='v4i64';body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    a=add(dict(op='pload',type=t,base=p(0)));total=add(bits(WORD,0))
    for i in range(24):
        x=add(dict(op='vextract64',type=t,arg=a,lane=i%4));total=add(word('ixor',total,x))
    converted=add(dict(op='vqsitofp',type='v4f64',arg=a))
    for i in range(28):
        x=add(dict(op='vextract64',type=t,arg=a,lane=i%4));total=add(word('iadd',total,x))
    add(dict(op='pstore',type='v4f64',base=p(1),value=converted))
    return function('hot_convert',['ptr','ptr'],WORD,[block([],body,ret(total))])

def program(mode,allocation,baseline=False):
    funcs=[entry_stub(),*(scalar_fixture(t,op) for t in convert.PREC for op in convert.SCALAR),
           *(vector_fixture(n,op) for n in (2,4) for op in convert.VECTOR),hot_vector()]
    if baseline:
        docs=[]
        for f in funcs:
            b=f['blocks'][0]
            docs.append(dict(name=f['name'],params=f['params'],result=f['result'],body=b['body'],**{'return':b['term']['arg']}))
        objs,contracts,_=fp.compile_objects_baseline(dict(functions=docs),packed_enabled=True,observation=mode_observation(mode))
        image,layout=link_objects(objs,'main',contracts)
        return MappedCode(image,layout),{}
    fs,sigs=cfg.check_module(dict(functions=funcs),packed_enabled=True,wide_abi=mode!=fp.wide.SPLIT)
    objs=[];contracts={};codes={}
    for f in fs:
        st={};code,refs,calls=cfg.compile_function(f,sigs,mode,allocate_vectors=allocation!='stack',
               allocate_words=allocation!='stack',cache_words=allocation=='cache',word_stats=st)
        if f.name=='hot_convert' and allocation!='stack':
            assert st['pairs']>=1 and st['sync']>=1,(mode,allocation,st)
        objs.append(fp.canonical_object(f.name,code,refs));codes[f.name]=code
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
    image,layout=link_objects(objs,'main',read_contracts(contracts))
    return MappedCode(image,layout),codes

def integer_cases(rng):
    a={0,1,2,3,MASK,MASK-1,1<<63,(1<<63)-1}
    for i in range(1,64):
        for d in (-3,-2,-1,0,1,2,3):
            if 0<=((1<<i)+d)<=MASK:a.add((1<<i)+d)
            a.add((-((1<<i)+d))&MASK)
    # Explicit halfway cases for each integer exponent and both precisions.
    for f in (23,52):
        for e in range(f+1,64):
            shift=e-f
            for high in (0,1,2,3,7):
                x=(1<<e)+(high<<shift)+(1<<(shift-1))
                for d in (-1,0,1):
                    a.add((x+d)&MASK);a.add((-(x+d))&MASK)
    return sorted(a)+[rng.getrandbits(64) for _ in range(512)]

def float_cases(t,rng):
    frac,bias,emask,sign=convert.PREC[t]
    m=(1<<frac)-1
    a=[]
    for exponent in sorted({0,1,2,bias-2,bias-1,bias,bias+1,bias+frac,bias+62,bias+63,bias+64,bias+65,emask-1,emask}):
        for f in (0,1,2,1<<(frac-1),(1<<(frac-1))-1,m-1,m):
            for s in (0,1):a.append((s<<sign)|(exponent<<frac)|f)
    for x in (-1.0,-0.999,-0.5,-0.0,0.0,0.5,1.0,1.5,2.0,2**32,2**63,2**64):
        n=fbits(t,x);a.extend([n,n^1])
    return a+[rng.getrandbits(sign+1) for _ in range(512)]

def independent_unsigned(t,bits):
    x=fvalue(t,bits)
    if not math.isfinite(x) or x<=-1 or x>=2**64:return MASK
    return int(x)

def check_convert(mapped,codes,mode,rounding,integers,floats):
    counts=0
    for t in convert.PREC:
        u=mapped.fn(t+'_uitofp',params=(C.c_uint64,))
        d=mapped.fn(t+'_fptoui',params=(C.c_uint64,))
        for a in integers:
            want=convert.integer_model(t,a,False,rounding)
            assert u(a)==want,(t,rounding,a,u(a),want)
            counts+=1
        for a in floats[t]:
            want=independent_unsigned(t,a)
            assert convert.unsigned_model(t,a)==want
            assert d(a)==want,(t,rounding,hex(a),d(a),want)
            counts+=1
    for n in (2,4):
        arr=C.c_uint64*n
        for op in convert.VECTOR:
            to=op in ('vqsitofp','vquitofp')
            f=mapped.fn(f'v{n}_{op}',params=(C.POINTER(C.c_uint64),)*2)
            payload=integers if to else floats['f64']
            # Every payload lane, including high ones and signed/NaN edges.
            for i in range(0,len(payload),n):
                lanes=(payload[i:i+n]+payload[:n])[:n]
                expected=[convert.integer_model('f64',x,op=='vqsitofp',rounding) if to else
                          convert.trunc_signed_model(x) if op=='vqfptosi' else independent_unsigned('f64',x) for x in lanes]
                out=arr();assert f(arr(*lanes),out)==0
                assert list(out)==expected,(mode,rounding,n,op,lanes,list(out),expected)
                counts+=n
            if codes and mode==fp.wide.AVX2 and to:
                assert bytes.fromhex('c4') in codes[f'v{n}_{op}']
                assert fp.wide.ZERO_UPPER in codes[f'v{n}_{op}']
    f=mapped.fn('hot_convert',params=(C.POINTER(C.c_uint64),)*2)
    arr=C.c_uint64*4
    for i in range(0,128,4):
        lanes=integers[i:i+4];out=arr()
        assert f(arr(*lanes),out)==(7*sum(lanes))&MASK
        assert list(out)==[convert.integer_model('f64',x,True,rounding) for x in lanes]
        counts+=5
    return counts

def trig_test(mapped,rng):
    counts=0
    for t in convert.PREC:
        frac,bias,emask,sign=convert.PREC[t]
        cases=[0,1,1<<sign,(1<<sign)|1,fbits(t,1.0),fbits(t,-1.0),
               fbits(t,math.pi/2),fbits(t,math.pi),fbits(t,2*math.pi)]
        cases.extend(fbits(t,rng.uniform(-1024,1024)) for i in range(512))
        invalid=[fbits(t,2**63),fbits(t,-2**63),fbits(t,float('inf')),fbits(t,-float('inf')),
                 (emask<<frac)|1,(emask<<frac)|(1<<(frac-1)),(1<<sign)|(emask<<frac)|3]
        qnan=(emask<<frac)|(1<<(frac-1))
        for op,model in (('sin',math.sin),('cos',math.cos)):
            f=mapped.fn(t+'_'+op,params=(C.c_uint64,))
            for x in cases:
                got=f(x)
                a=fvalue(t,x);want=model(a);actual=fvalue(t,got)
                assert abs(actual-want)<= (1e-7 if t=='f32' else 2e-15),(t,op,a,actual,want)
                if x in (0,1<<sign):assert got==(x if op=='sin' else fbits(t,1.0))
                counts+=1
            for x in invalid:
                assert f(x)==qnan,(t,op,hex(x),hex(f(x)))
                counts+=1
            limit=fbits(t,2**63)-1
            for x in (limit,limit|(1<<sign)):
                assert -1<=fvalue(t,f(x))<=1
                counts+=1
    return counts

def gnu_encodings():
    n=0
    for l in (0,1):
        r='ymm' if l else 'xmm'
        checks=[
          (fp.wide.rr(1,1,0x73,2,15,0,32,wide=l),f'vpsrlq $32,%{r}0,%{r}15'),
          (fp.wide.rr(2,1,0x59,13,None,13,wide=l),f'vpbroadcastq %xmm13,%{r}13'),
          (fp.wide.rr(2,1,0x29,13,0,13,wide=l),f'vpcmpeqq %{r}13,%{r}0,%{r}13'),
          (fp.wide.rr(1,1,0xdf,0,13,14,wide=l),f'vpandn %{r}14,%{r}13,%{r}0'),
          (fp.wide.rr(1,1,0x5c,15,15,13,wide=l),f'vsubpd %{r}13,%{r}15,%{r}15'),
          (fp.wide.rr(1,1,0x58,14,15,14,wide=l),f'vaddpd %{r}14,%{r}15,%{r}14')]
        for raw,asm in checks:
            assert raw==assemble(asm),(raw.hex(),asm,assemble(asm).hex())
            n+=1
    for t,c in (('f32','s'),('f64','l')):
        x87=0xd9 if t=='f32' else 0xdd
        for ins,b in ((f'fld{c} (%rsp)',bytes([x87,0x04,0x24])),
                      (f'fstp{c} (%rsp)',bytes([x87,0x1c,0x24])),
                      ('fsin',bytes.fromhex('d9 fe')),('fcos',bytes.fromhex('d9 ff'))):
            assert b==assemble(ins);n+=1
    for asm,b in (('bt $63,%rax',bytes.fromhex('48 0f ba e0 3f')),
                  ('bts $52,%rax',bytes.fromhex('48 0f ba e8 34')),
                  ('btr $63,%rax',bytes.fromhex('48 0f ba f0 3f'))):
        assert b==assemble(asm);n+=1
    return n

def reject():
    count=0
    for expr,types in ((dict(op='vqsitofp',type='v2i64',arg=p(0)),['v2i64']),
                      (dict(op='vquitofp',type='v4f64',arg=p(0)),['v2i64']),
                      (dict(op='vqfptoui',type='v4i64',arg=p(0)),['v4i64']),
                      (dict(op='fptoui',type='f64',arg=p(0)),['i64']),
                      (dict(op='sin',type='v2f64',arg=p(0)),['v2f64']),
                      (dict(op='uitofp',type='f32',arg=p(0),surprise=1),['i64'])):
        try:fp.check_expr(expr,types,[],{});assert False,expr
        except LinkError:count+=1
    for off in (0,-1,-1048584,True,fp.va.Resident((1,),-8)):
        try:convert.private(off);assert False,off
        except LinkError:count+=1
    return count

def fold_test():
    from MagicDivide import specialize
    def select(op,t,x):
        return specialize(dict(op=op,type=t,arg=v(0)),{0:x})
    def folded(op,t,x,want):
        a=select(op,t,x);assert a['op']=='bits' and a['bits']==want,(op,t,a,want)
    def retained(op,t,x):
        assert select(op,t,x)['op']==op,(op,t,x)
    folded('uitofp','f64',42,fbits('f64',42.0))
    folded('uitofp','f32',1<<63,fbits('f32',2**63))
    retained('uitofp','f64',MASK)
    retained('uitofp','f32',(1<<24)+1)
    folded('fptoui','f64',0x7ff0000000000001,MASK)
    folded('fptoui','f32',0xbf000000,0)
    folded('sin','f64',1<<63,1<<63)
    folded('cos','f32',1<<31,fbits('f32',1.0))
    folded('sin','f64',0x7ff0000000000000,0x7ff8000000000000)
    retained('sin','f64',fbits('f64',1.0))
    folded('vquitofp','v2f64',fp.qword.pack([1,1<<63]),fp.qword.pack([fbits('f64',1.),fbits('f64',2**63)]))
    retained('vquitofp','v2f64',fp.qword.pack([1,MASK]))
    retained('vqfptosi','v2i64',fp.qword.pack([fbits('f64',1.5),0]))
    folded('vqfptoui','v4i64',fp.qword.pack([fbits('f64',1.5),0,0x7ff0000000000001,fbits('f64',-0.5)]),
           fp.qword.pack([1,0,MASK,0]))
    return 14

def independent_abi(mode):
    # Generate public SysV typed function objects and link with an
    # independently compiled C caller. Check vector argument/return
    # classification as well as semantics and FP state conservation.
    functions=[entry_stub(),scalar_fixture('f64','fptoui'),
       function('trig_abi',['f64'],'f64',[block([], [dict(op='sin',type='f64',arg=p(0))],ret(v(0)))])]
    widths=[2]+([4] if mode!=fp.wide.SPLIT else [])
    decl=[];calls=[]
    for n in widths:
        decl.extend([f'typedef uint64_t U{n} __attribute__((vector_size({8*n})));',
                     f'typedef double D{n} __attribute__((vector_size({8*n})));'])
        for op in convert.VECTOR:
            to=op in ('vqsitofp','vquitofp')
            src=f'v{n}'+('i64' if to else 'f64');dst=f'v{n}'+('f64' if to else 'i64')
            name=f'abi_{n}_{op}'
            functions.append(function(name,[src],dst,[block([], [dict(op=op,type=dst,arg=p(0))],ret(v(0)))]))
            decl.append(f'extern {("D" if to else "U")}{n} {name}({("U" if to else "D")}{n});')
            calls.append(f"""
            {{
                U{n} a;
                for(int j=0;j<{n};j++) a[j]=next(&seed);
                {'D' if to else 'U'}{n} actual, expected;
                {'actual='+name+'(a);' if to else f'D{n} d; memcpy(&d,&a,sizeof d); actual={name}(d);'}
                for(int j=0;j<{n};j++) {{
                    {'volatile uint64_t x=a[j];' if to else 'volatile double x=d[j];'}
                    expected[j]={'(double)(int64_t)x' if op=='vqsitofp' else '(double)x' if op=='vquitofp' else 'signed_trunc(x)' if op=='vqfptosi' else 'unsigned_trunc(x)'};
                }}
                CHECK(!memcmp(&actual,&expected,sizeof actual));
            }}""")
    source=r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <fenv.h>
#include <math.h>
#include <xmmintrin.h>
#define CHECK(x) do { if(!(x)) { fprintf(stderr,"ABI/state line %d\n",__LINE__);return 1; } } while(0)
extern double trig_abi(double);
extern uint64_t f64_fptoui(uint64_t);
static uint64_t next(uint64_t *x) { *x ^= *x<<13; *x ^= *x>>7; *x ^= *x<<17; return *x; }
static uint64_t unsigned_trunc(double x) {
    if(!isfinite(x)||x<=-1.0||x>=0x1p64) return UINT64_MAX;
    return (uint64_t)x;
}
static uint64_t signed_trunc(double x) {
    if(!isfinite(x)||x< -0x1p63||x>=0x1p63) return UINT64_C(1)<<63;
    return (uint64_t)(int64_t)x;
}
static void save(unsigned char *p) { __asm__ volatile("fxsave %0":"=m"(*(unsigned char(*)[512])p)); }
""" + '\n'.join(decl) + r"""
int main(void) {
    uint64_t seed=710071;
    int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    for(int k=0;k<4;k++) {
        CHECK(!fesetround(modes[k]));
        for(int i=0;i<256;i++) {
""" + '\n'.join(calls) + r"""
        }
        CHECK(fegetround()==modes[k]);
        CHECK(!feclearexcept(FE_ALL_EXCEPT));
        CHECK(f64_fptoui(UINT64_C(0x7ff0000000000001))==UINT64_MAX);
        CHECK(fetestexcept(FE_ALL_EXCEPT)==0);
        unsigned csr=_mm_getcsr();
        /* DAZ + FTZ: integer decoding of subnormals is unaffected. */
        _mm_setcsr(csr|0x8040);
        CHECK(f64_fptoui(UINT64_C(0x0000000000000001))==0);
        CHECK(f64_fptoui(UINT64_C(0x8000000000000001))==0);
        CHECK(f64_fptoui(UINT64_C(0x7ff0000000000001))==UINT64_MAX);
        CHECK(_mm_getcsr()==(csr|0x8040));
        _mm_setcsr(csr);
        unsigned char before[512] __attribute__((aligned(16))), after[512] __attribute__((aligned(16)));
        save(before);
        for(int i=0;i<128;i++) {
            double x=(double)i*0.0078125;
            double y=trig_abi(x);
            CHECK(y>=0 && y<=1);
        }
        save(after);
        CHECK(!memcmp(before,after,2)); /* x87 control word */
        CHECK((before[3]&0x38)==(after[3]&0x38)); /* x87 TOP */
        CHECK(before[4]==after[4]); /* x87 abridged tag */
        CHECK(!memcmp(before+24,after+24,4)); /* MXCSR */
    }
    return 0;
}
"""
    fs,sigs=cfg.check_module(dict(functions=functions),packed_enabled=True,wide_abi=mode!=fp.wide.SPLIT)
    with tempfile.TemporaryDirectory(prefix='monad-cycle71-abi-') as td:
        root=Path(td);objects=[]
        for f in fs:
            if f.name=='main':continue
            code,refs,_=cfg.compile_function(f,sigs,mode)
            obj=root/(f.name+'.o');obj.write_bytes(fp.canonical_object(f.name,code,refs));objects.append(str(obj))
        (root/'caller.c').write_text(source)
        flags=['-mavx2'] if mode==fp.wide.AVX2 else ['-mavx'] if mode==fp.wide.AVX else ['-msse2','-mno-avx']
        subprocess.run(['cc','-O2','-frounding-math','-fno-tree-vectorize',*flags,
                        '-Wl,-z,noexecstack',str(root/'caller.c'),*objects,'-lm','-o',str(root/'caller')],check=True)
        subprocess.run([str(root/'caller')],check=True)
    return 4*256*4*sum(widths),4*(128+13)

def closed_elf(mode):
    body=[dict(op='uitofp',type='f64',arg=p(0)),dict(op='fptoui',type='f64',arg=v(0))]
    helper=function('convert_closed',[WORD],WORD,[block([],body,ret(v(1)))])
    f=function('main',[],WORD,[block([], [bits(WORD,42),
        dict(op='call',target='convert_closed',args=[v(0)])],ret(v(1)))])
    image,_=cfg.compile_executable(dict(functions=[f,helper]),packed_enabled=True,observation=mode_observation(mode))
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'cycle71';path.write_bytes(image);path.chmod(0o700)
        assert subprocess.run([str(path)]).returncode==42
    return 1

def main():
    rng=random.Random(710071)
    integers=integer_cases(rng);floats={t:float_cases(t,rng) for t in convert.PREC}
    state=fp.wide.host_state()
    modes=[fp.wide.SPLIT]+([fp.wide.AVX] if state.avx else [])+([fp.wide.AVX2] if state.avx2 else [])
    checks=trigs=elf=abi=fpstate=0;prior=FENV.fegetround()
    try:
        for mode in modes:
            for alloc in ('stack','global','cache','baseline'):
                mapped,codes=program(mode,alloc,alloc=='baseline')
                try:
                    for rounding,setting in MODES.items():
                        assert FENV.fesetround(setting)==0
                        checks+=check_convert(mapped,codes,mode,rounding,integers,floats)
                        assert FENV.fegetround()==setting
                    assert FENV.fesetround(0)==0
                    trigs+=trig_test(mapped,rng)
                finally:mapped.close()
            elf+=closed_elf(mode)
            a,b=independent_abi(mode);abi+=a;fpstate+=b
    finally:FENV.fesetround(prior)
    print(json.dumps(dict(cycle=71,conversion_comparisons=checks,trig_comparisons=trigs,
            gnu_encodings=gnu_encodings(),negative=reject(),closed_elf=elf,fold_checks=fold_test(),
            independent_abi_lanes=abi,fp_state_checks=fpstate,rounding_modes=list(MODES),modes=modes),indent=2))
if __name__=='__main__':main()
