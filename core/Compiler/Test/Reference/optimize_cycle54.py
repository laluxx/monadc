#!/usr/bin/env python3
"""Cycle 54 independent ELF/CPU tests: typed callback and code symbols.
This is portable reference evidence, not native Monad evaluation."""
from pathlib import Path
import copy
import itertools
import json
import random
import struct
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import WideVector as wide

def p(i):return ['p',i]
def v(i):return ['v',i]
def fun(name,params,result,body,ret):
    return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def decl(name,params,result):return dict(name=name,params=params,result=result)
def addr(name):return dict(op='fnaddr',target=name)
def icall(proto,target,args):return dict(op='icall',prototype=proto,target=target,args=args)
def call(name,args):return dict(op='call',target=name,args=args)
def bits(n,t='i64'):return dict(op='bits',type=t,bits=n)
def add(a,b):return dict(op='iadd',type='i64',left=a,right=b)
def document(fs,externals=()):return dict(functions=list(fs),externals=list(externals))
def reject(f):
    try:f()
    except sl.LinkError:return
    raise AssertionError('invalid program accepted')
def run(args,root):
    r=subprocess.run(args,cwd=root,capture_output=True,text=True)
    if r.returncode:raise AssertionError((args,r.returncode,r.stdout[-2000:],r.stderr[-3000:]))
    return r.stdout

def assembler(root):
    # Independently check the exact RIP-address instruction, high bank
    # callback and its prefix encodings for both frame displacement sizes.
    forms=['.intel_syntax noprefix','.text','.globl probe','probe:','lea rax,[rip+unknown]']
    expected=bytearray(fp.mem(b'',1,b'\x8d',0,None,0,rip=True))
    for disp in (-2147483648,-4096,-129,-128,-8,0,127,128,2147483647):
        forms.extend([f'mov r11,[rbp{disp:+}]','call r11'])
        expected.extend(fp.word_mem(True,11,5,disp)+b'\x41\xff\xd3')
    (root/'forms.s').write_text('\n'.join(forms)+'\n')
    run(['as','--64','-o','forms.o','forms.s'],root)
    run(['objcopy','-O','binary','-j','.text','forms.o','forms.bin'],root)
    assert (root/'forms.bin').read_bytes()==expected
    rela=run(['readelf','-rW','forms.o'],root)
    assert 'R_X86_64_PC32' in rela and 'unknown - 4' in rela
    return dict(byte_forms=19,bytes=len(expected))

def fixture(has_wide,is_cfg):
    # Two independent C callback definitions with deliberately different
    # results. Argument order is positional: all overflow classes occur.
    ts=['i64','f64']*8+['f64','f64']
    wrapper_args=[p(i+1) for i in range(len(ts))]
    fs=[
        fun('fixed_identity',['i64'],'i64',[],p(0)),
        fun('fixed_plus',['i64'],'i64',[bits(7),add(p(0),v(0))],v(1)),
        fun('get_self',[],'ptr',[addr('get_self')],v(0)),
        fun('get_foreign',[],'ptr',[addr('foreign_sum')],v(0)),
        fun('get_local',[],'ptr',[addr('fixed_plus')],v(0)),
        fun('typed_dispatch',['ptr','i64'],'i64',[icall('fixed_identity',p(0),[p(1)])],v(0)),
        fun('foreign_direct',ts,'f64',[call('foreign_sum',[p(i) for i in range(len(ts))])],v(0)),
        fun('foreign_address_call',ts,'f64',[addr('foreign_sum'),icall('foreign_sum',v(0),[p(i) for i in range(len(ts))])],v(1)),
        fun('foreign_dispatch',['ptr']+ts,'f64',[icall('callback_prototype',p(0),wrapper_args)],v(0)),
        fun('direct_and_address',['i64'],'i64',[addr('fixed_plus'),call('fixed_plus',[p(0)]),icall('fixed_identity',v(0),[v(1)])],v(2)),
        # A callback is loaded from mutable external memory, not a local
        # named symbol, and the same value lives through argument staging.
        fun('memory_dispatch',['ptr','i64'],'i64',[dict(op='pload',type='ptr',base=p(0)),icall('fixed_identity',v(0),[p(1)])],v(1)),
        fun('pointer_return',['ptr','ptr'],'ptr',[icall('pointer_proto',p(0),[p(1)])],v(0)),
        # Packed value live across a callback must not remain in a
        # caller-clobbered register. Callback's own vector result is used.
        fun('narrow_live',['ptr','v2i64','v2i64'],'v2i64',[
            dict(op='vadd',type='v2i64',left=p(1),right=p(2)),
            icall('narrow_proto',p(0),[p(1)]),
            dict(op='vadd',type='v2i64',left=v(0),right=v(1))],v(2)),
    ]
    ds=[decl('foreign_sum',ts,'f64'),decl('callback_prototype',ts,'f64'),
        decl('pointer_proto',['ptr'],'ptr'),decl('narrow_proto',['v2i64'],'v2i64')]
    if has_wide:
        wts=['v4i64']*9
        ds.append(decl('wide_proto',wts,'v4i64'))
        fs.append(fun('wide_dispatch',['ptr']+wts,'v4i64',[
            icall('wide_proto',p(0),[p(i+1) for i in range(9)])],v(0)))
    if is_cfg:
        # A real diamond: selected pointer travels through a typed block
        # parameter; address selection cannot be replaced with direct call.
        fs.append(dict(name='branch_dispatch',params=['i64','i64'],result='i64',cells=[],blocks=[
            dict(params=[],body=[],term=dict(op='branch',cond=p(0),yes=dict(target=1,args=[]),no=dict(target=2,args=[]))),
            dict(params=[],body=[addr('fixed_plus')],term=dict(op='jump',edge=dict(target=3,args=[v(0)]))),
            dict(params=[],body=[addr('fixed_identity')],term=dict(op='jump',edge=dict(target=3,args=[v(0)]))),
            dict(params=['ptr'],body=[icall('fixed_identity',p(2),[p(1)])],term=dict(op='return',arg=v(0)))]))
    ctype={'i64':'uint64_t','f64':'double'}
    args=', '.join(f'{ctype[t]} a{i}' for i,t in enumerate(ts))
    types=', '.join(ctype[t] for t in ts)
    expression=' + '.join(f'{i+1}*(double)a{i}' for i in range(len(ts)))
    callargs=', '.join(f'({"uint64_t" if t=="i64" else "double"})(j+{i+1})' for i,t in enumerate(ts))
    wargs=', '.join(f'WI a{i}' for i in range(9))
    wsum='+'.join(f'{i+1}*a{i}' for i in range(9))
    wactual=', '.join(f'(WI){{j+{i},j+{i+1},j+{i+2},j+{i+3}}}' for i in range(9))
    source=f'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint64_t VI __attribute__((vector_size(16)));
typedef uint64_t WI __attribute__((vector_size(32)));
typedef double (*mixed_callback)({types});
double foreign_sum({args}) {{ return {expression}; }}
static double other_sum({args}) {{return 10000-({expression});}}
extern uint64_t fixed_identity(uint64_t);
extern uint64_t fixed_plus(uint64_t);
extern void *get_self(void),*get_foreign(void),*get_local(void);
extern uint64_t typed_dispatch(void*,uint64_t),direct_and_address(uint64_t),memory_dispatch(void*,uint64_t);
extern double foreign_direct({types}),foreign_address_call({types}),foreign_dispatch(void*,{types});
extern void *pointer_return(void*,void*);
extern VI narrow_live(void*,VI,VI);
static uint64_t twice(uint64_t x) {{return x*2;}}
static void *id_pointer(void *p) {{return p;}}
static VI narrow_cb(VI p) {{return p*3;}}
static void check(int ok,const char* text) {{if(!ok){{fprintf(stderr,"%s\\n",text);exit(1);}}}}
'''
    if has_wide:
        source+=f'''
static WI wide_cb({wargs}) {{return {wsum};}}
extern WI wide_dispatch(void*,{','.join(['WI']*9)});
'''
    if is_cfg:source+='extern uint64_t branch_dispatch(uint64_t,uint64_t);\n'
    source+=f'''
int main(void) {{
 check(get_self()==(void*)get_self,"self PC32");
 check(get_foreign()==(void*)foreign_sum,"foreign PC32");
 check(get_local()==(void*)fixed_plus,"local PC32");
 for(uint64_t j=1;j<=256;j++){{
  check(typed_dispatch((void*)twice,j)==2*j,"foreign callback");
  check(typed_dispatch((void*)fixed_plus,j)==j+7,"local callback");
  check(direct_and_address(j)==j+14,"mixed relocs");
  void *slot=(void*)twice;
  check(memory_dispatch(&slot,j)==j*2,"memory callback");
  slot=(void*)fixed_plus;
  check(memory_dispatch(&slot,j)==j+7,"changed memory callback");
  check(pointer_return((void*)id_pointer,&slot)==&slot,"pointer return");
  double expected=foreign_sum({callargs});
  check(foreign_direct({callargs})==expected,"direct external overflow");
  check(foreign_address_call({callargs})==expected,"address external overflow");
  check(foreign_dispatch((void*)foreign_sum,{callargs})==expected,"mixed callback overflow");
  check(foreign_dispatch((void*)other_sum,{callargs})==10000-expected,"runtime callback choice");
  VI a={{j,j+1}},b={{j+2,j+3}},got=narrow_live((void*)narrow_cb,a,b),want=a*4+b;
  check(got[0]==want[0]&&got[1]==want[1],"vector survives callback");
'''
    if has_wide:
        source+=f'''
  WI w=wide_dispatch((void*)wide_cb,{wactual}),wanted=wide_cb({wactual});
  for(int i=0;i<4;i++)check(w[i]==wanted[i],"nine YMM callback ABI");
'''
    if is_cfg:source+='  check(branch_dispatch(j&1,j)==j+((j&1)?7:0),"phi callback");\n'
    source+=' }return 0;}\n'
    return document(fs,ds),source

def closed_fixture():
    return document([
        fun('callee',['i64'],'i64',[bits(5),add(p(0),v(0))],v(1)),
        fun('main',[],'i64',[addr('callee'),bits(63),icall('prototype_only',v(0),[v(1)]),
            call('callee',[v(2)])],v(3))],[decl('prototype_only',['i64'],'i64')])

def cpu(root):
    state=wide.host_state()
    modes=[None]
    if state.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if state.avx2:modes.append(state)
    counts={}
    campaigns=observations=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        mode=wide.target_mode(obs);has_wide=mode!=wide.SPLIT
        d,source=fixture(has_wide,route is cfg)
        objects,contracts,_=route.compile_objects(d,True,True,obs,allocated)
        paths=[]
        for i,raw in enumerate(objects):
            o=sl.parse_object(raw)
            if o.name=='get_self':
                assert o.references[0][1:] == ('get_self',2)
            if o.name=='foreign_dispatch':
                assert not o.references and b'\x41\xff\xd3' in o.text
            if o.name=='direct_and_address':
                assert {sl.reference_parts(ref)[2] for ref in o.references}=={2,4}
                assert contracts[o.name].addresses==('fixed_plus',)
            path=root/f'f{i}.o';path.write_bytes(raw);paths.append(path.name)
        (root/'host.c').write_text(source)
        # Non-PIE: this cycle's PC32 is a closed/non-preemptible code
        # address, not GOTPCREL for arbitrary shared-library addresses.
        run(['cc','-O2','-fno-strict-aliasing','-no-pie','-Wl,-z,noexecstack',
             '-mavx' if has_wide else '-msse2','host.c',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        image,layout=route.compile_executable(closed_fixture(),packed_enabled=True,observation=obs,allocate_vectors=allocated)
        exe=root/'closed';exe.write_bytes(image);exe.chmod(0o700)
        assert subprocess.run([str(exe)]).returncode==73
        assert 'prototype_only' not in dict(layout.placements)
        campaigns+=1;observations+=256*(11+int(has_wide)*4+int(route is cfg))
        counts[mode]=counts.get(mode,0)+1
    return dict(campaigns=campaigns,mode_campaigns=counts,oracle_groups=observations,closed_images=campaigns)

def reject_cases():
    cases=0
    valid=decl('proto',['i64'],'i64')
    def bad(route,expression,params=['ptr','i64'],result='i64',declarations=[valid]):
        nonlocal cases
        reject(lambda:route.compile_objects(document([fun('bad',params,result,[expression],v(0))],declarations)))
        cases+=1
    for route in (fp,cfg):
        bad(route,icall('proto',p(1),[p(1)]))
        bad(route,icall('proto',p(0),[p(0)]))
        bad(route,icall('proto',p(0),[]))
        bad(route,icall('missing',p(0),[p(1)]))
        bad(route,icall('proto',v(0),[p(1)]))
        bad(route,addr('missing'),result='ptr')
        bad(route,addr('proto'),result='i64')
        bad(route,addr('proto'),result='ptr',declarations=[valid,valid])
        bad(route,addr('proto'),result='ptr',declarations=[decl('bad',['i64'],'i64')])
        bad(route,addr('proto'),result='ptr',declarations=[decl('proto',['wrong'],'i64')])
        bad(route,addr('proto'),result='ptr',declarations=[decl('proto',['i64']*257,'i64')])
        bad(route,addr('proto'),result='ptr',declarations=[decl('proto',['v4i64'],'v4i64')])
        bad(route,addr('proto'),result='ptr',declarations=[decl('proto',['v2i64'],'v2i64')])
        foreign=document([fun('main',[],'i64',[bits(2),call('proto',[v(0)])],v(1))],[valid])
        reject(lambda:route.compile_executable(foreign));cases+=1
        foreign_addr=document([fun('main',[],'i64',[addr('proto'),bits(2)],v(1))],[valid])
        reject(lambda:route.compile_executable(foreign_addr));cases+=1
        empty_entry=document([fun('notmain',[],'i64',[bits(2)],v(0))],[decl('main',[],'i64')])
        reject(lambda:route.compile_executable(empty_entry));cases+=1
    return cases

def corruption():
    raw=fp.canonical_object('f',b'\x48\x8d\x05'+bytes(4)+b'\xe8'+bytes(4)+b'\xc3',[(3,'g',2),(8,'g')])
    section_headers=sl.EH.unpack_from(raw)[6]
    text_at=sl.SH.unpack_from(raw,section_headers+64)[4]
    rela_at=sl.SH.unpack_from(raw,section_headers+128)[4]
    count=0
    for at,patch in [
        (text_at,b'\x49'),(text_at+1,b'\x8b'),(text_at+2,b'\x04'),(text_at+3,b'\x01'),
        (rela_at,struct.pack('<Q',2)),(rela_at+8,struct.pack('<I',4)),
        (rela_at+8,struct.pack('<I',1)),(rela_at+16,struct.pack('<q',0)),
        (rela_at+24,struct.pack('<Q',3)),(rela_at+24+8,struct.pack('<I',2)),
    ]:
        mutation=bytearray(raw);mutation[at:at+len(patch)]=patch
        reject(lambda:sl.parse_object(bytes(mutation)));count+=1
    objs,contracts,_=fp.compile_objects(closed_fixture())
    image,layout=sl.link_objects(objs,'main',contracts)
    parsed=[sl.parse_object(o) for o in objs]
    for at,_ in layout.patches:
        mutation=bytearray(image);mutation[sl.PAGE+at]^=1
        reject(lambda:sl.verify_executable(parsed,'main',contracts,bytes(mutation)));count+=1
        mutation=bytearray(image);mutation[sl.PAGE+at-1]^=1
        reject(lambda:sl.verify_executable(parsed,'main',contracts,bytes(mutation)));count+=1
    spoof=dict(contracts);spoof['main']=sl.Contract(0,{'callee':1})
    reject(lambda:sl.link_objects(objs,'main',spoof));count+=1
    spoof['main']=sl.Contract(0,{},('callee',))
    reject(lambda:sl.link_objects(objs,'main',spoof));count+=1
    return count

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        print(json.dumps(dict(gnu=assembler(root),admission_rejections=reject_cases(),corruptions=corruption(),cpu=cpu(root)),indent=2))
if __name__=='__main__':main()
