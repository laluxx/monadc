#!/usr/bin/env python3
"""Independent GNU ELF/linker, C/CPU, Linux W^X and tamper campaigns.
Does not discharge any native Monad evaluation or compiler obligation."""
from pathlib import Path
import copy
import itertools
import json
import random
import resource
import signal
import struct
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import GlobalData as gd
import GlobalLink as gl
import WideVector as wide

def p(i):return ['p',i]
def v(i):return ['v',i]
def fun(name,params,result,body,ret):return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def var(name,t,writable,init):return dict(name=name,type=t,writable=writable,init=init)
def bvar(name,t,writable,bits):return var(name,t,writable,dict(bits=bits))
def addr(name):return dict(op='gaddr',target=name)
def load(name,t):return dict(op='gload',target=name,type=t)
def store(name,t,value):return dict(op='gstore',target=name,type=t,value=value)
def pload(t,base):return dict(op='pload',type=t,base=base)
def pstore(t,base,value):return dict(op='pstore',type=t,base=base,value=value)
def bits(n,t='i64'):return dict(op='bits',type=t,bits=n)
def add(a,b):return dict(op='iadd',type='i64',left=a,right=b)
def icall(proto,target,args):return dict(op='icall',prototype=proto,target=target,args=args)
def call(name,args):return dict(op='call',target=name,args=args)
def fnaddr(name):return dict(op='fnaddr',target=name)
def doc(fs,gs,externals=()):return dict(functions=list(fs),globals=list(gs),externals=list(externals))
def reject(f):
    try:f()
    except sl.LinkError:return
    raise AssertionError('invalid program accepted')
def run(args,root):
    r=subprocess.run(args,cwd=root,capture_output=True,text=True)
    if r.returncode:raise AssertionError((args,r.returncode,r.stdout[-2000:],r.stderr[-3000:]))
    return r.stdout
def execute(root,image,want):
    exe=root/'closed';exe.write_bytes(image);exe.chmod(0o700)
    r=subprocess.run([str(exe)],capture_output=True,preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
    assert r.returncode==want,(r.returncode,want,r.stderr)

def gnu(root):
    # Compare canonical object content, symbol metadata, relocations and
    # actual resolved bytes against a separately assembled GNU object.
    source='''.data
.balign 8
.globl writable55
.type writable55,@object
writable55: .quad 0x1122334455667788
.size writable55,8
.section .rodata
.balign 8
.globl alias55
.type alias55,@object
alias55: .quad writable55+3
.size alias55,8
.text
.globl code55
.type code55,@function
code55: leaq alias55(%rip),%rax
ret
.size code55,.-code55
'''
    (root/'gnu.s').write_text(source)
    run(['as','--64','-o','gnu.o','gnu.s'],root)
    for name,section in (('writable55','.data'),('alias55','.rodata'),('code55','.text')):
        run(['objcopy','-O','binary','-j',section,'gnu.o',name+'.bin'],root)
    code=b'\x48\x8d\x05'+bytes(4)+b'\xc3'
    fixtures=[
        gd.data_object('writable55',True,8,struct.pack('<Q',0x1122334455667788)),
        gd.data_object('alias55',False,8,bytes(8),[(0,'writable55',3)]),
        fp.canonical_object('code55',code,[(3,'alias55',2)])]
    for i,raw in enumerate(fixtures):(root/f'g{i}.o').write_bytes(raw)
    assert gd.parse_data_object(fixtures[0]).content==(root/'writable55.bin').read_bytes()
    assert gd.parse_data_object(fixtures[1]).content==(root/'alias55.bin').read_bytes()
    assert sl.parse_object(fixtures[2]).text==(root/'code55.bin').read_bytes()
    a=run(['readelf','-sW','g0.o'],root)
    assert 'OBJECT' in a and 'writable55' in a
    a=run(['readelf','-sW','g1.o'],root)
    assert 'OBJECT' in a and 'alias55' in a
    a=run(['readelf','-rW','g1.o'],root)
    assert 'R_X86_64_64' in a and 'writable55 + 3' in a
    a=run(['readelf','-rW','g2.o'],root)
    assert 'R_X86_64_PC32' in a and 'alias55 - 4' in a
    # A GNU relocatable link of our three single-provider objects must
    # preserve the same data relocation and named object/function roles.
    run(['ld','-r','-o','bundle.o','g0.o','g1.o','g2.o'],root)
    a=run(['readelf','-rW','bundle.o'],root)
    assert 'R_X86_64_64' in a and 'writable55 + 3' in a and 'R_X86_64_PC32' in a
    return dict(independent_sections=3,gnu_relocatable_links=1)

def fixture(is_cfg):
    rng=random.Random(550055)
    globals_=[];fs=[];c_decls=[];c_checks=[]
    # All represented widths, including V256 under legacy split mode:
    # memory ABI through i64/ptr wrappers avoids unsupported wide ABI.
    for t in fp.TYPES:
        width=fp.WIDTHS[t];value=0 if t=='ptr' else rng.getrandbits(width*8)
        pattern=value.to_bytes(width,'little')
        ro=f'ro_{t}';rw=f'rw_{t}'
        globals_.extend([bvar(ro,t,False,value),bvar(rw,t,True,value)])
        fs.extend([
            fun('read_'+ro,['ptr'],'ptr',[load(ro,t),pstore(t,p(0),v(0))],v(1)),
            fun('read_'+rw,['ptr'],'ptr',[load(rw,t),pstore(t,p(0),v(0))],v(1)),
            fun('write_'+rw,['ptr'],'ptr',[pload(t,p(0)),store(rw,t,v(0))],v(1)),
            fun('address_'+ro,[],'ptr',[addr(ro)],v(0)),
            fun('address_'+rw,[],'ptr',[addr(rw)],v(0))])
        c_decls.extend([f'extern void *read_{ro}(void*),*read_{rw}(void*),*write_{rw}(void*);',
            f'extern void *address_{ro}(void),*address_{rw}(void);',
            f'extern unsigned char {ro}[],{rw}[];'])
        expected=','.join(str(b) for b in pattern)
        init_src='void *q=src+17;memcpy(src+1,&q,8);' if t=='ptr' else ''
        c_checks.append(f'''{{
 unsigned char expected[{width}]={{{expected}}};
 check(address_{ro}()=={ro} && address_{rw}()=={rw},"address {t}");
 check((((uintptr_t){ro})%{width})==0 && (((uintptr_t){rw})%{width})==0,"alignment {t}");
 memset(dst,0xaa,128);read_{ro}(dst+3);
 check(!memcmp(dst+3,expected,{width})&&dst[2]==0xaa&&dst[{width}+3]==0xaa,"ro read {t}");
 {init_src}
 check(write_{rw}(src+1)=={rw},"store result {t}");
 memset(dst,0xaa,128);read_{rw}(dst+3);
 check(!memcmp(dst+3,src+1,{width})&&dst[2]==0xaa&&dst[{width}+3]==0xaa,"rw read {t}");
 check(!memcmp({rw},src+1,{width}),"exact object bytes {t}");
}}''')
    globals_ += [bvar('counter55','i64',True,21),bvar('constant55','i64',False,17),
        var('alias55','ptr',False,dict(data='counter55',offset=0)),
        var('byteptr55','ptr',True,dict(data='counter55',offset=3)),
        var('self55','ptr',True,dict(data='self55',offset=0)),
        var('callback55','ptr',True,dict(function='plus55')),
        var('external_callback55','ptr',False,dict(function='foreign_plus55')),
        var('foreign_alias55','ptr',False,dict(data='foreign_word55',offset=0))]
    fs+= [
        fun('plus55',['i64'],'i64',[load('constant55','i64'),add(p(0),v(0))],v(1)),
        fun('counter_add55',['i64'],'i64',[load('counter55','i64'),add(p(0),v(0)),store('counter55','i64',v(1)),load('counter55','i64')],v(3)),
        fun('read_through_alias55',[],'i64',[load('alias55','ptr'),pload('i64',v(0))],v(1)),
        fun('read_byte55',[],'i64',[load('byteptr55','ptr'),dict(op='ploadsmall',base=v(0),width=1,signed=False)],v(1)),
        fun('get_self55',[],'ptr',[load('self55','ptr')],v(0)),
        fun('dispatch55',['i64'],'i64',[load('callback55','ptr'),icall('plus55',v(0),[p(0)])],v(1)),
        fun('set_callback55',['ptr'],'ptr',[store('callback55','ptr',p(0))],v(0)),
        fun('restore_callback55',[],'ptr',[fnaddr('plus55'),store('callback55','ptr',v(0))],v(1)),
        fun('external_dispatch55',['i64'],'i64',[load('external_callback55','ptr'),icall('foreign_plus55',v(0),[p(0)])],v(1)),
        fun('foreign_read55',[],'i64',[load('foreign_word55','i64')],v(0)),
        fun('foreign_store55',['i64'],'ptr',[store('foreign_word55','i64',p(0))],v(0)),
        fun('foreign_alias_read55',[],'i64',[load('foreign_alias55','ptr'),pload('i64',v(0))],v(1))]
    if is_cfg:
        # Use actual branch-dependent stores and a block parameter,
        # not merely straight-line functions lifted into one block.
        fs.append(dict(name='branch_global55',params=['i64','i64'],result='i64',cells=[],blocks=[
            dict(params=[],body=[],term=dict(op='branch',cond=p(0),yes=dict(target=1,args=[p(1)]),no=dict(target=2,args=[]))),
            dict(params=['i64'],body=[store('counter55','i64',p(2))],term=dict(op='jump',edge=dict(target=3,args=[]))),
            dict(params=[],body=[bits(99),store('counter55','i64',v(0))],term=dict(op='jump',edge=dict(target=3,args=[]))),
            dict(params=[],body=[load('counter55','i64')],term=dict(op='return',arg=v(0)))]))
    externals=[dict(name='foreign_plus55',params=['i64'],result='i64'),dict(name='foreign_word55',type='i64',writable=True)]
    source='''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void check(int ok,const char* text){if(!ok){fprintf(stderr,"%s\\n",text);exit(1);}}
'''+ '\n'.join(c_decls)+'''
uint64_t foreign_word55=123;
uint64_t foreign_plus55(uint64_t a){return a+101;}
static uint64_t other55(uint64_t a){return a*3;}
extern uint64_t counter55,constant55;
extern void *self55;
extern uint64_t plus55(uint64_t),counter_add55(uint64_t),read_through_alias55(void),read_byte55(void);
extern void *get_self55(void),*set_callback55(void*),*restore_callback55(void);
extern uint64_t dispatch55(uint64_t),external_dispatch55(uint64_t),foreign_read55(void),foreign_alias_read55(void);
extern void *foreign_store55(uint64_t);
'''
    if is_cfg:source+='extern uint64_t branch_global55(uint64_t,uint64_t);\n'
    source+='''
int main(void){
 unsigned char src[128],dst[128];
 check(get_self55()==&self55,"self initializer");
 check(constant55==17 && counter55==21,"initial values");
 for(uint64_t j=1;j<=256;j++){
  for(int i=0;i<128;i++)src[i]=(unsigned char)(j*31+i*17);
'''+ '\n'.join(c_checks)+'''
  uint64_t before=counter55;
  check(counter_add55(j)==before+j,"global mutation");
  check(read_through_alias55()==counter55,"absolute data alias");
  check(read_byte55()==((counter55>>24)&255),"absolute data addend");
  check(dispatch55(j)==j+17,"global function pointer");
  set_callback55((void*)other55);
  check(dispatch55(j)==j*3,"mutable function pointer");
  restore_callback55();
  check(external_dispatch55(j)==j+101,"external function initializer");
  check(foreign_store55(j+700)==&foreign_word55,"external data store");
  check(foreign_read55()==j+700 && foreign_alias_read55()==j+700,"external data/load alias");
'''
    if is_cfg:source+='  check(branch_global55(j&1,j)==((j&1)?j:99),"CFG branch global");\n'
    source+=' }return 0;}\n'
    return doc(fs,globals_,externals),source

def closed_fixture():
    gs=[bvar('counter','i64',True,40),bvar('const','i64',False,17),
        var('alias','ptr',False,dict(data='counter',offset=0)),
        var('callback','ptr',True,dict(function='plus')),
        var('self','ptr',True,dict(data='self',offset=0))]
    fs=[fun('plus',['i64'],'i64',[load('const','i64'),add(p(0),v(0))],v(1)),
        fun('main',[],'i64',[load('counter','i64'),bits(16),add(v(0),v(1)),
            store('counter','i64',v(2)),load('alias','ptr'),pload('i64',v(4)),
            load('callback','ptr'),icall('plus',v(6),[v(5)])],v(7))]
    return doc(fs,gs)

def cpu(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    campaigns=groups=closed=0;counts={}
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        mode=wide.target_mode(obs)
        d,source=fixture(route is cfg)
        objects,contracts,_=route.compile_objects(d,True,True,obs,allocated)
        codes,objects_data=gl.split_objects(objects)
        assert len(codes)==len(d['functions']) and len(objects_data)==len(d['globals'])
        paths=[]
        for i,raw in enumerate(objects):
            f=root/f'case{i}.o';f.write_bytes(raw);paths.append(f.name)
        (root/'host.c').write_text(source)
        run(['cc','-O2','-fno-strict-aliasing','-no-pie','-Wl,-z,noexecstack','host.c',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        image,layout=route.compile_executable(closed_fixture(),packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,73)
        phdr=run(['readelf','-lW','closed'],root)
        loads=[line for line in phdr.splitlines() if line.strip().startswith('LOAD')]
        assert len(loads)==3 and 'R E' in loads[0] and 'RW' in loads[2] and 'E' not in loads[2]
        assert all(sym.address%(8 if sym.role!='code' else 16)==0 for sym in layout.symbols)
        campaigns+=1;closed+=1;groups+=256*(6*len(fp.TYPES)+8+int(route is cfg))
        counts[mode]=counts.get(mode,0)+1
    return dict(campaigns=campaigns,mode_campaigns=counts,oracle_groups=groups,closed_images=closed)

def permissions(root):
    # Escape through raw pointers is caller-valid/unsafe. Linux must
    # actually deny writes to read-only data/text and execution of any data.
    cases=0
    code_bits=int.from_bytes(b'\xb8\x2a\0\0\0\xc3\0\0','little')
    for route in (fp,cfg):
        for writable in (False,True):
            gs=[bvar('target','i64',writable,code_bits)]
            fs=[fun('main',[],'i64',[addr('target'),icall('proto',v(0),[])],v(1))]
            d=doc(fs,gs,[dict(name='proto',params=[],result='i64')])
            execute(root,route.compile_executable(d)[0],-signal.SIGSEGV);cases+=1
        for address in (addr('target'),fnaddr('main')):
            d=doc([fun('main',[],'i64',[address,bits(0),pstore('i64',v(0),v(1)),bits(1)],v(3))],[bvar('target','i64',False,3)])
            execute(root,route.compile_executable(d)[0],-signal.SIGSEGV);cases+=1
        # A writable global succeeds, unlike the read-only raw pointer.
        for writable in (False,True):
            d=doc([fun('main',[],'i64',[load('target','i64')],v(0))],[bvar('target','i64',writable,77)])
            image,layout=route.compile_executable(d)
            execute(root,image,77);cases+=1
            assert (layout.ro==b'\0')==writable and (layout.rw==b'\0')!=writable
    return dict(expected_faults=8,empty_lane_successes=4,total=cases)

def admission():
    gs=[bvar('counter','i64',True,0),bvar('const','i64',False,0)]
    bad=[
        fun('bad',['i64'],'ptr',[store('const','i64',p(0))],v(0)),
        fun('bad',['ptr'],'ptr',[store('counter','i64',p(0))],v(0)),
        fun('bad',[],'f32',[load('counter','f32')],v(0)),
        fun('bad',[],'ptr',[addr('missing')],v(0)),
        fun('bad',[],'ptr',[fnaddr('counter')],v(0)),
        fun('bad',[],'i64',[call('counter',[])],v(0)),
        fun('bad',[],'ptr',[addr('bad')],v(0)),
        fun('bad',['ptr'],'i64',[icall('counter',p(0),[])],v(0))]
    bad_global=[
        bvar('counter','i64',True,0),bvar('main','i64',True,0),
        bvar('overflow','f32',False,1<<32),bvar('ptr','ptr',True,1),
        var('badptr','i64',True,dict(data='counter',offset=0)),
        var('badptr','ptr',True,dict(data='counter',offset=8)),
        var('badptr','ptr',True,dict(data='counter',offset=-1)),
        var('badptr','ptr',True,dict(data='main',offset=0)),
        var('badptr','ptr',True,dict(function='counter')),
        var('badptr','ptr',True,dict(function='unknown')),
        var('badptr','ptr',True,dict(data='unknown',offset=0)),
        var('badptr','ptr',1,dict(bits=0)),
        var('badptr','unknown',False,dict(bits=0))]
    main=fun('main',[],'i64',[bits(0)],v(0))
    n=0
    for route in (fp,cfg):
        for f in bad:
            reject(lambda:route.compile_objects(doc([f],gs)));n+=1
        for g in bad_global:
            reject(lambda:route.compile_objects(doc([main],[*gs,g])));n+=1
        for g in (bvar('vec','v4i64',True,0),bvar('vec','v2i64',True,0)):
            reject(lambda:route.compile_objects(doc([main],[g])));n+=1
        external=[dict(name='external',type='i64',writable=True)]
        d=doc([main],[var('alias','ptr',True,dict(data='external',offset=0))],external)
        reject(lambda:route.compile_executable(d));n+=1
        d=doc([fun('main',[],'i64',[load('external','i64')],v(0))],gs,external)
        reject(lambda:route.compile_executable(d));n+=1
    return n

def corruption(root):
    n=0
    raw=gd.data_object('alias',False,8,bytes(8),[(0,'target',2)])
    shoff=sl.EH.unpack_from(raw)[6]
    data_at=sl.SH.unpack_from(raw,shoff+64)[4]
    rel_at=sl.SH.unpack_from(raw,shoff+128)[4]
    sym_at=sl.SH.unpack_from(raw,shoff+192)[4]
    for at,value in [
        (data_at,b'\x01'),(shoff+72,struct.pack('<Q',3)),
        (shoff+72,struct.pack('<Q',7)),(shoff+112,struct.pack('<Q',3)),
        (sym_at+52,b'\x12'),(rel_at+8,struct.pack('<I',2)),
        (rel_at+8,struct.pack('<Q',(999<<32)|1)),(rel_at+16,struct.pack('<q',-1)),
        (rel_at,struct.pack('<Q',1)),(shoff+172,struct.pack('<I',2))]:
        changed=bytearray(raw);changed[at:at+len(value)]=value
        reject(lambda:gd.parse_data_object(bytes(changed)));n+=1
    for writable,alignment,content,refs in [
        (True,3,bytes(8),[]),(False,4,bytes(8),[(0,'target',0)]),
        (True,8,bytes(8),[(0,'target',0),(0,'target',0)]),
        (False,8,bytes(8),[(8,'target',0)]),(True,8,b'\1'+bytes(7),[(0,'target',0)])]:
        reject(lambda:gd.data_object('bad',writable,alignment,content,refs));n+=1
    raw_objects,contracts,_=fp.compile_objects(closed_fixture())
    image,layout=gl.link_global_objects(raw_objects,'main',contracts)
    codes,data=gl.split_objects(raw_objects)
    p_=layout.plan
    positions=[68,124,180,236,128,136,208,288,p_.text_end,p_.ro_end,p_.rw_at]
    # Include every authorized displacement and absolute field as well as
    # bytes in both permission lanes and otherwise unrelated padding.
    positions += [sl.PAGE+at for at,_ in layout.code_patches]
    positions += [(p_.ro_at if lane=='ro' else p_.rw_at)+at for lane,at,_ in layout.data_patches]
    for at in positions:
        changed=bytearray(image);changed[at]^=1
        reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,bytes(changed)));n+=1
    reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,image[:-1]));n+=1
    reject(lambda:gl.link_global_objects([*raw_objects,gd.data_object('main',True,8,bytes(8))],'main',contracts));n+=1
    for ref in [(0,'counter',8),(0,'plus',1),(0,'missing',0)]:
        reject(lambda:gl.link_global_objects([*raw_objects,gd.data_object('bad',True,8,bytes(8),[ref])],'main',contracts));n+=1
    # Forge a direct call to STT_OBJECT, with a matching call manifest.
    call_data=fp.canonical_object('main',b'\xe8'+bytes(4)+b'\xc3',[(1,'target')])
    reject(lambda:gl.link_global_objects([call_data,gd.data_object('target',True,8,bytes(8))],'main',{'main':sl.Contract(0,{'target':0})}));n+=1
    return n

def multipage(root):
    # Raw object supports more than one typed scalar's extent. Verify
    # cross-page lane placement, distinct permissions and large alignment.
    d=doc([fun('main',[],'i64',[load('large','i64')],v(0))],[],[dict(name='large',type='i64',writable=False)])
    objects,contracts,_=fp.compile_objects(d)
    content=struct.pack('<Q',81)+bytes(8192)
    raw=[*objects,gd.data_object('large',False,32,content),
         gd.data_object('next',False,32,b'X'*32),
         gd.data_object('mutable',True,32,bytes(10000))]
    image,l=gl.link_global_objects(raw,'main',contracts)
    execute(root,image,81)
    syms={s.name:s for s in l.symbols}
    assert syms['next'].address%32==0 and syms['next'].address>=syms['large'].address+len(content)
    assert l.plan.rw_at%sl.PAGE==0 and l.plan.rw_at>=l.plan.ro_end
    return dict(ro_bytes=l.plan.ro_size,rw_bytes=l.plan.rw_size,elf_bytes=len(image))

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        print(json.dumps(dict(gnu=gnu(root),admission_rejections=admission(),corruptions=corruption(root),
          cpu=cpu(root),permissions=permissions(root),multipage=multipage(root)),indent=2))
if __name__=='__main__':main()
