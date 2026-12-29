#!/usr/bin/env python3
"""Independent GNU ELF / pthread oracle for AMD64 local-exec TLS."""
from pathlib import Path
import copy,itertools,json,sys,tempfile,random,dataclasses
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import GlobalData as gd
import WideVector as wide
import TLSLayout as tls
from optimize_cycle55 import p,v,fun,var,pload,pstore,bits,doc,reject,run
from optimize_cycle59 import mutate,offset,byte_load,byte_store

def address(name):return dict(op='tlsaddr',target=name)
def load(name,t):return dict(op='tlsload',target=name,type=t)
def store(name,t,value):return dict(op='tlsstore',target=name,type=t,value=value)
def typed(name,t,init):return dict(name=name,type=t,writable=True,tls=True,init=init)
def raw(name,size,alignment,init):return dict(name=name,size=size,alignment=alignment,writable=True,tls=True,init=init)

def fixture(is_cfg):
    functions=[];globals_=[];decls=[];initial=[];checks=[]
    for i,t in enumerate(fp.TYPES):
        name='thread_'+t;width=fp.WIDTHS[t]
        init=0 if t=='ptr' else int.from_bytes(bytes((n*13+i+1)%256 for n in range(width)),'little')
        globals_.append(typed(name,t,dict(bits=init) if i%2 else dict(zero=True)))
        functions.extend([fun('address_'+t,[],'ptr',[address(name)],v(0)),
           fun('get_'+t,['ptr'],'ptr',[load(name,t),pstore(t,p(0),v(0))],v(1)),
           fun('set_'+t,['ptr'],'ptr',[pload(t,p(0)),store(name,t,v(0))],v(1))])
        decls.append(f'extern _Thread_local unsigned char {name}[{width}];extern void *address_{t}(void),*get_{t}(void*),*set_{t}(void*);')
        expected=','.join(str(x) for x in (init if i%2 else 0).to_bytes(width,'little'))
        initial.append(f'check(address_{t}()=={name} && ((uintptr_t){name}%{width})==0,"address {t}");'
                       f'check(!memcmp({name},(unsigned char[]){{{expected}}},{width}),"template {t}");')
        checks.append(f'''{{ unsigned char src[40], dst[40];
for(int k=0;k<40;k++)src[k]=(unsigned char)(id*41+j*7+k*17);
{'void *ptr=zero_tls+id;memcpy(src+1,&ptr,8);' if t=='ptr' else ''}
memset(dst,0x7d,40);
check(set_{t}(src+1)=={name},"store address {t}");
check(!memcmp(src+1,{name},{width}),"C reads generated write {t}");
barrier();
check(!memcmp(src+1,{name},{width}),"thread independence {t}");
check(get_{t}(dst+1)==dst+1 && !memcmp(src+1,dst+1,{width}) && dst[0]==0x7d && dst[{width}+1]==0x7d,"exact generated read {t}");
memcpy({name},src+1,{width}); }}''')
    globals_ += [raw('zero_tls',8193,4096,dict(zero=True)),raw('image_tls',9,64,dict(bytes=list(range(1,10))))]
    decls += ['extern _Thread_local unsigned char zero_tls[8193],image_tls[9];',
              '_Thread_local uint64_t foreign_tls=117;',
              'extern void *zero_address(void),*image_address(void),*write_byte(uint64_t,uint64_t),*foreign_address(void);',
              'extern uint64_t foreign_read(void),read_byte(uint64_t);']
    functions += [fun('zero_address',[],'ptr',[address('zero_tls')],v(0)),
        fun('image_address',[],'ptr',[address('image_tls')],v(0)),
        fun('write_byte',['i64','i64'],'ptr',[address('zero_tls'),offset(v(0),p(0)),byte_store(v(1),p(1))],v(2)),
        fun('read_byte',['i64'],'i64',[address('zero_tls'),offset(v(0),p(0)),byte_load(v(1))],v(2)),
        fun('foreign_address',[],'ptr',[address('foreign_tls')],v(0)),
        fun('foreign_read',[],'i64',[load('foreign_tls','i64')],v(0))]
    initial += ['check(zero_address()==zero_tls && ((uintptr_t)zero_tls%4096)==0,"tbss alignment");',
        'check(image_address()==image_tls && ((uintptr_t)image_tls%64)==0 && !memcmp(image_tls,(unsigned char[]){1,2,3,4,5,6,7,8,9},9),"tdata image");',
        'for(int k=0;k<8193;k++)check(zero_tls[k]==0,"tbss zero");',
        'check(foreign_address()==&foreign_tls && foreign_read()==117,"foreign TLS");']
    checks += ['check(write_byte(8192,id)==zero_tls+8192,"raw store");',
               'foreign_tls=id*1000+j;barrier();',
               'check(read_byte(8192)==id && foreign_read()==id*1000+j,"raw/external isolation");']
    if is_cfg:
        functions.append(dict(name='phi_tls',params=['i64'],result='i64',cells=[],blocks=[
            dict(params=[],body=[address('zero_tls')],term=dict(op='jump',edge=dict(target=1,args=[v(0)]))),
            dict(params=['ptr'],body=[offset(p(1),p(0)),byte_load(v(0))],term=dict(op='return',arg=v(1)))]))
        decls.append('extern uint64_t phi_tls(uint64_t);')
        checks.append('check(phi_tls(8192)==id,"TLS address across CFG edge");')
    source='''#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
static void check(int ok,const char *label){if(!ok){fprintf(stderr,"%s\\n",label);abort();}}
static pthread_barrier_t sync_point;
static void barrier(void){int r=pthread_barrier_wait(&sync_point);check(r==0||r==PTHREAD_BARRIER_SERIAL_THREAD,"barrier");}
'''+ '\n'.join(decls)+'''
static void *worker(void *arg) {
uintptr_t id=(uintptr_t)arg;
'''+ '\n'.join(initial)+'''
barrier();
for(unsigned j=0;j<64;j++){
'''+ '\n'.join(checks)+'''
barrier();
}
return 0;
}
int main(void){
pthread_t threads[4];
check(!pthread_barrier_init(&sync_point,0,4),"barrier init");
for(uintptr_t k=1;k<=4;k++) check(!pthread_create(&threads[k-1],0,worker,(void*)k),"pthread create");
for(int k=0;k<4;k++)check(!pthread_join(threads[k],0),"pthread join");
check(!pthread_barrier_destroy(&sync_point),"barrier destroy");
check(foreign_tls==117 && zero_tls[8192]==0 && image_tls[8]==9,"untouched main thread");
return 0;
}
'''
    return doc(functions,globals_,[dict(name='foreign_tls',type='i64',writable=True,tls=True)]),source

def section(raw,i):
    return sl.SH.unpack_from(raw,sl.EH.unpack_from(raw)[6]+64*i)

def gnu(root):
    (root/'gnu.s').write_text('''.text
.globl address60
.type address60,@function
address60:
movq %fs:0,%rax
leaq initialized60@tpoff(%rax),%rax
ret
.size address60,.-address60
.section .tdata,"awT",@progbits
.balign 8
.globl initialized60
.type initialized60,@tls_object
initialized60: .quad 17
.size initialized60,8
.section .tbss,"awT",@nobits
.balign 4096
.globl zero60
.type zero60,@tls_object
zero60: .zero 1048577
.size zero60,1048577
''')
    run(['as','--64','-o','gnu.o','gnu.s'],root)
    run(['objcopy','-O','binary','-j','.text','gnu.o','gnu.bin'],root)
    code=fp.canonical_object('address60',sl.reference_prefix(23)+bytes(4)+b'\xc3',[(12,'initialized60',23)])
    data=gd.data_object('initialized60',True,8,(17).to_bytes(8,'little'),tls=True)
    zero=gd.data_object('zero60',True,4096,b'',zero_size=1048577,tls=True)
    for name,obj in [('code.o',code),('data.o',data),('zero.o',zero)]:(root/name).write_bytes(obj)
    assert sl.parse_object(code).text==(root/'gnu.bin').read_bytes()
    assert section(zero,1)[1:3]==(8,1027) and section(zero,1)[5]==1048577 and len(zero)<8192
    assert section(data,1)[1:3]==(1,1027)
    for name in ('gnu.o','code.o'):
        assert 'R_X86_64_TPOFF32' in run(['readelf','-rW',name],root)
        assert 'TLS' in run(['readelf','-sW',name],root)
    run(['ld','-r','-o','combined.o','code.o','data.o','zero.o'],root)
    assert '.tdata' in run(['readelf','-SW','combined.o'],root) and '.tbss' in run(['readelf','-SW','combined.o'],root)
    providers=[gd.parse_data_object(zero),gd.parse_data_object(data)]
    layout=tls.plan(providers)
    assert layout.content==(17).to_bytes(8,'little') and layout.alignment==4096
    assert layout.memory==4096+1048577 and layout.block_size==sl.align(layout.memory,4096)
    patched=tls.patch(layout,(12,'initialized60',23),sl.parse_object(code).text)
    expected=int.from_bytes(patched[12:16],'little',signed=True)
    (root/'gnucheck.c').write_text(f"""
#include <stdint.h>
extern _Thread_local uint64_t initialized60;
extern _Thread_local unsigned char zero60[1048577];
extern void *address60(void);
int main(void){{
uintptr_t tp=(uintptr_t)__builtin_thread_pointer();
return address60()!=&initialized60 ||
    (intptr_t)((uintptr_t)&initialized60-tp)!={expected} ||
    (intptr_t)((uintptr_t)zero60-tp)!={tls.offset(layout,'zero60')} ||
    initialized60!=17 || zero60[1048576]!=0;
}}
""")
    run(['cc','-O2','-fno-pie','-ftls-model=local-exec','-no-pie','-Wl,-z,noexecstack','gnucheck.c','code.o','data.o','zero.o','-o','gnucheck'],root)
    run([str(root/'gnucheck')],root)
    return 10

def randomized():
    rng=random.Random(6001);count=0
    for _ in range(256):
        objects=[]
        for i in range(rng.randint(1,20)):
            size=rng.randint(1,4097);alignment=rng.choice(gd.ALIGNMENTS);zero=rng.choice((True,False))
            objects.append(gd.DataObject('tls'+str(i),True,alignment,b'' if zero else rng.randbytes(size),(),size if zero else 0,True))
        layout=tls.plan(objects)
        assert tls.audit(objects,layout)
        for obj,logical in layout.placements:
            ref=(12,obj.name,23);code=sl.reference_prefix(23)+bytes(4)+b'\xc3'
            patched=tls.patch(layout,ref,code)
            assert tls.check(layout,ref,patched) and patched[:12]==code[:12] and patched[16:]==code[16:]
            assert tls.offset(layout,obj.name)==logical-layout.block_size
            assert not tls.check(layout,ref,mutate(patched,12,0,4))
            count+=1
        assert not tls.audit(objects,dataclasses.replace(layout,block_size=layout.block_size+1))
        assert not tls.audit(objects,dataclasses.replace(layout,content=layout.content+b'\0'))
        obj,at=layout.placements[0]
        assert not tls.audit(objects,dataclasses.replace(layout,placements=((obj,at+1),)+layout.placements[1:]))
        count+=3
    return count

def negatives():
    count=0
    base=doc([fun('main',[],'i64',[load('tls','i64')],v(0))],[typed('tls','i64',dict(bits=5))])
    for route in (fp,cfg):
        for change in (
            lambda d:d['globals'][0].update(tls=False),
            lambda d:d['globals'][0].update(writable=False),
            lambda d:d['globals'][0].update(tls=1),
            lambda d:d['globals'][0].update(type='f64'),
            lambda d:d['globals'][0].update(init={'data':'tls','offset':0}),
            lambda d:d['functions'][0]['body'][0].update(op='gload'),
            lambda d:d['functions'][0]['body'][0].update(target='missing'),
            lambda d:d['globals'].append(var('bad','ptr',True,dict(data='tls',offset=0))),
            lambda d:d['globals'].append(raw('bad',8,8,dict(bytes=[0]*8,relocations=[dict(at=0,function='main')]))),
            lambda d:d['globals'].append(raw('bad',0,8,dict(zero=True))),
            lambda d:d['globals'].append(raw('bad',8,3,dict(zero=True)))):
            d=copy.deepcopy(base);change(d);reject(lambda:route.compile_objects(d,packed_enabled=True));count+=1
        from GlobalLink import split_objects,prepare
        raw_objects,contracts,_=route.compile_objects(base,packed_enabled=True)
        codes,providers=split_objects(raw_objects)
        reject(lambda:prepare(codes,providers,'main',contracts));count+=1
        external=doc(base['functions'],[],[dict(name='tls',type='i64',writable=True,tls=True)])
        reject(lambda:route.compile_executable(external,packed_enabled=True));count+=1
    code=fp.canonical_object('f',sl.reference_prefix(23)+bytes(4)+b'\xc3',[(12,'x',23)])
    text,rela,sym=map(lambda i:section(code,i)[4],(1,2,3))
    for at,value,width in [(text,0x65,1),(text+8,1,1),(text+12,1,1),(rela,11,8),
        (rela+8,2,4),(rela+16,4,8),(sym+3*24+4,16,1),(rela+12,2,4)]:
        reject(lambda:sl.parse_object(mutate(code,at,value,width)));count+=1
    mixed=sl.reference_prefix(23)+bytes(4)+sl.reference_prefix(2)+bytes(4)
    reject(lambda:fp.canonical_object('f',mixed,[(12,'x',23),(19,'x',2)]));count+=1
    reject(lambda:fp.canonical_object('f',sl.reference_prefix(23)+bytes(4),[(12,'f',23)]));count+=1
    for bytecode in (gd.data_object('x',True,8,bytes(8),tls=True),gd.data_object('x',True,8,b'',zero_size=4096,tls=True)):
        sh=sl.EH.unpack_from(bytecode)[6];sym=section(bytecode,3)[4]
        for at,value,width in [(sh+72,3,8),(sym+48+4,17,1),(sh+112,3,8)]:
            reject(lambda:gd.parse_data_object(mutate(bytecode,at,value,width)));count+=1
    reject(lambda:gd.data_object('x',True,8,bytes(8),[(0,'other',0)],tls=True));count+=1
    return count

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    count=objects_count=checks=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        document,source=fixture(route is cfg)
        objects,contracts,_=route.compile_objects(document,True,True,obs,allocated)
        paths=[]
        for i,obj in enumerate(objects):
            path=root/f'case{i}.o';path.write_bytes(obj);paths.append(path.name)
            if section(obj,1)[2]==6:
                parsed=sl.parse_object(obj)
                assert set(contracts[parsed.name].tls)=={n for _,n,k in map(sl.reference_parts,parsed.references) if k==23}
            else:assert gd.parse_data_object(obj).tls
        (root/'host.c').write_text(source)
        run(['cc','-O2','-pthread','-no-pie','-Wl,-z,noexecstack','host.c',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        assert 'TLS' in run(['readelf','-lW','host'],root)
        count+=1;objects_count+=len(objects)
        checks+=4*64*(4*len(fp.TYPES)+3+int(route is cfg))
    return dict(campaigns=count,thread_runs=count*4,oracle_comparisons=checks,objects=objects_count)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle60-') as name:
        root=Path(name);metrics=campaigns(root);metrics['independent_gnu_checks']=gnu(root)
    metrics['negative_checks']=negatives()
    metrics['template_placement_and_patch_checks']=randomized()
    print(json.dumps(metrics,sort_keys=True))
