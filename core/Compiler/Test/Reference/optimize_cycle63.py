#!/usr/bin/env python3
"""Independent GNU/GD relocation, Linux CPU, dynamic loader and TLS relaxation oracles."""
from pathlib import Path
import copy,itertools,json,sys,tempfile,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import StaticLink as sl
import ScalarFP as fp
import TypedCFG as cfg
import GlobalData as gd
import GlobalLink as gl
import WideVector as wide
import VectorAlloc as va
import TLSRelax as relax
from optimize_cycle55 import p,v,fun,var,load,bits,doc,reject,run,execute,pstore,pload
from optimize_cycle60 import fixture as thread_fixture,typed
from optimize_cycle61 import typed_fixture,mixed_fixture

def convert(document):
    result=copy.deepcopy(document)
    def visit(x):
        if isinstance(x,list):
            for value in x:visit(value)
        if isinstance(x,dict):
            if 'op' in x:x['op']={'tlsaddr':'tlsgdaddr','tlsload':'tlsgdload','tlsstore':'tlsgdstore'}.get(x['op'],x['op'])
            for value in x.values():visit(value)
    visit(result)
    return result

def modes():
    host=wide.host_state();result=[None]
    if host.avx:result.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:result.append(host)
    return result

def gnu(root):
    (root/'macro.s').write_text(''' .text
.globl object63
.type object63,@function
object63:
.byte 0x66
leaq local63@TLSGD(%rip),%rdi
.byte 0x66,0x66,0x48
call __tls_get_addr@PLT
ret
.size object63,.-object63
''')
    run(['as','--64','-o','macro.o','macro.s'],root)
    run(['objcopy','-O','binary','-j','.text','macro.o','macro.bin'],root)
    refs=[(4,'local63',19),(12,sl.TLS_RESOLVER)]
    code=sl.TLS_GD_BYTES+b'\xc3'
    obj=fp.canonical_object('object63',code,refs)
    (root/'canonical.o').write_bytes(obj)
    assert (root/'macro.bin').read_bytes()==code
    for name in ('macro.o','canonical.o'):
        rel=run(['readelf','-rW',name],root)
        assert any('R_X86_64_TLSGD' in row and 'local63 - 4' in row for row in rel.splitlines())
        assert any('R_X86_64_PLT32' in row and '__tls_get_addr - 4' in row for row in rel.splitlines())
        sym=run(['readelf','-sW',name],root)
        assert any('TLS' in row and 'local63' in row for row in sym.splitlines())
    return 7

def mixed_models():
    return doc([fun('main',[],'i64',[
      dict(op='tlsgdaddr',target='local'),dict(op='tlsieaddr',target='local'),dict(op='tlsaddr',target='local'),
      dict(op='ptoword',arg=v(0)),dict(op='ptoword',arg=v(1)),dict(op='ptoword',arg=v(2)),
      dict(op='icmp',type='i64',pred='eq',left=v(3),right=v(4)),dict(op='icmp',type='i64',pred='eq',left=v(4),right=v(5)),
      dict(op='iadd',type='i64',left=v(6),right=v(7)),bits(70),dict(op='iadd',type='i64',left=v(8),right=v(9))],v(10))],
      [typed('local','i64',dict(bits=17))])

def inspect(original,layout,image):
    placements={name:at for name,at in layout.placements}
    checks=0
    for obj in original:
        pairs=sl.gd_pairs(obj.text,obj.references)
        for start,name in pairs:
            field=sl.PAGE+placements[obj.name]+start
            assert image[field:field+12]==sl.reference_prefix(23)
            offset=int.from_bytes(image[field+12:field+16],'little',signed=True)
            at=next(off for item,off in layout.template.placements if item.name==name)
            assert layout.image.tp+offset==layout.image.block_address+at
            assert (placements[obj.name]+start+12,name,23) in layout.tls_patches
            checks+=1
    return checks

def closed(root):
    images=checks=macros=0
    for route,obs,allocated in itertools.product((fp,cfg),modes(),(False,True)):
        original,n=typed_fixture(route is cfg)
        docs=[(convert(original),n),
              (convert(mixed_fixture(4097,4096,13,8193,9)),0),
              (convert(mixed_fixture(1048577,4096,0,8193,0)),0),
              (mixed_models(),2)]
        for d,t in docs:
            objs,ct,_=route.compile_objects(d,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            codes,data=gl.split_objects(objs)
            image,l=route.compile_executable(d,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            execute(root,image,72);images+=1;checks+=t
            macros+=inspect(codes,l,image)
            gl.verify_global_executable(codes,data,'main',ct,image)
    return dict(configurations=4*len(modes()),closed_images=images,typed_checks=checks,relaxed_macros=macros)

def hosted(root):
    runs=0
    for route,mode,alloc in itertools.product((fp,cfg),modes(),(False,True)):
        d,source=thread_fixture(route is cfg)
        objs,_,_=route.compile_objects(convert(d),packed_enabled=True,observation=mode,allocate_vectors=alloc)
        paths=[]
        for i,raw in enumerate(objs):
            path=root/f'thread{i}.o';path.write_bytes(raw);paths.append(path.name)
        (root/'host.c').write_text(source)
        base=['cc','-Wl,-z,text,-z,now,-z,noexecstack']
        run(base+['-shared','-o','libthread63.so',*paths],root)
        rel=run(['readelf','-rW','libthread63.so'],root)
        assert 'R_X86_64_DTPMOD64' in rel and 'R_X86_64_DTPOFF64' in rel
        assert any('JUMP_SLOT' in row and '__tls_get_addr' in row for row in rel.splitlines())
        dyn=run(['readelf','-dW','libthread63.so'],root)
        assert 'TEXTREL' not in dyn and 'STATIC_TLS' not in dyn
        run(base+['-fPIE','-pie','-pthread','-rdynamic','host.c','-L.','-lthread63','-Wl,-rpath,$ORIGIN','-o','host'],root)
        run(['./host'],root);runs+=1
        run(base+['-fPIE','-pie','-pthread','host.c',*paths,'-o','pie'],root)
        run(['./pie'],root);runs+=1
    return runs

def late_load(root):
    # This DSO is first loaded after worker threads exist. No initial-exec
    # access or startup-loaded dependency can accidentally satisfy the test.
    # A large TLS symbol also exceeds typical static TLS surplus capacity.
    fs=[fun('address63',[],'ptr',[dict(op='tlsgdaddr',target='thread63')],v(0)),
        fun('read63',[],'i64',[dict(op='tlsgdload',target='thread63',type='i64')],v(0)),
        fun('write63',['i64'],'ptr',[dict(op='tlsgdstore',target='thread63',type='i64',value=p(0))],v(0)),
        fun('blob63',[],'ptr',[dict(op='tlsgdaddr',target='big63')],v(0)),
        fun('vector63',['ptr','ptr'],'ptr',[pload('v4i64',p(0)),dict(op='tlsgdaddr',target='big63'),
            pstore('v4i64',p(1),v(0))],v(2))]
    d=doc(fs,[typed('thread63','i64',dict(bits=17)),
         dict(name='big63',size=1048576,alignment=4096,writable=True,tls=True,init=dict(zero=True))])
    (root/'late.c').write_text('''#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static pthread_barrier_t sync63;
static void *(*addr[2])(void),*(*put[2])(uint64_t),*(*blob[2])(void),*(*vec[2])(void*,void*);
static uint64_t (*get[2])(void);
static void *handles[2];
static void check(int ok){if(!ok)abort();}
static void barrier(void){int r=pthread_barrier_wait(&sync63);check(!r||r==PTHREAD_BARRIER_SERIAL_THREAD);}
static void *worker(void *opaque){
 uintptr_t id=(uintptr_t)opaque;
 barrier(); /* threads already exist before dlopen */
 barrier(); /* pointers published by main */
 for(int m=0;m<2;m++){
  unsigned char *b=blob[m](); check(b && ((uintptr_t)b%4096)==0 && b[1048575]==0);
  check(get[m]()==17);check(put[m](id+100*m)==addr[m]());b[1048575]=(unsigned char)(id+10*m);
  unsigned char src[32],dst[32];
  for(int i=0;i<32;i++)src[i]=(unsigned char)(i*11+id);memset(dst,0,32);
  check(vec[m](src,dst)==dst && !memcmp(src,dst,32));
 }
 barrier();
 for(int m=0;m<2;m++){check(get[m]()==id+100*m);check(((unsigned char*)blob[m]())[1048575]==id+10*m);}
 check(addr[0]()!=addr[1]());
 return 0;
}
int main(void){
 pthread_t ids[4];check(!pthread_barrier_init(&sync63,0,5));
 for(uintptr_t k=1;k<=4;k++)check(!pthread_create(&ids[k-1],0,worker,(void*)k));
 barrier();
 handles[0]=dlopen("./late0.so",RTLD_NOW|RTLD_LOCAL);handles[1]=dlopen("./late1.so",RTLD_NOW|RTLD_LOCAL);
 for(int m=0;m<2;m++){
  check(handles[m]!=0);addr[m]=dlsym(handles[m],"address63");get[m]=dlsym(handles[m],"read63");
  put[m]=dlsym(handles[m],"write63");blob[m]=dlsym(handles[m],"blob63");vec[m]=dlsym(handles[m],"vector63");
  check(addr[m]&&get[m]&&put[m]&&blob[m]&&vec[m]);
 }
 barrier();barrier();
 for(int k=0;k<4;k++)check(!pthread_join(ids[k],0));
 for(int m=0;m<2;m++){check(get[m]()==17 && ((unsigned char*)blob[m]())[1048575]==0);check(!dlclose(handles[m]));}
 return 0;
}''')
    run(['cc','-O2','-pthread','late.c','-ldl','-o','late'],root)
    # Force actual caller-saved XMM destruction in the second module.
    # This wrapper must call the real resolver with the descriptor intact,
    # preserve RAX (the TLS pointer), and keep SysV stack alignment.
    (root/'clobber.s').write_text(''' .text
.globl __wrap___tls_get_addr
.type __wrap___tls_get_addr,@function
__wrap___tls_get_addr:
push %rbp
mov %rsp,%rbp
call __real___tls_get_addr@PLT
pxor %xmm0,%xmm0
pxor %xmm1,%xmm1
pxor %xmm2,%xmm2
pxor %xmm3,%xmm3
pxor %xmm4,%xmm4
pxor %xmm5,%xmm5
pxor %xmm15,%xmm15
leave
ret
.size __wrap___tls_get_addr,.-__wrap___tls_get_addr
.section .note.GNU-stack,"",@progbits
''')
    run(['as','--64','-o','clobber.o','clobber.s'],root)
    runs=0
    for route,obs,allocated in itertools.product((fp,cfg),modes(),(False,True)):
        objs,_,_=route.compile_objects(d,packed_enabled=True,observation=obs,allocate_vectors=allocated)
        paths=[]
        for i,raw in enumerate(objs):
            path=root/f'late{i}.o';path.write_bytes(raw);paths.append(path.name)
        for n in range(2):
            wrap=['clobber.o','-Wl,--wrap=__tls_get_addr'] if n else []
            run(['cc','-shared','-Wl,-z,text,-z,now,-z,noexecstack',*paths,*wrap,'-o',f'late{n}.so'],root)
            if n:
                rel=run(['readelf','-rW',f'late{n}.so'],root)
                assert any('JUMP_SLOT' in row and '__wrap___tls_get_addr' in row for row in rel.splitlines())
            dyn=run(['readelf','-dW',f'late{n}.so'],root)
            assert 'STATIC_TLS' not in dyn and 'TEXTREL' not in dyn
        run(['./late'],root);runs+=1
    return runs

def preemption(root):
    d=doc([fun('read63',[],'i64',[dict(op='tlsgdload',target='preempt63',type='i64')],v(0)),
           fun('write63',['i64'],'ptr',[dict(op='tlsgdstore',target='preempt63',type='i64',value=p(0))],v(0))],
           [typed('preempt63','i64',dict(bits=3))])
    (root/'override.c').write_text('''#include <stdint.h>
_Thread_local uint64_t preempt63=75;
extern uint64_t read63(void);
extern void *write63(uint64_t);
int main(void){return !(read63()==75 && write63(79)==&preempt63 && preempt63==79);}
''')
    for route in (fp,cfg):
        objs,_,_=route.compile_objects(d);paths=[]
        for i,raw in enumerate(objs):
            path=root/f'preempt{i}.o';path.write_bytes(raw);paths.append(path.name)
        run(['cc','-shared','-Wl,-z,text,-z,now,-z,noexecstack',*paths,'-o','libpreempt63.so'],root)
        rel=run(['readelf','-rW','libpreempt63.so'],root)
        assert any('DTPOFF64' in row and 'preempt63' in row for row in rel.splitlines())
        run(['cc','-fPIE','-pie','-rdynamic','override.c','-L.','-lpreempt63','-Wl,-rpath,$ORIGIN','-o','override'],root)
        run(['./override'],root)
    return 2

def negatives():
    count=0
    def bad(f):
        nonlocal count
        reject(f);count+=1
    text=sl.TLS_GD_BYTES+b'\xc3';refs=[(4,'local',19),(12,sl.TLS_RESOLVER)]
    obj=fp.canonical_object('main',text,refs)
    shoff=sl.EH.unpack_from(obj)[6];rela=sl.SH.unpack_from(obj,shoff+128)[4]
    sym=sl.SH.unpack_from(obj,shoff+192)[4]
    from dataclasses import replace
    source=sl.parse_object(obj)
    normalized=sl.Object('main',sl.reference_prefix(23)+bytes(4)+b'\xc3',((12,'local',23),))
    assert relax.replayed(source,normalized)
    for index in range(len(normalized.text)):
        damaged=bytearray(normalized.text);damaged[index]^=1
        assert not relax.replayed(source,replace(normalized,text=bytes(damaged)));count+=1
    assert not relax.replayed(source,replace(normalized,references=((12,'other',23),)));count+=1
    for offset in range(64,80):
        corrupt=bytearray(obj);corrupt[offset]^=1
        bad(lambda:sl.parse_object(bytes(corrupt)))
    for offset in (rela,rela+8,rela+12,rela+16,rela+24,rela+32,rela+36,rela+40,sym+72+4,sym+96+4):
        corrupt=bytearray(obj);corrupt[offset]^=1
        bad(lambda:sl.parse_object(bytes(corrupt)))
    for wrong in (refs[:1],refs[1:],refs[::-1],[(4,'local',19),(12,'other')],
                  [(4,'local',19),(11,sl.TLS_RESOLVER)], refs+[(12,sl.TLS_RESOLVER)],
                  [(4,sl.TLS_RESOLVER,19),(12,sl.TLS_RESOLVER)]):
        bad(lambda:fp.canonical_object('main',text,wrong))
    bad(lambda:fp.canonical_object(sl.TLS_RESOLVER,text,refs))
    bad(lambda:fp.canonical_object('main',b'\xe8'+bytes(4)+b'\xc3',[(1,sl.TLS_RESOLVER)]))
    ct=sl.read_contracts({'main':fp.object_contract(0,{},refs)})
    local=gd.data_object('local',True,8,bytes(8),tls=True)
    normal=gd.data_object('local',True,8,bytes(8))
    collision=gd.data_object(sl.TLS_RESOLVER,False,8,bytes(8))
    bad(lambda:gl.link_global_objects([obj,normal],'main',ct))
    bad(lambda:gl.link_global_objects([obj],'main',ct))
    bad(lambda:gl.link_global_objects([obj,local,collision],'main',ct))
    bad(lambda:sl.link_objects([obj],'main',ct))
    for manifest in ({'arity':0,'calls':{}},{'arity':0,'calls':{},'tls_gd':['other']},
                     {'arity':0,'calls':{},'tls_gd':['local'],'tls':['local']}):
        bad(lambda:gl.link_global_objects([obj,local],'main',sl.read_contracts({'main':manifest})))
    for manifest in ({'arity':0,'calls':{sl.TLS_RESOLVER:1},'tls_gd':['local']},
                     {'arity':0,'calls':{},'tls_gd':['local','local']},
                     {'arity':0,'calls':{},'tls_gd':['local'],'got':['local']}):
        bad(lambda:sl.read_contracts({'main':manifest}))
    codes,data=gl.split_objects([obj,local]);image,layout=gl.link_global_objects([obj,local],'main',ct)
    for off in range(sl.PAGE+layout.placements[0][1],sl.PAGE+layout.placements[0][1]+16):
        damaged=bytearray(image);damaged[off]^=1
        bad(lambda:gl.verify_global_executable(codes,data,'main',ct,bytes(damaged)))
    for route in (fp,cfg):
        wrong=doc([fun('main',[],'i64',[dict(op='tlsgdload',target='ordinary',type='i64')],v(0))],[var('ordinary','i64',True,dict(bits=0))])
        bad(lambda:route.compile_objects(wrong))
        wrong=doc([fun('main',[],'i64',[dict(op='tlsgdload',target='local',type='i64')],v(0)),
             fun(sl.TLS_RESOLVER,[],'i64',[bits(1)],v(0))],[typed('local','i64',dict(bits=2))])
        bad(lambda:route.compile_objects(wrong))
    return count

def barrier_check():
    # A value live across GD cannot reside in the caller-saved bank,
    # even if a particular libc resolver fast path happens to preserve it.
    steps=((bits(1,'v4i64'),'v4i64'),(dict(op='tlsgdaddr',target='local'),'ptr'),
           (dict(op='copy',arg=v(0)),'v4i64'))
    ranges=va.intervals(steps,('v4i64','ptr','v4i64'),v(2))
    assert next(i for i in ranges if i.local==0).reason=='call-live'
    assert 0 not in va.allocate(steps,('v4i64','ptr','v4i64'),v(2))
    return 2

def cli(root):
    d=mixed_models();(root/'source63.json').write_text(json.dumps(d));driver=Path(fp.__file__).parent
    run([sys.executable,str(driver/'scalar.py'),'source63.json','-o','source63','--map'],root)
    assert subprocess.run([str(root/'source63')]).returncode==72
    objs,ct,_=fp.compile_objects(d);paths=[]
    for i,raw in enumerate(objs):
        path=root/f'cli{i}.o';path.write_bytes(raw);paths.append(path.name)
    manifest={name:dict(arity=c.arity,calls=c.calls,addresses=list(c.addresses),tls=list(c.tls),
                       got=list(c.got),tls_ie=list(c.tls_ie),tls_gd=list(c.tls_gd)) for name,c in ct.items()}
    (root/'manifest63.json').write_text(json.dumps(manifest))
    run([sys.executable,str(driver/'link.py'),*paths,'--abi-manifest','manifest63.json','-o','linked63','--map'],root)
    assert subprocess.run([str(root/'linked63')]).returncode==72
    return 2

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle63-') as name:
        root=Path(name);metrics=closed(root);metrics['gnu_checks']=gnu(root);metrics['hosted_runs']=hosted(root)
        metrics['late_load_runs']=late_load(root);metrics['preemption_runs']=preemption(root);metrics['cli_runs']=cli(root)
    metrics['negative_checks']=negatives();metrics['barrier_checks']=barrier_check()
    print(json.dumps(metrics,sort_keys=True))
