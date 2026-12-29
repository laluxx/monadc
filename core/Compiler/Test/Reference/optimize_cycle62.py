#!/usr/bin/env python3
"""Independent GNU assembler, PIE/DSO loader, CPU and closed GOT oracles."""
from pathlib import Path
import copy,itertools,json,sys,tempfile,signal,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import StaticLink as sl
import ScalarFP as fp
import TypedCFG as cfg
import GlobalData as gd
import GlobalLink as gl
import GOT
import TLSLayout as tls
import WideVector as wide
from optimize_cycle55 import p,v,fun,var,addr,load,store,bits,doc,reject,run,execute,call,icall,fnaddr
from optimize_cycle60 import fixture as thread_fixture,typed
from optimize_cycle61 import typed_fixture,mixed_fixture

OPS={'gaddr':'gotaddr','gload':'gotload','gstore':'gotstore','fnaddr':'gotfnaddr',
     'tlsaddr':'tlsieaddr','tlsload':'tlsieload','tlsstore':'tlsiestore'}

def convert(document,ordinary=False):
    d=copy.deepcopy(document)
    def visit(x):
        if isinstance(x,list):
            for value in x:visit(value)
        if isinstance(x,dict):
            if ordinary:x.pop('tls',None)
            if 'op' in x:
                op=x['op']
                if ordinary:op={'tlsaddr':'gaddr','tlsload':'gload','tlsstore':'gstore'}.get(op,op)
                x['op']=OPS.get(op,op)
            for value in x.values():visit(value)
    visit(d)
    return d

def gnu(root):
    (root/'macro.s').write_text(''' .text
.globl object62
.type object62,@function
object62:
movq regular62@GOTPCREL(%rip),%rax
movq %fs:0,%rax
addq thread62@GOTTPOFF(%rip),%rax
ret
.size object62,.-object62
''')
    run(['as','--64','-mrelax-relocations=no','-o','macro.o','macro.s'],root)
    run(['objcopy','-O','binary','-j','.text','macro.o','macro.bin'],root)
    code=b''.join(sl.reference_prefix(k)+bytes(4) for k in (9,22))+b'\xc3'
    obj=fp.canonical_object('object62',code,[(3,'regular62',9),(19,'thread62',22)])
    (root/'canonical.o').write_bytes(obj)
    assert (root/'macro.bin').read_bytes()==code
    for name in ('macro.o','canonical.o'):
        rel=run(['readelf','-rW',name],root)
        assert 'R_X86_64_GOTPCREL' in rel and 'regular62 - 4' in rel
        assert 'R_X86_64_GOTTPOFF' in rel and 'thread62 - 4' in rel
        sym=run(['readelf','-sW',name],root)
        assert any('TLS' in line and 'thread62' in line for line in sym.splitlines())
    return 7

def inspect_slots(image,layout,codes):
    symbols={s.name:s for s in layout.symbols};requests=GOT.requests(codes)
    actual={s.name for s in layout.symbols if s.name.startswith('.__monad_got_')}
    assert actual=={GOT.cell_name(k,n) for k,n in requests}
    for kind,name in requests:
        sym=symbols[GOT.cell_name(kind,name)]
        assert sym.role=='ro' and sym.size==8 and sym.address%8==0
        at=sym.address-sl.BASE
        assert layout.plan.ro_at<=at<=layout.plan.ro_end-8
        value=int.from_bytes(image[at:at+8],'little',signed=kind==22)
        if kind==9:assert value==symbols[name].address
        else:
            local,offset=next((ob,off) for ob,off in layout.template.placements if ob.name==name)
            assert layout.image.tp+value==layout.image.block_address+offset
    for ob in codes:
        base=symbols[ob.name].address-sl.BASE
        for at,name,kind in map(sl.reference_parts,ob.references):
            if kind not in (9,22):continue
            field=base+at
            reach=sl.BASE+field+4+int.from_bytes(image[field:field+4],'little',signed=True)
            assert reach==symbols[GOT.cell_name(kind,name)].address
    return len(requests)

def function_only():
    helper=fun('helper',[],'i64',[bits(72)],v(0))
    main=fun('main',[],'i64',[dict(op='gotfnaddr',target='helper'),fnaddr('helper'),
        dict(op='ptoword',arg=v(0)),dict(op='ptoword',arg=v(1)),
        dict(op='icmp',type='i64',pred='eq',left=v(2),right=v(3)),icall('helper',v(0),[]),
        dict(op='iadd',type='i64',left=v(4),right=v(5)),bits(1),
        dict(op='isub',type='i64',left=v(6),right=v(7))],v(8))
    return doc([main,helper],[])

def closed(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    images=checks=slots=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        original,n=typed_fixture(route is cfg)
        docs=[(convert(original),n),(convert(original,True),n),
             (convert(mixed_fixture(4097,4096,13,8193,9)),0),
             (convert(mixed_fixture(1048577,4096,0,8193,0)),0),
             (function_only(),0)]
        # Permit two models for one TLS symbol in one canonical object.
        d=doc([fun('main',[],'i64',[dict(op='tlsieaddr',target='local'),
              dict(op='tlsaddr',target='local'),dict(op='ptoword',arg=v(0)),dict(op='ptoword',arg=v(1)),
              dict(op='icmp',type='i64',pred='eq',left=v(2),right=v(3)),bits(71),
              dict(op='iadd',type='i64',left=v(4),right=v(5))],v(6))],[typed('local','i64',dict(bits=17))])
        docs.append((d,1))
        for d,t in docs:
            objs,ct,_=route.compile_objects(d,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            image,l=route.compile_executable(d,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            execute(root,image,72);images+=1;checks+=t
            codes,data=gl.split_objects(objs)
            slots+=inspect_slots(image,l,codes)
            gl.verify_global_executable(codes,data,'main',ct,image)
    return dict(configurations=4*len(modes),closed_images=images,typed_checks=checks,slot_checks=slots)

def hosted(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    runs=0
    for route,mode,alloc in itertools.product((fp,cfg),modes,(False,True)):
        d,source=thread_fixture(route is cfg)
        objs,_,_=route.compile_objects(convert(d),packed_enabled=True,observation=mode,allocate_vectors=alloc)
        paths=[]
        for i,raw in enumerate(objs):
            path=root/f'thread{i}.o';path.write_bytes(raw);paths.append(path.name)
        (root/'host.c').write_text(source)
        base=['cc','-Wl,-z,text,-z,now,-z,noexecstack']
        run(base+['-shared','-o','libthread62.so',*paths],root)
        rel=run(['readelf','-rW','libthread62.so'],root)
        assert 'R_X86_64_TPOFF64' in rel
        dyn=run(['readelf','-dW','libthread62.so'],root)
        assert 'TEXTREL' not in dyn
        run(base+['-fPIE','-pie','-pthread','-rdynamic','host.c','-L.','-lthread62','-Wl,-rpath,$ORIGIN','-o','host'],root)
        run(['./host'],root);runs+=1
        run(base+['-fPIE','-pie','-pthread','host.c',*paths,'-o','pie'],root)
        run(['./pie'],root);runs+=1
    # Actual symbol preemption: the executable overrides data, function,
    # and thread-local providers defined inside the generated DSO.
    fs=[fun('replace_fn',[],'i64',[bits(1)],v(0)),
        fun('get_fn',[],'i64',[fnaddr('replace_fn'),icall('replace_fn',v(0),[])],v(1)),
        fun('get_global',[],'i64',[load('replace_data','i64')],v(0)),
        fun('set_global',['i64'],'ptr',[store('replace_data','i64',p(0))],v(0)),
        fun('get_tls',[],'i64',[dict(op='tlsload',target='replace_tls',type='i64')],v(0)),
        fun('set_tls',['i64'],'ptr',[dict(op='tlsstore',target='replace_tls',type='i64',value=p(0))],v(0))]
    d=convert(doc(fs,[var('replace_data','i64',True,dict(bits=2)),typed('replace_tls','i64',dict(bits=3))]))
    (root/'override.c').write_text('''#include <stdint.h>
uint64_t replace_fn(void){return 73;}
uint64_t replace_data=74;
_Thread_local uint64_t replace_tls=75;
extern uint64_t get_fn(void),get_global(void),get_tls(void);
extern void *set_global(uint64_t),*set_tls(uint64_t);
int main(void){
return !(get_fn()==73 && get_global()==74 && get_tls()==75 &&
set_global(77)==&replace_data && replace_data==77 &&
set_tls(79)==&replace_tls && replace_tls==79);
}''')
    for route in (fp,cfg):
        objs,_,_=route.compile_objects(d,packed_enabled=True)
        paths=[]
        for i,raw in enumerate(objs):
            path=root/f'preempt{i}.o';path.write_bytes(raw);paths.append(path.name)
        run(['cc','-shared','-Wl,-z,text,-z,now,-z,noexecstack','-o','libpreempt62.so',*paths],root)
        rel=run(['readelf','-rW','libpreempt62.so'],root)
        for name in ('replace_data','replace_fn'):assert any('GLOB_DAT' in row and name in row for row in rel.splitlines())
        assert any('TPOFF64' in row and 'replace_tls' in row for row in rel.splitlines())
        run(['cc','-fPIE','-pie','-rdynamic','override.c','-L.','-lpreempt62','-Wl,-rpath,$ORIGIN','-o','override'],root)
        run(['./override'],root);runs+=1
    return runs

def cli(root):
    d=function_only()
    (root/'source62.json').write_text(json.dumps(d))
    driver=Path(fp.__file__).parent
    run([sys.executable,str(driver/'scalar.py'),'source62.json','-o','source62','--map'],root)
    assert subprocess.run([str(root/'source62')]).returncode==72
    objs,ct,_=fp.compile_objects(d);paths=[]
    for i,raw in enumerate(objs):
        path=root/f'cli{i}.o';path.write_bytes(raw);paths.append(path.name)
    manifest={name:dict(arity=c.arity,calls=c.calls,addresses=list(c.addresses),tls=list(c.tls),
                       got=list(c.got),tls_ie=list(c.tls_ie)) for name,c in ct.items()}
    (root/'manifest62.json').write_text(json.dumps(manifest))
    run([sys.executable,str(driver/'link.py'),*paths,'--abi-manifest','manifest62.json','-o','linked62','--map'],root)
    assert subprocess.run([str(root/'linked62')]).returncode==72
    return 2

def permissions(root):
    # The raw ET_REL boundary trusts code bytes. Deliberately address the
    # private cell by VA to verify actual hardware/loader enforcement.
    for kind in (9,22):
        prefix=sl.reference_prefix(kind);ref=(len(prefix),'target',kind)
        provider=gd.data_object('target',True,8,bytes(8),tls=kind==22)
        ct=sl.read_contracts({'main':fp.object_contract(0,{},[ref])})
        def code(address,tail):
            return fp.canonical_object('main',prefix+bytes(4)+b'\x48\xb8'+address.to_bytes(8,'little')+tail,[ref])
        for tail in (bytes.fromhex('c60001 31c0 c3'),bytes.fromhex('ffe0')):
            _,layout=gl.link_global_objects([code(0,tail),provider],'main',ct)
            address=next(s.address for s in layout.symbols if s.name==GOT.cell_name(kind,'target'))
            image,_=gl.link_global_objects([code(address,tail),provider],'main',ct)
            execute(root,image,-signal.SIGSEGV)
    return 4

def negatives():
    count=0
    def bad(f):
        nonlocal count
        reject(f);count+=1
    for kind in (9,22):
        prefix=sl.reference_prefix(kind);at=len(prefix);ref=(at,'target',kind)
        obj=fp.canonical_object('main',prefix+bytes(4)+b'\xc3',[ref])
        shoff=sl.EH.unpack_from(obj)[6];rela=sl.SH.unpack_from(obj,shoff+128)[4]
        sym=sl.SH.unpack_from(obj,shoff+192)[4]
        for offset in (64,64+at-1,64+at,rela+8,rela+16,sym+72+4):
            changed=bytearray(obj);changed[offset]^=1
            bad(lambda:sl.parse_object(bytes(changed)))
        bad(lambda:fp.canonical_object('main',prefix+bytes(4)+b'\xc3',[(at,'main',22)])) if kind==22 else None
        bad(lambda:fp.canonical_object('main',prefix+bytes(4)+sl.reference_prefix(2)+bytes(4)+b'\xc3',
              [ref,(at+7,'target',2)])) if kind==22 else None
        ct=sl.read_contracts({'main':fp.object_contract(0,{},[ref])})
        local=gd.data_object('target',True,8,bytes(8),tls=True)
        normal=gd.data_object('target',True,8,bytes(8))
        right=normal if kind==9 else local
        wrong=local if kind==9 else normal
        bad(lambda:gl.link_global_objects([obj,wrong],'main',ct))
        bad(lambda:gl.link_global_objects([obj],'main',ct))
        bad(lambda:sl.link_objects([obj],'main',ct))
        collision=gd.data_object(GOT.cell_name(kind,'target'),False,8,bytes(8))
        bad(lambda:gl.link_global_objects([obj,right,collision],'main',ct))
        alias=gd.data_object('alias',False,8,bytes(8),[(0,GOT.cell_name(kind,'target'),0)])
        bad(lambda:gl.link_global_objects([obj,right,alias],'main',ct))
        # A regular direct code relocation must not discover the private
        # slot created for an unrelated GOT reference.
        bogus_ref=(at+7,GOT.cell_name(kind,'target'),2)
        bogus=fp.canonical_object('main',prefix+bytes(4)+sl.reference_prefix(2)+bytes(4)+b'\xc3',[ref,bogus_ref])
        bogus_ct=sl.read_contracts({'main':fp.object_contract(0,{},[ref,bogus_ref])})
        bad(lambda:gl.link_global_objects([bogus,right],'main',bogus_ct))
        bad(lambda:GOT.cells([sl.parse_object(obj)],{'target',*(f'n{i}' for i in range(sl.MAX_OBJECTS-1))},lambda _: -8))
        missing=sl.read_contracts({'main':{'arity':0,'calls':{}}})
        bad(lambda:gl.link_global_objects([obj,right],'main',missing))
        image,l=gl.link_global_objects([obj,right],'main',ct)
        codes,data=gl.split_objects([obj,right])
        cell=next(s for s in l.symbols if s.name==GOT.cell_name(kind,'target'))
        for offset in [cell.address-sl.BASE+i for i in range(8)]+[sl.PAGE+l.code_patches[-1][0]+i for i in range(4)]:
            changed=bytearray(image);changed[offset]^=1
            bad(lambda:gl.verify_global_executable(codes,data,'main',ct,bytes(changed)))
    for route in (fp,cfg):
        d=convert(doc([fun('main',[],'i64',[load('local','i64')],v(0))],[typed('local','i64',dict(bits=7))]))
        bad(lambda:route.compile_objects(d))
        source_cases=[
            doc([fun('main',[],'i64',[dict(op='tlsieload',target='ordinary',type='i64')],v(0))],[var('ordinary','i64',True,dict(bits=0))]),
            doc([fun('main',[],'ptr',[dict(op='gotfnaddr',target='ordinary')],v(0))],[var('ordinary','i64',True,dict(bits=0))]),
            doc([fun('main',[],'ptr',[bits(7),dict(op='gotstore',target='ordinary',type='i64',value=v(0))],v(1))],[var('ordinary','i64',False,dict(bits=0))]),
            doc([fun('main',[],'i64',[dict(op='gotload',target='ordinary',type='i64')],v(0))],[var('ordinary','f64',True,dict(bits=0))])]
        for invalid in source_cases:bad(lambda:route.compile_objects(invalid))
    bad(lambda:sl.read_contracts({'main':dict(arity=0,calls={},got=['same','same'])}))
    bad(lambda:sl.read_contracts({'main':dict(arity=0,calls={},got=['same'],tls_ie=['same'])}))
    return count

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle62-') as name:
        root=Path(name);metrics=closed(root);metrics['gnu_checks']=gnu(root);metrics['hosted_runs']=hosted(root);metrics['cli_runs']=cli(root);metrics['slot_permission_checks']=permissions(root)
    metrics['negative_checks']=negatives()
    print(json.dumps(metrics,sort_keys=True))
