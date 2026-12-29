"""Portable reference for Cycle 57's checked SysV natural-record bridges.

Raw C records are not ScalarFP values. Adapters normalize the boundary
to ordinary scalar/pointer contracts, as in Driver/Aggregates.mon.
"""
from __future__ import annotations
from dataclasses import dataclass
from StaticLink import Contract, MAX_OBJECTS, MAX_TEXT, align, require, symbol_name

SCALARS = ('i64','ptr','f32','f64')
WIDTH = {'i64':8,'ptr':8,'f32':4,'f64':8}
GP = (7,6,2,1,8,9)
FP = tuple(range(8))

@dataclass(frozen=True)
class Record:
    fields: tuple[str,...]

@dataclass(frozen=True)
class Prototype:
    name: str
    params: tuple
    result: str | Record
    variadic: bool = False

@dataclass(frozen=True)
class Bridge:
    role: str
    name: str
    prototype: str
    body: str | None = None
    tail: tuple = ()

@dataclass(frozen=True)
class Registers:
    pieces: tuple

@dataclass(frozen=True)
class Stack:
    slot: int

@dataclass(frozen=True)
class Plan:
    locations: tuple
    stack: int

def layout(fields):
    end=0; alignment=1; positioned=[]
    for field in fields:
        width=WIDTH[field]
        end=align(end,width)
        positioned.append((field,end))
        end+=width
        alignment=max(alignment,width)
    return align(end,alignment),alignment,tuple(positioned)

def representation(raw):
    if isinstance(raw,str):
        require(raw in SCALARS,'unsupported aggregate scalar representation')
        return raw
    require(isinstance(raw,dict) and set(raw)=={'fields'},'record representation shape')
    fields=raw['fields']
    require(isinstance(fields,list) and 0<len(fields)<=16 and
            all(isinstance(t,str) and t in SCALARS for t in fields),'record field representation/count')
    require(layout(fields)[0]<=64,'record size limit')
    return Record(tuple(fields))

def size(value):
    return layout(value.fields)[0] if isinstance(value,Record) else WIDTH[value]

def chunks(value):
    return (size(value)+7)//8

def width(value,index):
    return min(8,size(value)-index*8)

def classes(value):
    if not isinstance(value,Record):
        return ('sse' if value in ('f32','f64') else 'gp',)
    if size(value)>16:
        return None
    result=['sse']*chunks(value)
    for field,off in layout(value.fields)[2]:
        if field in ('i64','ptr'):
            result[off//8]='gp'
    return tuple(result)

def memory_return(value):
    return classes(value) is None

def assign(values,gp=0,fp=0):
    stack=0;locations=[]
    for value in values:
        cls=classes(value)
        need_gp=0 if cls is None else cls.count('gp')
        need_fp=0 if cls is None else cls.count('sse')
        if cls is None or gp+need_gp>6 or fp+need_fp>8:
            locations.append(Stack(stack));stack+=chunks(value)
            continue
        pieces=[]
        for bank in cls:
            if bank=='gp':
                pieces.append((bank,GP[gp]));gp+=1
            else:
                pieces.append((bank,FP[fp]));fp+=1
        locations.append(Registers(tuple(pieces)))
    return Plan(tuple(locations),stack)

def plan(proto):
    return assign(proto.params,int(memory_return(proto.result)))

def audit(proto,candidate):
    # Independent cursor replay: exact order, exact stack slots, no partial
    # consumption of either bank for a failed aggregate allocation.
    gp=list(GP[int(memory_return(proto.result)):]);fp=list(FP)
    stack=0
    if len(candidate.locations)!=len(proto.params):return False
    for value,loc in zip(proto.params,candidate.locations):
        cls=classes(value)
        if cls is not None and cls.count('gp')<=len(gp) and cls.count('sse')<=len(fp):
            expected=[]
            for bank in cls:
                expected.append((bank,(gp if bank=='gp' else fp).pop(0)))
            if loc!=Registers(tuple(expected)):return False
        else:
            if loc!=Stack(stack):return False
            stack+=chunks(value)
    return candidate.stack==stack

def return_pieces(value):
    cls=classes(value)
    if cls is None:return None
    gp=iter((0,2));fp=iter((0,1))
    return tuple((bank,next(gp if bank=='gp' else fp)) for bank in cls)

def normalized(proto,indirect=False):
    return (('ptr',) if indirect else ())+(('ptr',) if isinstance(proto.result,Record) else ())+tuple(
        'ptr' if isinstance(v,Record) else v for v in proto.params)

def export_params(proto):
    return normalized(proto)+(('ptr',) if proto.variadic else ())

def call_shape(proto,tail,promote=False):
    return Prototype(proto.name,proto.params+tuple('f64' if promote and t=='f32' else t for t in tail),proto.result)

def occupied(p,bank):
    return sum(k==bank for loc in p.locations if isinstance(loc,Registers) for k,_ in loc.pieces)

def cursor_layout(proto,p):
    require(audit(proto,p),'aggregate cursor placement mismatch')
    return (8*(int(memory_return(proto.result))+occupied(p,'gp')),48+16*occupied(p,'sse'),p.stack)

def normal_result(proto):
    return 'ptr' if isinstance(proto.result,Record) else proto.result

def home(index):return (5,-8*(index+1))
def incoming(slot):return (5,16+8*slot)
def outgoing(slot):return (4,8*slot)
def offset(addr,delta):return (addr[0],addr[1]+delta)
def load_word(fp,w,r,addr):
    require(w in (4,8),'word chunk width')
    return fp.mem(b'',int(w==8),b'\x8b',r,*addr)
def store_word(fp,w,r,addr):
    require(w in (4,8),'word chunk width')
    return fp.mem(b'',int(w==8),b'\x89',r,*addr)
def load_piece(fp,w,piece,addr):
    bank,r=piece
    return load_word(fp,w,r,addr) if bank=='gp' else fp.scalar_mem('f32' if w==4 else 'f64','load',r,*addr)
def store_piece(fp,w,piece,addr):
    bank,r=piece
    return store_word(fp,w,r,addr) if bank=='gp' else fp.scalar_mem('f32' if w==4 else 'f64','store',r,*addr)
def load_pieces(fp,value,addr,pieces):
    require(len(pieces)==chunks(value),'piece count')
    return b''.join(load_piece(fp,width(value,i),piece,offset(addr,8*i)) for i,piece in enumerate(pieces))
def store_pieces(fp,value,addr,pieces):
    require(len(pieces)==chunks(value),'piece count')
    return b''.join(store_piece(fp,width(value,i),piece,offset(addr,8*i)) for i,piece in enumerate(pieces))
def copy_value(fp,value,src,dst):
    # RAX scratch only. Copies cannot disturb staged GP or XMM arguments.
    return b''.join(load_word(fp,width(value,i),0,offset(src,i*8))+
                    store_word(fp,width(value,i),0,offset(dst,i*8)) for i in range(chunks(value)))
def receive(fp,value,addr,loc):
    return store_pieces(fp,value,addr,loc.pieces) if isinstance(loc,Registers) else copy_value(fp,value,incoming(loc.slot),addr)
def send(fp,value,addr,loc):
    return load_pieces(fp,value,addr,loc.pieces) if isinstance(loc,Registers) else copy_value(fp,value,addr,outgoing(loc.slot))
def lea(fp,reg,addr):
    return fp.mem(b'',1,b'\x8d',reg,*addr)
def enter(fp,n):
    return b'\x55\x48\x89\xe5'+fp.stack_adjust(align(n,16),True)
def reserve(fp,p,yes):
    return fp.stack_adjust(align(p.stack*8,16),yes)

def encode_import(proto,indirect=False,proposal=None,tail=None):
    import ScalarFP as fp
    require(proto.variadic==(tail is not None),'aggregate variadic role mismatch')
    tail=() if tail is None else tuple(tail)
    require(len(proto.params)+len(tail)<=254,'aggregate variadic arity limit')
    source=call_shape(proto,tail)
    foreign=call_shape(proto,tail,True)
    p=plan(foreign) if proposal is None else proposal
    require(audit(foreign,p),'aggregate placement mismatch')
    normal=normalized(source,indirect);nplan=assign(normal)
    b=bytearray(enter(fp,8*len(normal)))
    for i,(t,l) in enumerate(zip(normal,nplan.locations)):
        b.extend(receive(fp,t,home(i),l))
    b.extend(reserve(fp,p,True))
    result_index=int(indirect)
    if memory_return(proto.result):
        b.extend(load_word(fp,8,7,home(result_index)))
    start=result_index+int(isinstance(proto.result,Record))
    for i,(type_,loc) in enumerate(zip(source.params,p.locations),start):
        addr=home(i)
        if isinstance(type_,Record):
            b.extend(load_word(fp,8,10,addr));addr=(10,0)
        if i-start>=len(proto.params) and type_=='f32':
            if isinstance(loc,Registers):
                require(len(loc.pieces)==1 and loc.pieces[0][0]=='sse','promoted register placement')
                b.extend(fp.scalar_mem('f32','widen',loc.pieces[0][1],*addr))
            else:
                b.extend(fp.scalar_mem('f32','widen',15,*addr)+fp.scalar_mem('f64','store',15,*outgoing(loc.slot)))
        else:
            b.extend(send(fp,type_,addr,loc))
    if indirect:
        b.extend(load_word(fp,8,11,home(0)))
    if proto.variadic:
        b.extend(bytes((0xb0,occupied(p,'sse'))))
    if indirect:
        b.extend(b'\x41\xff\xd3')
        ref=None
    else:
        ref=len(b)+1;b.extend(b'\xe8\x00\x00\x00\x00')
    b.extend(reserve(fp,p,False))
    if isinstance(proto.result,Record):
        if not memory_return(proto.result):
            b.extend(load_word(fp,8,10,home(result_index)))
            b.extend(store_pieces(fp,proto.result,(10,0),return_pieces(proto.result)))
        b.extend(load_word(fp,8,0,home(result_index)))
    return bytes(b)+b'\xc9\xc3',ref

def export_regions(proto):
    normal=export_params(proto)
    end=len(normal)*8
    result=None
    if isinstance(proto.result,Record) and not memory_return(proto.result):
        end+=8*chunks(proto.result);result=(5,-end)
    params=[]
    for t in proto.params:
        if isinstance(t,Record):
            end+=8*chunks(t);params.append((5,-end))
        else:
            params.append(None)
    return end,result,tuple(params)

def audit_regions(proto,regions):
    extent,result,params=regions
    end=len(export_params(proto))*8
    if isinstance(proto.result,Record) and not memory_return(proto.result):
        end+=chunks(proto.result)*8
        if result!=(5,-end):return False
    elif result is not None:return False
    if len(params)!=len(proto.params):return False
    for value,region in zip(proto.params,params):
        if isinstance(value,Record):
            end+=chunks(value)*8
            if region!=(5,-end):return False
        elif region is not None:return False
    return extent==end and align(extent,16)<=1048576

def encode_export(proto,proposal=None,region_proposal=None):
    import ScalarFP as fp
    p=plan(proto) if proposal is None else proposal
    require(audit(proto,p),'aggregate placement mismatch')
    normal=export_params(proto);nplan=assign(normal)
    region_layout=export_regions(proto) if region_proposal is None else region_proposal
    require(audit_regions(proto,region_layout),'aggregate private frame mismatch')
    frame,result,regions=region_layout
    frame=align(frame,16)
    b=bytearray(enter(fp,frame+(fp.variadic.EXTRA if proto.variadic else 0)))
    if proto.variadic:
        b.extend(fp.variadic.reg_save(frame,fp))
    if memory_return(proto.result):
        b.extend(store_word(fp,8,7,home(0)))
    elif result is not None:
        b.extend(b'\xb8\x00\x00\x00\x00')
        for i in range(chunks(proto.result)):
            b.extend(store_word(fp,8,0,offset(result,8*i)))
        b.extend(lea(fp,0,result)+store_word(fp,8,0,home(0)))
    start=int(isinstance(proto.result,Record))
    for i,(t,l,region) in enumerate(zip(proto.params,p.locations,regions),start):
        if region is None:
            b.extend(receive(fp,t,home(i),l))
        else:
            b.extend(receive(fp,t,region,l))
            b.extend(lea(fp,0,region)+store_word(fp,8,0,home(i)))
    if proto.variadic:
        b.extend(fp.variadic.start_offsets(frame,cursor_layout(proto,p),fp))
        b.extend(store_word(fp,8,0,home(len(normal)-1)))
    b.extend(reserve(fp,nplan,True))
    for i,(t,l) in enumerate(zip(normal,nplan.locations)):
        b.extend(send(fp,t,home(i),l))
    ref=len(b)+1;b.extend(b'\xe8\x00\x00\x00\x00')
    b.extend(reserve(fp,nplan,False))
    if memory_return(proto.result):
        b.extend(load_word(fp,8,0,home(0)))
    elif result is not None:
        b.extend(load_pieces(fp,proto.result,result,return_pieces(proto.result)))
    return bytes(b)+b'\xc9\xc3',ref

def encode_cursor_read(value):
    import ScalarFP as fp
    require(isinstance(value,Record),'cursor read requires record')
    cls=classes(value)
    overflow=(load_word(fp,8,8,(7,8))+copy_value(fp,value,(8,0),(6,0))+
              lea(fp,8,(8,chunks(value)*8))+store_word(fp,8,8,(7,8)))
    ret=b'\x48\x89\xf0\xc3'
    if cls is None:
        return overflow+ret,None
    bank=bytearray(load_word(fp,8,8,(7,16)))
    for i,kind in enumerate(cls):
        reg,step=(1,8) if kind=='gp' else (2,16)
        bank.extend(fp.mem(b'',int(width(value,i)==8),b'\x8b',0,8,0,index=reg))
        bank.extend(store_word(fp,width(value,i),0,(6,i*8)))
        bank.extend(bytes((0x48,0x83,0xc0+reg,step)))
    bank.extend(store_word(fp,4,1,(7,0))+store_word(fp,4,2,(7,4)))
    def check(count,modrm,limit,skip):
        require(0<=skip<=127,'cursor branch span')
        return bytes((0x81,modrm,limit,0,0,0,0x77,skip)) if count else b''
    fcheck=check(cls.count('sse'),0xfa,176-16*cls.count('sse'),len(bank)+2)
    gcheck=check(cls.count('gp'),0xf9,48-8*cls.count('gp'),len(fcheck)+len(bank)+2)
    require(len(overflow)<=127,'overflow branch span')
    return (load_word(fp,4,1,(7,0))+load_word(fp,4,2,(7,4))+gcheck+fcheck+bank+
            bytes((0xeb,len(overflow)))+overflow+ret),None

def parse_program(document):
    require(isinstance(document,dict) and 'functions' in document,'aggregate program shape')
    prototypes={};bridges=[]
    raw=document.get('aggregate_prototypes',[])
    require(isinstance(raw,list) and len(raw)<=MAX_OBJECTS,'aggregate prototype inventory')
    for item in raw:
        require(isinstance(item,dict) and set(item) in ({'name','params','result'},{'name','params','result','variadic'}),'aggregate prototype shape')
        name,params=item['name'],item['params']
        require(symbol_name(name) and name not in prototypes and isinstance(params,list) and len(params)<=254,
                'aggregate name/arity')
        require('variadic' not in item or item['variadic'] is True,'aggregate variadic flag must be true')
        prototypes[name]=Prototype(name,tuple(map(representation,params)),representation(item['result']),item.get('variadic',False))
    raw=document.get('aggregate_bridges',[])
    require(isinstance(raw,list) and len(raw)<=MAX_OBJECTS,'aggregate bridge inventory')
    seen=set()
    for item in raw:
        require(isinstance(item,dict) and item.get('role') in ('import','indirect','export','address','varimport','varindirect','varead'),'aggregate bridge role')
        role=item['role']
        varcall=role in ('varimport','varindirect')
        require(set(item)==({'role','name','prototype','body'} if role=='export' else {'role','name','prototype','tail'} if varcall else {'role','name','prototype'}),
                'aggregate bridge shape')
        name,proto=item['name'],item['prototype']
        require(symbol_name(name) and name not in seen and symbol_name(proto) and proto in prototypes,'bridge name/prototype')
        require(role!='export' or (name==proto and symbol_name(item['body'])),'invalid export name/body')
        spec=prototypes[proto]
        require(role not in ('import','indirect') or not spec.variadic,'fixed bridge with variadic prototype')
        require(not varcall or spec.variadic,'variadic bridge with fixed prototype')
        require(role!='varead' or isinstance(spec.result,Record),'cursor read requires record result witness')
        tail=item.get('tail',[])
        require(isinstance(tail,list) and len(spec.params)+len(tail)<=254,'aggregate variadic tail arity')
        seen.add(name);bridges.append(Bridge(role,name,proto,item.get('body'),tuple(map(representation,tail))))
    return prototypes,bridges

def compile_objects(document,route,enabled=True,packed_enabled=False,observation=None,allocate_vectors=True):
    import ScalarFP as fp
    require(enabled is True,'SSE2 scalar feature disabled')
    prototypes,bridges=parse_program(document)
    normal={k:v for k,v in document.items() if k not in ('aggregate_prototypes','aggregate_bridges')}
    # Raw prototypes reserve the full namespace, even if only used to
    # check an indirect call. They never become scalar declarations.
    ordinary=[]
    for key in ('functions','externals','globals'):
        rows=normal.get(key,[])
        require(isinstance(rows,list) and all(isinstance(x,dict) and symbol_name(x.get('name')) for x in rows),'ordinary inventory')
        ordinary.extend(x['name'] for x in rows)
    imports=[b for b in bridges if b.role!='export']
    names=ordinary+list(prototypes)+[b.name for b in imports]
    require(len(names)==len(set(names))<=MAX_OBJECTS,'duplicate or excessive aggregate symbol inventory')
    defined={f['name']:f for f in normal['functions']}
    for b in bridges:
        proto=prototypes[b.prototype]
        if b.role=='export':
            body=defined.get(b.body)
            require(body is not None and 'variadic' not in body and body.get('params')==list(export_params(proto)) and
                    body.get('result')==normal_result(proto),'aggregate export body contract')
    def bridge_params(b):
        if b.role=='address':return ()
        if b.role=='varead':return ('ptr','ptr')
        proto=call_shape(prototypes[b.prototype],b.tail)
        return normalized(proto,b.role in ('indirect','varindirect'))
    normal['externals']=list(normal.get('externals',[]))+[
        dict(name=b.name,params=list(bridge_params(b)),
             result='ptr' if b.role in ('address','varead') else normal_result(prototypes[b.prototype])) for b in imports]
    objects,contracts,signatures=route.compile_objects(normal,enabled,packed_enabled,observation,allocate_vectors)
    from GlobalLink import split_objects
    codes,_=split_objects(objects)
    total=sum(len(o.text) for o in codes)
    # Static linker verifies all actual code/data objects again; the bridge
    # manifest arities are source arities (hidden result pointer is not a
    # foreign source parameter).
    for b in bridges:
        proto=prototypes[b.prototype]
        addresses=()
        if b.role=='address':
            code=fp.mem(b'',1,b'\x8d',0,None,0,rip=True)+b'\xc3'
            refs=[(3,proto.name,2)];calls={};addresses=(proto.name,);arity=0
        elif b.role=='export':
            code,ref=encode_export(proto)
            calls={b.body:len(export_params(proto))}
            refs=[(ref,b.body)]
            arity=len(proto.params)
        elif b.role=='varead':
            code,ref=encode_cursor_read(proto.result)
            refs=[];calls={};arity=2
        else:
            code,ref=encode_import(proto,b.role in ('indirect','varindirect'),tail=b.tail if b.role in ('varimport','varindirect') else None)
            refs=[] if ref is None else [(ref,proto.name)]
            calls={} if ref is None else {proto.name:len(proto.params)}
            arity=len(bridge_params(b))
        total+=len(code)
        require(total<=MAX_TEXT,'aggregate module text limit')
        objects.append(fp.canonical_object(b.name,code,refs))
        contracts[b.name]=Contract(arity,calls,addresses)
    require(len(objects)<=MAX_OBJECTS,'aggregate object limit')
    return objects,contracts,signatures
