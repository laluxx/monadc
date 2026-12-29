#!/usr/bin/env python3
"""Independent Linux CPU/loader, GNU metadata and seccomp TLS startup oracle."""
from pathlib import Path
import copy,itertools,json,random,signal,struct,sys,tempfile,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import GlobalData as gd
import GlobalLink as gl
import TLSLayout as tls
import TLSLink as tl
import WideVector as wide
from optimize_cycle55 import p,v,fun,var,addr,load,store,pload,pstore,bits,doc,reject,run,execute,call,icall
from optimize_cycle59 import mutate,offset,byte_load,byte_store,raw as ordinary_raw
from optimize_cycle60 import address as taddr,load as tload,store as tstore,typed,raw as tls_raw
from optimize_cycle58 import closed as aggregate_closed

class Body:
    def __init__(self):self.body=[]
    def bind(self,x):
        self.body.append(x);return v(len(self.body)-1)
    def bits(self,n,t='i64'):return self.bind(bits(n,t))
    def bin(self,op,a,b):return self.bind(dict(op=op,type='i64',left=a,right=b))
    def word(self,arg):return self.bind(dict(op='ptoword',arg=arg))
    def check(self,got,want):
        delta=self.bin('ixor',got,want)
        # Compare whole words, not only the exit byte (Linux truncates).
        fail=self.bind(dict(op='icmp',type='i64',pred='ne',left=delta,right=self.bits(0)))
        self.error=self.bin('ior',self.error,fail)
    def byte(self,base,index):
        return self.bind(byte_load(self.bind(offset(base,self.bits(index)))))
    def finish(self,name='main'):
        ret=self.bin('iadd',self.error,self.bits(72))
        return fun(name,[],'i64',self.body,ret)

def typed_fixture(is_cfg):
    globals_=[ordinary_raw('scratch61',64,64,True,dict(zero=True))]
    functions=[];checks=0
    for i,t in enumerate(fp.TYPES):
        n=fp.WIDTHS[t];name='tls_'+t
        initial=0 if t=='ptr' or i%2==0 else int.from_bytes(bytes((i+13*k)%256 for k in range(n)),'little')
        globals_.append(typed(name,t,dict(zero=True) if i%2==0 else dict(bits=initial)))
        # Every type flows through a named TLS read then a pointer store,
        # and a literal / actual pointer through named TLS write.
        b=Body();b.error=b.bits(0);scratch=b.bind(addr('scratch61'))
        value=b.bind(tload(name,t));b.bind(pstore(t,scratch,value))
        for k,w in enumerate(initial.to_bytes(n,'little')):b.check(b.byte(scratch,k),b.bits(w));checks+=1
        updated=int.from_bytes(bytes((51+i+19*k)%256 for k in range(n)),'little')
        if t=='ptr':
            scalar=b.bind(taddr(name))
            b.bind(tstore(name,t,scalar))
            observed=b.bind(tload(name,t));b.check(b.word(observed),b.word(scalar));checks+=1
        else:
            scalar=b.bits(updated,t);b.bind(tstore(name,t,scalar))
            target=b.bind(taddr(name))
            actual=b.bind(tload(name,t));b.bind(pstore(t,scratch,actual))
            for k,w in enumerate(updated.to_bytes(n,'little')):
                b.check(b.byte(target,k),b.bits(w));b.check(b.byte(scratch,k),b.bits(w));checks+=2
        pointer=b.bind(tstore(name,t,scalar));b.check(b.word(pointer),b.word(b.bind(taddr(name))));checks+=1
        functions.append(b.finish('probe_'+t))
    b=Body();b.error=b.bits(0)
    for t in fp.TYPES:
        # Helpers return 72 plus error; nested calls clobber ordinary
        # argument registers and exercise per-thread state across functions.
        b.check(b.bind(call('probe_'+t,[])),b.bits(72));checks+=1
    if is_cfg:
        functions.append(dict(name='cfg_tls61',params=[],result='i64',cells=[],blocks=[
            dict(params=[],body=[taddr('tls_i64')],term=dict(op='jump',edge=dict(target=1,args=[v(0)]))),
            dict(params=['ptr'],body=[pload('i64',p(0))],term=dict(op='return',arg=v(0)))]))
        i=list(fp.TYPES).index('i64')
        expected=int.from_bytes(bytes((51+i+19*k)%256 for k in range(8)),'little')
        b.check(b.bind(call('cfg_tls61',[])),b.bits(expected));checks+=1
    functions.append(b.finish())
    return doc(functions,globals_),checks

def mixed_fixture(size,al,initialized,ordinary_size,ordinary_init):
    values=[tls_raw('zero61',size,al,dict(zero=True))]
    if initialized:
        values+=[tls_raw('template61',initialized,16,dict(bytes=[(k*7+113)%256 for k in range(initialized)]))]
    if ordinary_size:
        values+=[ordinary_raw('normal61',ordinary_size,4096,True,dict(zero=True)),
                 var('alias61','ptr',False,dict(data='normal61',offset=ordinary_size-1)),
                 var('callback61','ptr',False,dict(function='helper61'))]
    if ordinary_init:
        values.append(ordinary_raw('ordinary_init61',ordinary_init,32,True,dict(bytes=[0x5a]*ordinary_init)))
    b=Body();b.error=b.bits(0)
    tlsbase=b.bind(taddr('zero61'))
    mask=b.bits(al-1)
    b.check(b.bin('iand',b.word(tlsbase),mask),b.bits(0))
    b.check(b.byte(tlsbase,0),b.bits(0))
    b.check(b.byte(tlsbase,size-1),b.bits(0))
    last=b.bind(offset(tlsbase,b.bits(size-1)))
    b.bind(byte_store(last,b.bits(0xb7)))
    b.check(b.bind(byte_load(last)),b.bits(0xb7))
    fs=[fun('helper61',[],'i64',[taddr('zero61'),bits(size-1),offset(v(0),v(1)),byte_load(v(2))],v(3))]
    b.check(b.bind(call('helper61',[])),b.bits(0xb7))
    if initialized:
        t=b.bind(taddr('template61'))
        for k in (0,initialized//2,initialized-1):b.check(b.byte(t,k),b.bits((k*7+113)%256))
        b.bind(byte_store(t,b.bits(0xdd)));b.check(b.byte(t,0),b.bits(0xdd))
    if ordinary_size:
        n=b.bind(load('alias61','ptr'))
        b.check(b.bind(byte_load(n)),b.bits(0));b.bind(byte_store(n,b.bits(0x71)))
        b.check(b.byte(b.bind(addr('normal61')),ordinary_size-1),b.bits(0x71))
        cb=b.bind(load('callback61','ptr'));b.check(b.bind(icall('helper61',cb,[])),b.bits(0xb7))
    if ordinary_init:
        n=b.bind(addr('ordinary_init61'));b.check(b.byte(n,ordinary_init-1),b.bits(0x5a))
    fs.append(b.finish())
    return doc(fs,values)

def readelf_check(root,image,layout):
    (root/'elf').write_bytes(image)
    output=run(['readelf','-lW','elf'],root)
    assert ' TLS ' in output and 'GNU_STACK' in output
    assert output.count(' LOAD ')==4 and 'INTERP' not in output and 'DYNAMIC' not in output
    ph=[sl.PH.unpack_from(image,64+56*i) for i in range(6)]
    assert ph[5][0]==7 and ph[5][5:8]==(len(layout.template.content),layout.template.memory,layout.template.alignment)
    assert ph[3][2]==ph[5][2] and ph[3][3]==ph[5][3]
    assert ph[3][1]==4 and ph[3][5]==ph[3][6]==max(1,ph[5][5])
    assert ph[2][1]==6 and ph[2][3]+ph[2][6]<=ph[3][3]
    assert ph[2][3]+ph[2][5]<=layout.image.block_address
    assert layout.image.tp%16==0 and layout.image.tp-layout.image.block_address==layout.template.block_size
    return 8

def permissions(root):
    # Raw code fixture obtains a fixed address from the validated layout.
    # It does not expose an unchecked source operation: byte payloads are
    # trusted machine code at this canonical object's boundary.
    provider=gd.data_object('local61',True,8,b'\xc3'+bytes(7),tls=True)
    ct=sl.read_contracts({'main':{'arity':0,'calls':{}}})
    for target,op in itertools.product(('template_address','block_address'),('write','execute')):
        tail=b'\xc6\x00\x11\x31\xc0\xc3' if op=='write' else b'\xff\xe0'
        def machine(address):return fp.canonical_object('main',b'\x48\xb8'+address.to_bytes(8,'little')+tail,[])
        _,layout=gl.link_global_objects([machine(0),provider],'main',ct)
        address=getattr(layout.image,target)
        image,_=gl.link_global_objects([machine(address),provider],'main',ct)
        if target=='block_address' and op=='write':execute(root,image,0)
        else:execute(root,image,-signal.SIGSEGV)
    return 4

def runtime_contract(root):
    provider=gd.data_object('local61',True,8,b'\x29'+bytes(7),tls=True)
    ct=sl.read_contracts({'main':{'arity':0,'calls':{}}})
    # Independent raw probe verifies actual FS:0 identity, a zero TCB
    # tail slot and SysV entry stack alignment. No assumptions about
    # emitted source prologue enter this test.
    def probe(tp):
        return fp.canonical_object('main',
            bytes.fromhex('64488b04250000000048b9')+tp.to_bytes(8,'little')+
            bytes.fromhex('4839c80f94c248837808000f94c120ca4889e083e00f83f8080f94c020d00fb6c0c3'),[])
    _,l=gl.link_global_objects([probe(0),provider],'main',ct)
    image,_=gl.link_global_objects([probe(l.image.tp),provider],'main',ct)
    execute(root,image,1)
    # Mutate the runtime copy and read the original mapped byte again.
    def independence(template,block):
        return fp.canonical_object('main',b'\x48\xb8'+template.to_bytes(8,'little')+
            b'\x8a\x10\x48\xb9'+block.to_bytes(8,'little')+
            bytes.fromhex('c6014238100f94c00fb6c0c3'),[])
    _,l=gl.link_global_objects([independence(0,0),provider],'main',ct)
    image,_=gl.link_global_objects([independence(l.image.template_address,l.image.block_address),provider],'main',ct)
    execute(root,image,1)
    return 2

def syscall_failure(root,image):
    # A real kernel seccomp policy rejects only arch_prctl. If the
    # generated startup calls the source entry anyway, its TLS access
    # faults; the checked error path must exit 127 instead.
    source='''#include <errno.h>
#include <stddef.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc,char **argv){
struct sock_filter ins[]={
  BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
  BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_arch_prctl,0,1),
  BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EPERM),
  BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)};
struct sock_fprog prog={.len=4,.filter=ins};
if(prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&prog))return 125;
execl(argv[1],argv[1],(char*)0);return 126;
}'''
    (root/'deny.c').write_text(source)
    run(['cc','-O2','deny.c','-o','deny'],root)
    child=root/'target';child.write_bytes(image);child.chmod(0o700)
    result=subprocess.run([str(root/'deny'),str(child)],capture_output=True)
    assert result.returncode==127,(result.returncode,result.stderr)
    return 1

def negatives():
    d=mixed_fixture(4097,4096,13,8193,9)
    objects,contracts,_=fp.compile_objects(d,packed_enabled=True)
    codes,data=gl.split_objects(objects);image,l=gl.link_global_objects(objects,'main',contracts)
    rejects=0
    # All six headers: flags and each extent/coordinate.
    for at in (56,64,68,72,80,96,104,112,124,132,140,152,160,168,
               180,188,196,208,216,224,232,236,240,248,256,264,272,280,
               288,292,336,344,348,352,360,368,376,384,392):
        changed=bytearray(image);changed[at]^=1
        reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,bytes(changed)));rejects+=1
    # Unlike a comparison of regenerated whole images, verify independent
    # relocation reconstruction, the masked exact non-relocation bytes,
    # startup immediates/opcodes, template bytes, and section padding.
    for at in [400,sl.PAGE+2,sl.PAGE+12,sl.PAGE+21,sl.PAGE+25,sl.PAGE+30,
               sl.PAGE+38,sl.PAGE+42,sl.PAGE+47,sl.PAGE+51,sl.PAGE+56,
               sl.PAGE+57,sl.PAGE+tl.ENTRY_PATCH,sl.PAGE+75,
               sl.PAGE+l.tls_patches[0][0],l.image.template_at,l.image.template_at-1,
               l.plan.ro_at,l.plan.rw_at]:
        changed=bytearray(image);changed[at]^=1
        reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,bytes(changed)));rejects+=1
    reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,image[:-1]));rejects+=1
    reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,image+b'\0'));rejects+=1
    # Separately compiled raw objects with mismatched roles must never
    # arrive at ordinary absolute or PC-relative resolution for a TLS name.
    local=gd.data_object('local61',True,8,bytes(8),tls=True)
    ordinary=gd.data_object('ordinary61',True,8,bytes(8))
    def wrong(kind,target,provider):
        code=fp.canonical_object('main',sl.reference_prefix(kind)+bytes(4)+b'\xc3',[(len(sl.reference_prefix(kind)),target)] if kind==4 else [(len(sl.reference_prefix(kind)),target,kind)])
        manifest=fp.object_contract(0,{target:0} if kind==4 else {},[(len(sl.reference_prefix(kind)),target)] if kind==4 else [(len(sl.reference_prefix(kind)),target,kind)])
        reject(lambda:gl.link_global_objects([code,*provider],'main',sl.read_contracts({'main':manifest})))
    wrong(23,'ordinary61',[ordinary,local]);wrong(2,'local61',[local]);wrong(4,'local61',[local])
    wrong(23,'missing',[local]);rejects+=4
    code=fp.canonical_object('main',b'\x31\xc0\xc3',[])
    ct=sl.read_contracts({'main':{'arity':0,'calls':{}}})
    alias=gd.data_object('alias',False,8,bytes(8),[(0,'local61',0)])
    reject(lambda:gl.link_global_objects([code,local,alias],'main',ct));rejects+=1
    reject(lambda:gl.link_global_objects([code,local,local],'main',ct));rejects+=1
    return rejects

def random_geometry():
    rng=random.Random(61001);checks=0
    for _ in range(256):
        alignment=rng.choice(gd.ALIGNMENTS);size=rng.randrange(1,8193)
        example=tls.plan([gd.DataObject('r',True,alignment,b'',(),size,True)])
        ordinary=gl.segment_plan(rng.randrange(1,32769),rng.randrange(1,8193),0,rng.randrange(1,8193))
        image=tl.plan_image(ordinary,example)
        assert tl.audit_geometry(image,example)
        assert (image.tp-example.block_size)%alignment==0
        assert image.block_address>=sl.BASE+ordinary.rw_at+ordinary.rw_memory_size
        assert image.template_address>=image.tp+tl.TCB_SIZE
        assert image.template_at%sl.PAGE==image.template_address%sl.PAGE==0
        from dataclasses import replace
        for change in (dict(tp=image.tp+1),dict(block_address=image.block_address+1),dict(template_address=image.template_address-sl.PAGE),
                       dict(template_at=image.template_at+1),dict(template_file=1)):
            assert not tl.audit_geometry(replace(image,**change),example)
        checks+=5
    return checks

def cli(root):
    document=mixed_fixture(4097,4096,13,8193,9)
    (root/'source.json').write_text(json.dumps(document))
    driver=Path(fp.__file__).parent
    run([sys.executable,str(driver/'scalar.py'),'source.json','-o','source.out','--map'],root)
    assert subprocess.run([str(root/'source.out')]).returncode==72
    objects,contracts,_=fp.compile_objects(document,packed_enabled=True)
    paths=[]
    for i,raw in enumerate(objects):
        f=root/f'object{i}.o';f.write_bytes(raw);paths.append(f.name)
    manifest={name:dict(arity=c.arity,calls=c.calls,addresses=list(c.addresses),tls=list(c.tls)) for name,c in contracts.items()}
    (root/'manifest.json').write_text(json.dumps(manifest))
    run([sys.executable,str(driver/'link.py'),*paths,'--abi-manifest','manifest.json','-o','link.out','--map'],root)
    assert subprocess.run([str(root/'link.out')]).returncode==72
    return 2

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    images=checks=metadata=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        document,n=typed_fixture(route is cfg)
        image,l=route.compile_executable(document,packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,72);images+=1;checks+=n;metadata+=readelf_check(root,image,l)
        for size,al,initialized,normal_size,normal_init in (
            (1,1,0,0,0),(7,1,0,0,0),(4097,4096,13,8193,0),
            (8193,4096,4096,4097,13),(1048577,4096,0,8193,0),(gd.MAX_DATA,4096,0,0,0),
            (gd.MAX_DATA,4096,0,gd.MAX_DATA,0)):
            document=mixed_fixture(size,al,initialized,normal_size,normal_init)
            image,l=route.compile_executable(document,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            execute(root,image,72);images+=1;metadata+=readelf_check(root,image,l)
            if not initialized:assert l.image.template_file==0 and l.image.template_physical==1
            if size==gd.MAX_DATA:assert len(image)<32*1024 and l.plan.rw_memory_size>=size
        # Historical aggregate/variadic adapter: make the TLS template
        # unreferenced to prove initialization is not conditional on use.
        document=aggregate_closed()
        document['globals'].append(typed('unused_tls61','i64',dict(bits=0x5a5a)))
        image,l=route.compile_executable(document,packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,73);images+=1
    return dict(campaigns=len(modes)*4,closed_images=images,typed_checks=checks,metadata_checks=metadata)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle61-') as name:
        root=Path(name);metrics=campaigns(root);metrics['permissions_checks']=permissions(root);metrics['runtime_contract_checks']=runtime_contract(root)
        image,_=fp.compile_executable(mixed_fixture(4097,4096,13,8193,0),packed_enabled=True)
        metrics['real_arch_prctl_failure_checks']=syscall_failure(root,image);metrics['cli_checks']=cli(root)
    metrics['negative_checks']=negatives()
    metrics['random_geometry_rejections']=random_geometry()
    print(json.dumps(metrics,sort_keys=True))
