"""Portable canonical mixed ELF static linker.

Raw ELF text is trusted machine code, as in StaticLink. Verify envelope,
inventory, roles, relocation holes, patch values and all non-hole bytes.
No OS linker is used to produce the closed image. GNU link interoperability
is tested separately. The actual Monad writer/linker are independent.
"""
from dataclasses import dataclass
import struct
import StaticLink as sl
from StaticLink import require,LinkError
from GlobalData import DataObject,parse_data_object,MAX_DATA
import GOT

@dataclass(frozen=True)
class SegmentPlan:
    text_size:int
    ro_at:int
    ro_size:int
    rw_at:int
    rw_size:int
    rw_memory_size:int
    @property
    def text_end(self):return sl.PAGE+self.text_size
    @property
    def ro_end(self):return self.ro_at+self.ro_size
    @property
    def size(self):return self.rw_at+self.rw_size

@dataclass(frozen=True)
class Symbol:
    name:str
    address:int
    size:int
    role:str  # code/ro/rw

@dataclass(frozen=True)
class GlobalLayout:
    text:bytes
    ro:bytes
    rw:bytes
    plan:SegmentPlan
    symbols:tuple[Symbol,...]
    code_patches:tuple[tuple[int,int],...] # text-relative field, target
    data_patches:tuple[tuple[str,int,int],...] # lane, local field, absolute value
    @property
    def placements(self):return tuple((s.name,s.address-sl.BASE-sl.PAGE) for s in self.symbols if s.role=='code')
    @property
    def patches(self):return self.code_patches



def split_objects(raw_objects):
    codes=[];data=[]
    require(isinstance(raw_objects,(tuple,list)) and 0<len(raw_objects)<=sl.MAX_OBJECTS,'object count')
    for raw in raw_objects:
        require(isinstance(raw,bytes) and len(raw)>=64,'mixed object header')
        shoff=sl.EH.unpack_from(raw)[6]
        require(shoff>=64 and shoff+384==len(raw),'mixed object table')
        # A section kind is a dispatch hint only; the selected strict reader
        # validates every field and the appropriate symbol role.
        if sl.SH.unpack_from(raw,shoff+64)[2]==6:codes.append(sl.parse_object(raw))
        else:data.append(parse_data_object(raw))
    return codes,data


def segment_plan(text_size,ro_size,rw_size,rw_memory_size=None):
    if rw_memory_size is None:rw_memory_size=rw_size
    require(0<text_size<=sl.MAX_TEXT and 0<ro_size<=MAX_DATA and 0<=rw_size<=rw_memory_size<=MAX_DATA and
            rw_memory_size>0,'global segment size')
    ro_at=sl.align(sl.PAGE+text_size,sl.PAGE)
    rw_at=sl.align(ro_at+ro_size,sl.PAGE)
    return SegmentPlan(text_size,ro_at,ro_size,rw_at,rw_size,rw_memory_size)


def audit_lane(objects,content,placements,memory,writable):
    # Independent replay verifies exact object order, alignment and gaps.
    if not objects:return content==b'\0' and not placements and memory==1
    if len(placements)!=len(objects) or not 0<memory<=MAX_DATA:return False
    file_end=cursor=0;zero_seen=False
    for obj,(actual,at) in zip(objects,placements):
        if actual!=obj or obj.writable!=writable or at!=sl.align(cursor,obj.alignment):return False
        end=at+obj.size
        if not 0<obj.size or end>memory:return False
        if obj.zero:
            if not writable or obj.content or obj.references or at<len(content):return False
            zero_seen=True
        else:
            if zero_seen or file_end!=cursor or end>len(content):return False
            if any(content[cursor:at]) or content[at:end]!=obj.content:return False
            file_end=end
        cursor=end
    return cursor==memory and file_end==len(content)

def place_lane(objects,writable):
    content=bytearray();placements=[]
    ordered=[obj for obj in objects if not obj.zero]+[obj for obj in objects if obj.zero]
    for obj in ordered:
        if obj.zero:continue
        at=sl.align(len(content),obj.alignment)
        require(at+obj.size<=MAX_DATA,'data lane size')
        content.extend(bytes(at-len(content)))
        content.extend(obj.content);placements.append((obj,at))
    cursor=len(content)
    for obj in ordered:
        if not obj.zero:continue
        at=sl.align(cursor,obj.alignment);cursor=at+obj.size
        require(cursor<=MAX_DATA,'zero-fill lane size')
        placements.append((obj,at))
    if not ordered:content.extend(b'\0');cursor=1
    require(audit_lane(ordered,bytes(content),placements,cursor,writable),'data lane placement audit')
    return bytes(content),placements,cursor


def prepare(codes,data,entry,contracts):
    require(codes and (data or GOT.requests(codes)) and len(codes)+len(data)<=sl.MAX_OBJECTS,'mixed provider count')
    require(not any(obj.tls for obj in data),'closed TLS requires a thread pointer runtime')
    names=[obj.name for obj in (*codes,*data)]
    require(len(names)==len(set(names)),'duplicate code/data symbol')
    code_names={obj.name for obj in codes}
    all_names=set(names)
    require(set(contracts)==code_names,'function ABI inventory')
    require(entry in code_names and contracts[entry].arity==0,'missing/nonzero-arity entry')
    text=bytearray(sl.START)
    code_positions={}
    for obj in codes:
        refs=tuple(map(sl.reference_parts,obj.references))
        contract=contracts[obj.name]
        require(not contract.tls and not contract.tls_ie and not contract.tls_gd and all(kind not in (19,22,23) for _,_,kind in refs),'closed TLS requires a thread pointer runtime')
        require(set(contract.calls)=={name for _,name,kind in refs if kind==4},'function call inventory')
        require(set(contract.addresses)=={name for _,name,kind in refs if kind==2},'function address inventory')
        require(set(contract.got)=={name for _,name,kind in refs if kind==9},'GOT reference inventory')
        require((set(contract.addresses)|set(contract.got))<=all_names,'unresolved address')
        for target,arity in contract.calls.items():
            require(target in code_names,'direct call requires function provider')
            require(contracts[target].arity==arity,'call arity mismatch')
        at=sl.align(len(text),16)
        require(at+len(obj.text)<=sl.MAX_TEXT,'text limit')
        code_positions[obj.name]=at
        text.extend(b'\xcc'*(at-len(text)));text.extend(obj.text)
    require(all(name in all_names for obj in data for _,name,_ in obj.references),'unresolved absolute data target')
    data=[*data,*GOT.cells(codes,all_names)]
    ro,ro_placements,_=place_lane([obj for obj in data if not obj.writable],False)
    rw,rw_placements,rw_memory=place_lane([obj for obj in data if obj.writable],True)
    plan=segment_plan(len(text),len(ro),len(rw),rw_memory)
    symbols={}
    for obj in codes:
        symbols[obj.name]=Symbol(obj.name,sl.BASE+sl.PAGE+code_positions[obj.name],len(obj.text),'code')
    for lane,placements,offset in (('ro',ro_placements,plan.ro_at),('rw',rw_placements,plan.rw_at)):
        for obj,at in placements:
            symbols[obj.name]=Symbol(obj.name,sl.BASE+offset+at,obj.size,lane)
    code_patches=[(1,code_positions[entry])]
    for obj in codes:
        code_patches.extend((code_positions[obj.name]+at,symbols[GOT.target(kind,name)].address-sl.BASE-sl.PAGE)
                            for at,name,kind in map(sl.reference_parts,obj.references))
    data_patches=[]
    for lane,placements in (('ro',ro_placements),('rw',rw_placements)):
        for obj,base in placements:
            for at,name,addend in obj.references:
                require(name in symbols,'unresolved absolute data target')
                target=symbols[name]
                require(addend==0 if target.role=='code' else 0<=addend<target.size,'absolute target addend')
                data_patches.append((lane,base+at,target.address+addend))
    return GlobalLayout(bytes(text),ro,rw,plan,tuple(symbols.values()),tuple(code_patches),tuple(data_patches))


def ph_load(flags,offset,size,memory=None):
    address=sl.BASE+offset
    return sl.PH.pack(1,flags,offset,address,address,size,size if memory is None else memory,sl.PAGE)


def encode_image(text,ro,rw,rw_memory_size=None):
    plan=segment_plan(len(text),len(ro),len(rw),rw_memory_size)
    header=sl.EH.pack(sl.IDENT,2,62,1,sl.BASE+sl.PAGE,64,0,0,64,56,4,0,0,0)
    phdrs=ph_load(5,0,plan.text_end)+ph_load(4,plan.ro_at,plan.ro_size)+ph_load(6,plan.rw_at,plan.rw_size,plan.rw_memory_size)
    stack=sl.PH.pack(0x6474e551,6,0,0,0,0,0,16)
    return ((header+phdrs+stack).ljust(sl.PAGE,b'\0')+text).ljust(plan.ro_at,b'\0')+ro+bytes(plan.rw_at-plan.ro_end)+rw


def read_image(image,plan):
    require(isinstance(image,bytes) and len(image)==plan.size,'mixed image length')
    require(sl.EH.unpack_from(image)==(sl.IDENT,2,62,1,sl.BASE+sl.PAGE,64,0,0,64,56,4,0,0,0),'mixed ELF header')
    for at,flags,off,size in ((64,5,0,plan.text_end),(120,4,plan.ro_at,plan.ro_size),(176,6,plan.rw_at,plan.rw_size)):
        addr=sl.BASE+off
        memory=plan.rw_memory_size if flags==6 else size
        require(sl.PH.unpack_from(image,at)==(1,flags,off,addr,addr,size,memory,sl.PAGE),'mixed load metadata or permissions')
    require(sl.PH.unpack_from(image,232)==(0x6474e551,6,0,0,0,0,0,16),'mixed stack permissions')
    require(not any(image[288:sl.PAGE]) and not any(image[plan.text_end:plan.ro_at]) and
            not any(image[plan.ro_end:plan.rw_at]),'mixed image padding')
    return image[sl.PAGE:plan.text_end],image[plan.ro_at:plan.ro_end],image[plan.rw_at:]


def verify_global_executable(codes,data,entry,contracts,image):
    if any(obj.tls for obj in data):
        import TLSLink
        return TLSLink.verify(codes,data,entry,contracts,image)
    layout=prepare(codes,data,entry,contracts)
    text,ro,rw=read_image(image,layout.plan)
    masked=bytearray(text)
    for at,target in layout.code_patches:
        require(at+4+int.from_bytes(text[at:at+4],'little',signed=True)==target,'PC32/PLT32 readback')
        masked[at:at+4]=bytes(4)
    require(bytes(masked)==layout.text,'text outside relocation changed')
    lanes={'ro':bytearray(ro),'rw':bytearray(rw)}
    for lane,at,address in layout.data_patches:
        require(int.from_bytes(lanes[lane][at:at+8],'little')==address,'absolute64 readback')
        lanes[lane][at:at+8]=bytes(8)
    require(lanes['ro']==layout.ro and lanes['rw']==layout.rw,'data outside relocation changed')


def link_global_objects(raw_objects,entry,contracts):
    codes,data=split_objects(raw_objects)
    if any(obj.tls for obj in data):
        import TLSLink
        return TLSLink.link(codes,data,entry,contracts)
    layout=prepare(codes,data,entry,contracts)
    text=bytearray(layout.text)
    for at,target in layout.code_patches:
        delta=target-(at+4)
        require(-(1<<31)<=delta<1<<31,'PC32 overflow')
        struct.pack_into('<i',text,at,delta)
    lanes={'ro':bytearray(layout.ro),'rw':bytearray(layout.rw)}
    for lane,at,address in layout.data_patches:
        require(0<=address<1<<64,'absolute64 overflow')
        struct.pack_into('<Q',lanes[lane],at,address)
    image=encode_image(bytes(text),bytes(lanes['ro']),bytes(lanes['rw']),layout.plan.rw_memory_size)
    verify_global_executable(codes,data,entry,contracts,image)
    return image,layout
