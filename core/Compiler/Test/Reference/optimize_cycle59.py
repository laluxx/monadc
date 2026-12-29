#!/usr/bin/env python3
"""Independent GNU/CPU/loader oracle for aligned global storage and NOBITS."""
from pathlib import Path
import copy,itertools,json,random,struct,sys,tempfile,signal
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import GlobalData as gd
import GlobalLink as gl
import WideVector as wide
from optimize_cycle55 import p,v,fun,var,bvar,addr,load,store,pload,pstore,bits,add,icall,doc,reject,run,execute
from optimize_cycle58 import closed as aggregate_closed

def raw(name,size,alignment,writable,init):
    return dict(name=name,size=size,alignment=alignment,writable=writable,init=init)
def bss(name,size,alignment):
    return raw(name,size,alignment,True,dict(zero=True))
def byte_load(base):return dict(op='ploadsmall',base=base,width=1,signed=False)
def byte_store(base,value):return dict(op='pstoresmall',base=base,width=1,value=value)
def offset(base,index,disp=0):return dict(op='poffset',base=base,index=index,scale=1,disp=disp)
SIZES=((1,1),(3,2),(7,8),(9,16),(31,32),(4095,64),(4096,128),(4097,256),(65545,4096),(1048579,4096))

def fixture(is_cfg):
    fs=[];gs=[];decls=[];checks=[];setup=[];count=0
    for i,(size,al) in enumerate(SIZES):
        name=f'zero{i}'
        gs.append(bss(name,size,al))
        fs.extend([fun('addr_'+name,[],'ptr',[addr(name)],v(0)),
            fun('read_'+name,['i64'],'i64',[addr(name),offset(v(0),p(0)),byte_load(v(1))],v(2)),
            fun('write_'+name,['i64','i64'],'ptr',[addr(name),offset(v(0),p(0)),byte_store(v(1),p(1))],v(2))])
        decls += [f'extern unsigned char {name}[{size}];extern void *addr_{name}(void);',
                  f'extern uint64_t read_{name}(uint64_t);extern void *write_{name}(uint64_t,uint64_t);']
        setup += [f'check(addr_{name}()=={name}&&((uintptr_t){name}%{al})==0,"address/alignment {name}");',
                  f'for(size_t k=0;k<{size};k++) check({name}[k]==0,"initial zero {name}");']
        count += size+1
        checks += [f'''{{uint64_t k=(j*1009+{size}-1)%{size},val=(j*31+{i})&255;
check(write_{name}(k,val)=={name}+k,"write pointer {name}");
check({name}[k]==val,"C read {name}");check(read_{name}(k)==val,"generated read {name}");
{name}[k]=(unsigned char)(val^0x55);check(read_{name}(k)==(val^0x55),"C write {name}");}}''']
    for t in fp.TYPES:
        name='typed_'+t;width=fp.WIDTHS[t]
        gs.append(var(name,t,True,dict(zero=True)))
        fs.extend([fun('get_'+name,['ptr'],'ptr',[load(name,t),pstore(t,p(0),v(0))],v(1)),
            fun('set_'+name,['ptr'],'ptr',[pload(t,p(0)),store(name,t,v(0))],v(1))])
        decls.append(f'extern unsigned char {name}[{width}];extern void *get_{name}(void*),*set_{name}(void*);')
        setup.append(f'for(size_t k=0;k<{width};k++) check({name}[k]==0,"typed zero {t}");')
        count+=width
        checks.append(f'''{{unsigned char src[40],dst[40];for(int k=0;k<40;k++)src[k]=(unsigned char)(j+k*17);
{ 'void *ptr=zero9+17;memcpy(src+1,&ptr,8);' if t=='ptr' else ''}
memset(dst,0x7d,40);check(set_{name}(src+1)=={name},"typed store {t}");
check(get_{name}(dst+1)==dst+1,"typed load {t}");
check(!memcmp(src+1,dst+1,{width})&&dst[0]==0x7d&&dst[{width}+1]==0x7d,"typed exact {t}");}}''')
    # Storage pointers may reference BSS anywhere inside its logical extent,
    # including a byte beyond the end of the actual ELF file. Use a mixed
    # blob with multiple pointer sites, a self-reference and nonzero data.
    blob=[0]*48;blob[0:8]=list((0x1122334455667788).to_bytes(8,'little'));blob[40:48]=list(b'MONAD59!')
    fields=[dict(at=8,data='zero9',offset=SIZES[9][0]-1),
            dict(at=16,function='plus59'),dict(at=24,data='table59',offset=40),
            dict(at=32,data='foreign59',offset=131)]
    gs.extend([raw('table59',48,256,False,dict(bytes=blob,relocations=fields)),
               raw('rw59',13,4096,True,dict(bytes=list(range(13)))),
               var('end59','ptr',False,dict(data='zero8',offset=SIZES[8][0]-1))])
    fs.extend([fun('plus59',['i64'],'i64',[bits(17),add(p(0),v(0))],v(1)),
        fun('table_address59',[],'ptr',[addr('table59')],v(0)),
        fun('last59',[],'ptr',[load('end59','ptr')],v(0)),
        fun('write_last59',['i64'],'ptr',[addr('table59'),bits(8),offset(v(0),v(1)),pload('ptr',v(2)),byte_store(v(3),p(0))],v(4)),
        fun('dispatch59',['i64'],'i64',[addr('table59'),bits(16),offset(v(0),v(1)),pload('ptr',v(2)),icall('plus59',v(3),[p(0)])],v(4)),
        fun('external59',[],'ptr',[addr('foreign59'),bits(131),offset(v(0),v(1))],v(2))])
    decls.extend(['extern unsigned char table59[48],rw59[13];_Alignas(128) unsigned char foreign59[132];',
                  'extern void *table_address59(void),*last59(void),*write_last59(uint64_t),*external59(void);extern uint64_t dispatch59(uint64_t),plus59(uint64_t);'])
    setup.extend(['check(table_address59()==table59&&((uintptr_t)table59%256)==0,"ro alignment");',
        'check(((uintptr_t)rw59%4096)==0&&!memcmp(rw59,(unsigned char[]){0,1,2,3,4,5,6,7,8,9,10,11,12},13),"rw bytes");',
        'check(last59()==zero8+65544&&external59()==foreign59+131,"logical extent");',
        'void *r;memcpy(&r,table59+8,8);check(r==zero9+1048578,"tail pointer");',
        'memcpy(&r,table59+16,8);check(r==(void*)plus59,"callback pointer");',
        'memcpy(&r,table59+24,8);check(r==table59+40,"self pointer");',
        'memcpy(&r,table59+32,8);check(r==foreign59+131,"foreign storage pointer");',
        'check(!memcmp(table59+40,"MONAD59!",8),"literal tail");'])
    count+=8
    checks.extend(['check(write_last59(j)==zero9+1048578,"alias store pointer");',
                   'check(zero9[1048578]==(unsigned char)j,"alias store bytes");',
                   'check(dispatch59(j)==j+17,"blob callback");'])
    if is_cfg:
        # A true CFG block parameter holds an address-only global pointer.
        fs.append(dict(name='cfg59',params=['i64'],result='i64',cells=[],blocks=[
            dict(params=[],body=[addr('zero8')],term=dict(op='jump',edge=dict(target=1,args=[v(0)]))),
            dict(params=['ptr'],body=[offset(p(1),p(0)),byte_load(v(0))],term=dict(op='return',arg=v(1))) ]))
        decls.append('extern uint64_t cfg59(uint64_t);')
        checks.append('check(cfg59(65544)==zero8[65544],"CFG global address phi");')
    source='''#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void check(int ok,const char *label){if(!ok){fprintf(stderr,"%s\\n",label);abort();}}
'''+ '\n'.join(decls)+'\nint main(void){\n'+'\n'.join(setup)+'\nfor(uint64_t j=1;j<=256;j++){\n'+'\n'.join(checks)+'\n}return 0;}'
    return doc(fs,gs,[dict(name='foreign59',size=132,alignment=128,writable=True)]),source,count+256*(4*len(SIZES)+3*len(fp.TYPES)+3+int(is_cfg))

def closed_fixture(size=4097,alignment=4096,initialized=0):
    gs=[bss('zero59',size,alignment)]
    if initialized:
        gs.extend([raw('init59',initialized,16,True,dict(bytes=[0xcc]*initialized)),
                   var('alias59','ptr',False,dict(data='zero59',offset=size-1))])
    # At start first and last bytes are zero. Write 73 to last byte, then
    # read it via the same pointer and add the two independently sampled
    # initial values. A stale/nonzero loader byte changes the exit value.
    body=[addr('zero59'),byte_load(v(0)),bits(size-1),offset(v(0),v(2)),byte_load(v(3)),
          bits(73),byte_store(v(3),v(5)),byte_load(v(3)),add(v(1),v(4)),add(v(7),v(8))]
    return doc([fun('main',[],'i64',body,v(9))],gs)

def mutate(raw,at,value,width):
    modified=bytearray(raw);modified[at:at+width]=value.to_bytes(width,'little');return bytes(modified)

def gnu(root):
    (root/'gnu.s').write_text('''.section .bss
.balign 4096
.globl big59
.type big59,@object
big59: .zero 1048579
.size big59,1048579
''')
    run(['as','--64','-o','gnu.o','gnu.s'],root)
    ours=gd.data_object('big59',True,4096,b'',zero_size=1048579)
    (root/'ours.o').write_bytes(ours)
    expected=gd.parse_data_object(ours)
    assert expected.size==1048579 and expected.zero and not expected.content and len(ours)<8192
    for path in ('gnu.o','ours.o'):
        raw=(root/path).read_bytes();shoff=sl.EH.unpack_from(raw)[6]
        count=sl.EH.unpack_from(raw)[12]
        sections=[sl.SH.unpack_from(raw,shoff+64*i) for i in range(count)]
        bss_section=next(s for s in sections if s[1]==8)
        assert bss_section[2]==3 and bss_section[5]==1048579 and bss_section[8]==4096
        sym=run(['readelf','-sW',path],root)
        assert 'OBJECT' in sym and 'big59' in sym
    run(['ld','-r','-o','reloc.o','ours.o'],root)
    assert 'NOBITS' in run(['readelf','-SW','reloc.o'],root)
    return 3

def negatives():
    count=0
    for route in (fp,cfg):
        for change in (
            lambda d:d['globals'][0].update(size=0),
            lambda d:d['globals'][0].update(size=gd.MAX_DATA+1),
            lambda d:d['globals'][0].update(alignment=8192),
            lambda d:d['globals'][0].update(alignment=3),
            lambda d:d['globals'][0].update(writable=False),
            lambda d:d['globals'][0].update(init={'zero':False}),
            lambda d:d['globals'][0].update(init={'zero':True,'relocations':[]}),
            lambda d:d['globals'][0].update(init={'bytes':[0]*4}),
            lambda d:d['globals'][0].update(init={'bytes':[256]*4097}),
            lambda d:d['globals'][0].update(init={'bits':0}),
            lambda d:d['functions'][0]['body'][0].update(op='gload',type='ptr'),
            lambda d:d['globals'][2]['init'].update(offset=4097),
            lambda d:d['globals'].append(var('bad','i64',False,dict(zero=True))),
            lambda d:d['globals'].append(raw('bad',16,8,True,dict(bytes=[0]*16,relocations=[dict(at=0,data='zero59',offset=0),dict(at=0,data='zero59',offset=1)]))),
            lambda d:d['globals'].append(raw('bad',8,8,True,dict(bytes=[1]*8,relocations=[dict(at=0,data='zero59',offset=0)]))),
            lambda d:d['globals'].append(raw('bad',9,8,True,dict(bytes=[0]*9,relocations=[dict(at=1,data='zero59',offset=0)]))),
            lambda d:d['globals'].append(raw('bad',8,4,True,dict(bytes=[0]*8,relocations=[dict(at=0,data='zero59',offset=0)]))),
            lambda d:d['globals'].append(raw('bad',8,8,True,dict(bytes=[0]*8,relocations=[dict(at=8,data='zero59',offset=0)]))),
            lambda d:d['globals'].append(raw('bad',8,8,True,dict(bytes=[0]*8,relocations=[dict(at=0,function='zero59')]))),
            lambda d:d['globals'].append(raw('bad',8,8,True,dict(bytes=[0]*8,relocations=[dict(at=0,data='main',offset=0)]))),
            lambda d:d['globals'].append(raw('bad',8*4097,8,True,dict(bytes=[0]*(8*4097),
                relocations=[dict(at=8*k,data='zero59',offset=0) for k in range(4097)]))),
        ):
            d=closed_fixture(initialized=4);change(d)
            reject(lambda:route.compile_objects(d,packed_enabled=True));count+=1
        missing=doc([fun('main',[],'i64',[addr('foreign'),byte_load(v(0))],v(1))],[],[dict(name='foreign',size=1,alignment=1,writable=False)])
        reject(lambda:route.compile_executable(missing));count+=1
        too_big=closed_fixture(gd.MAX_DATA,1,initialized=1)
        reject(lambda:route.compile_executable(too_big));count+=1
    raw_obj=gd.data_object('zero59',True,4096,b'',zero_size=65537)
    shoff=sl.EH.unpack_from(raw_obj)[6]
    for at,val,w in ((shoff+68,1,4),(shoff+72,2,8),(shoff+96,0,8),(shoff+96,gd.MAX_DATA+1,8),
                     (shoff+112,3,8),(shoff+88,64,8),(shoff+160,24,8),(shoff+216,4104,8),(64,1,1)):
        reject(lambda:gd.parse_data_object(mutate(raw_obj,at,val,w)));count+=1
    symtab=sl.SH.unpack_from(raw_obj,shoff+192)[4]
    reject(lambda:gd.parse_data_object(mutate(raw_obj,symtab+48+16,65536,8)));count+=1
    d=closed_fixture(initialized=13);objects,contracts,_=fp.compile_objects(d)
    img,layout=gl.link_global_objects(objects,'main',contracts);codes,data=gl.split_objects(objects)
    for at,val,w in ((176+40,layout.plan.rw_size,8),(176+40,gd.MAX_DATA+1,8),(176+32,layout.plan.rw_memory_size,8),
                     (176+4,7,4),(176+8,layout.plan.rw_at+1,8),(176+48,1,8)):
        reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,mutate(img,at,val,w)));count+=1
    reject(lambda:gl.verify_global_executable(codes,data,'main',contracts,img+b'\0'));count+=1
    return count

def randomized():
    rng=random.Random(590059);count=0
    for _ in range(4096):
        objects=[]
        for i in range(rng.randrange(1,12)):
            size=rng.randrange(1,256);alignment=rng.choice(gd.ALIGNMENTS)
            zero=rng.choice((True,False))
            obj=gd.DataObject('x'+str(i),True,alignment,b'' if zero else rng.randbytes(size),(),size if zero else 0)
            objects.append(obj)
        content,placements,memory=gl.place_lane(objects,True)
        ordered=[obj for obj in objects if not obj.zero]+[obj for obj in objects if obj.zero]
        assert gl.audit_lane(ordered,content,placements,memory,True)
        i=rng.randrange(len(placements));o,at=placements[i]
        corrupt=placements[:i]+[(o,at+1)]+placements[i+1:]
        assert not gl.audit_lane(ordered,content,corrupt,memory,True)
        assert not gl.audit_lane(ordered,content,placements,memory+1,True)
        assert not gl.audit_lane(ordered,content+b'\0',placements,memory,True)
        count+=3
    return count

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    campaigns=images=checks=faults=0;max_saved=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        d,source,n=fixture(route is cfg)
        objects,_,_=route.compile_objects(d,True,True,obs,allocated)
        paths=[]
        for i,raw_obj in enumerate(objects):
            path=root/f'case{i}.o';path.write_bytes(raw_obj);paths.append(path.name)
        (root/'host.c').write_text(source)
        run(['cc','-O2','-fno-strict-aliasing','-no-pie','-Wl,-z,noexecstack','host.c',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        # No file-backed RW bytes, a partial page, an exactly full page,
        # and a large zero-only segment. All are executed by Linux.
        for size,al,initialized in ((4097,4096,0),(4097,4096,13),(8193,4096,4096),(gd.MAX_DATA,4096,0)):
            image,layout=route.compile_executable(closed_fixture(size,al,initialized),packed_enabled=True,observation=obs,allocate_vectors=allocated)
            execute(root,image,73)
            assert layout.plan.rw_size==initialized
            assert layout.plan.rw_memory_size>=size+initialized
            assert len(image)==layout.plan.rw_at+initialized
            assert layout.plan.rw_memory_size-layout.plan.rw_size>=size
            max_saved=max(max_saved,layout.plan.rw_memory_size-layout.plan.rw_size)
            images+=1
        # Cross-cycle integration: variadic aggregate adapter and cursor
        # reader now use genuine NOBITS storage, not initialized zeros.
        aggregate=aggregate_closed()
        aggregate['globals'][0]['init']={'zero':True}
        image,layout=route.compile_executable(aggregate,packed_enabled=True,observation=obs,allocate_vectors=allocated)
        execute(root,image,73);assert layout.plan.rw_size==0;images+=1
        # Independently validate the new memory mapping's protections:
        # writing a read-only raw blob and executing even a RET byte in
        # BSS must fault rather than silently granting RWX.
        fault_doc=doc([fun('main',[],'i64',[addr('ro'),bits(1),byte_store(v(0),v(1)),bits(0)],v(3))],
                      [raw('ro',1,4096,False,dict(bytes=[0]))])
        nx_doc=doc([fun('prototype59',[],'i64',[bits(1)],v(0)),
                    fun('main',[],'i64',[addr('nx'),bits(0xc3),byte_store(v(0),v(1)),
                        icall('prototype59',v(0),[])],v(3))],[bss('nx',4096,4096)])
        for candidate in (fault_doc,nx_doc):
            image,_=route.compile_executable(candidate,packed_enabled=True,observation=obs,allocate_vectors=allocated)
            execute(root,image,-signal.SIGSEGV);faults+=1
        campaigns+=1;checks+=n
    return dict(campaigns=campaigns,oracle_comparisons=checks,closed_images=images,largest_zero_fill_saved_bytes=max_saved,expected_permission_faults=faults)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle59-') as name:
        root=Path(name);metrics=campaigns(root);metrics['independent_gnu_checks']=gnu(root)
    metrics['source_and_elf_negative_checks']=negatives()
    metrics['placement_negative_checks']=randomized()
    print(json.dumps(metrics,sort_keys=True))
