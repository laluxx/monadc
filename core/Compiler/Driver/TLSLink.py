"""Canonical freestanding Linux AMD64 local-exec TLS image reference.

The OS maps ordinary RX/R/RW and a separate read-only template. The
initial thread gets a zero-backed block and a minimal 64-byte TCB;
startup clones the initialized prefix, sets FS:0 to self, installs FS
with arch_prctl, and calls the entry only on success. No libc, DTV,
thread creation or dynamic TLS is implied.
"""
from dataclasses import dataclass,replace
import struct
import StaticLink as sl
import GlobalLink as gl
import TLSLayout as tls
import GOT
import TLSRelax
from GlobalData import MAX_DATA
from StaticLink import require,LinkError

TCB_SIZE=64
MAX_RW_MEMORY=2*MAX_DATA+sl.PAGE+TCB_SIZE
PHNUM=6
HEADER_SIZE=64+56*PHNUM
# Fixed startup offsets: 2 template, 12 runtime, 21 copy count, 30 TP.
# The return path skips exactly the 16-byte call/exit/UD2 tail on failure.
PREFIX=bytes.fromhex(
    '48be 0000000000000000 48bf 0000000000000000 '
    'b9 00000000 fc f3a4 48be 0000000000000000 '
    '488936 b89e000000 bf02100000 0f05 4885c0 7510')
FAIL=bytes.fromhex('bf7f000000 b83c000000 0f05 0f0b')
START=PREFIX+sl.START+FAIL
ENTRY_PATCH=len(PREFIX)+1
assert len(PREFIX)==58 and len(START)==88 and ENTRY_PATCH==59

@dataclass(frozen=True)
class ImagePlan:
    ordinary:gl.SegmentPlan
    plan:gl.SegmentPlan
    template_at:int
    template_address:int
    template_file:int
    template_memory:int
    alignment:int
    block_address:int
    tp:int

    @property
    def template_physical(self):return max(1,self.template_file)
    @property
    def size(self):return self.template_at+self.template_physical

@dataclass(frozen=True)
class Layout:
    text:bytes
    ro:bytes
    rw:bytes
    image:ImagePlan
    template:tls.Template
    symbols:tuple[gl.Symbol,...]
    code_patches:tuple[tuple[int,int],...]
    tls_patches:tuple[tuple[int,str,int],...]
    data_patches:tuple[tuple[str,int,int],...]

    @property
    def plan(self):return self.image.plan
    @property
    def placements(self):return tuple((s.name,s.address-sl.BASE-sl.PAGE) for s in self.symbols if s.role=='code')
    @property
    def patches(self):return self.code_patches+self.tls_patches

def plan_image(ordinary,template):
    require(0<template.memory<=MAX_DATA and 0<=len(template.content)<=template.memory and
            template.alignment in (1,2,4,8,16,32,64,128,256,512,1024,2048,4096) and
            template.block_size==sl.align(template.memory,template.alignment),'invalid TLS geometry')
    # The TCB is 16-byte aligned, even when p_align is smaller. Moving
    # the whole runtime block (not rounding its size again) preserves the
    # exact GNU Variant II local-exec displacements.
    tp=sl.align(sl.BASE+ordinary.rw_at+ordinary.rw_memory_size+template.block_size,max(16,template.alignment))
    block=tp-template.block_size
    memory=tp+TCB_SIZE-sl.BASE-ordinary.rw_at
    require(memory<=MAX_RW_MEMORY,'combined TLS/RW memory limit')
    extended=replace(ordinary,rw_memory_size=memory)
    template_at=sl.align(ordinary.rw_at+max(1,ordinary.rw_size),sl.PAGE)
    template_address=sl.align(sl.BASE+ordinary.rw_at+memory,sl.PAGE)
    image=ImagePlan(ordinary,extended,template_at,template_address,len(template.content),
                    template.memory,template.alignment,block,tp)
    require(audit_geometry(image,template),'TLS image geometry audit')
    return image

def audit_geometry(image,template):
    p=image.plan;o=image.ordinary
    block=image.block_address;tp=image.tp
    expected=gl.segment_plan(o.text_size,o.ro_size,o.rw_size,o.rw_memory_size)
    if o!=expected or p!=replace(o,rw_memory_size=tp+TCB_SIZE-sl.BASE-o.rw_at):return False
    if not (image.template_file==len(template.content)<=template.memory==image.template_memory and
            image.alignment==template.alignment and block+template.block_size==tp and
            tp%max(16,template.alignment)==0 and block%template.alignment==0):return False
    end=sl.BASE+o.rw_at+o.rw_memory_size
    if not (end<=block<end+max(16,template.alignment) and
            block>=sl.BASE+p.rw_at+p.rw_size and
            p.rw_memory_size<=MAX_RW_MEMORY):return False
    if image.template_at!=sl.align(o.rw_at+max(1,o.rw_size),sl.PAGE):return False
    if image.template_address!=sl.align(sl.BASE+p.rw_at+p.rw_memory_size,sl.PAGE):return False
    return image.template_at>=o.size and image.template_address>=tp+TCB_SIZE

def startup(image):
    bytes_=bytearray(START)
    for at,value,width in ((2,image.template_address,8),(12,image.block_address,8),
                           (21,image.template_file,4),(30,image.tp,8)):
        bytes_[at:at+width]=value.to_bytes(width,'little')
    return bytes(bytes_)

def check_startup(image,entry,text):
    require(len(text)>=len(START),'TLS startup truncated')
    fields=((2,8,image.template_address),(12,8,image.block_address),(21,4,image.template_file),(30,8,image.tp))
    masked=bytearray(text[:len(START)])
    for at,width,value in fields:
        require(int.from_bytes(text[at:at+width],'little')==value,'TLS startup immediate')
        masked[at:at+width]=bytes(width)
    require(text[ENTRY_PATCH-1]==0xe8 and ENTRY_PATCH+4+int.from_bytes(text[ENTRY_PATCH:ENTRY_PATCH+4],'little',signed=True)==entry,'TLS startup entry')
    masked[ENTRY_PATCH:ENTRY_PATCH+4]=bytes(4)
    require(bytes(masked)==START,'TLS startup opcode/control-flow corruption')

def prepare(codes,data,entry,contracts):
    require(codes and data and len(codes)+len(data)<=sl.MAX_OBJECTS,'TLS mixed provider count')
    names=[obj.name for obj in (*codes,*data)]
    require(len(names)==len(set(names)),'duplicate TLS/code/data symbol')
    code_names={obj.name for obj in codes}
    local=[obj for obj in data if obj.tls]
    ordinary=[obj for obj in data if not obj.tls]
    local_names={obj.name for obj in local}
    ordinary_names=code_names|{obj.name for obj in ordinary}
    template=tls.plan(local)
    require(set(contracts)==code_names and entry in code_names and contracts[entry].arity==0,'TLS entry/contract inventory')
    codes,contracts=TLSRelax.relax(codes,contracts,set(names))
    text=bytearray(START)
    positions={}
    for obj in codes:
        refs=tuple(map(sl.reference_parts,obj.references));contract=contracts[obj.name]
        require(set(contract.calls)=={name for _,name,kind in refs if kind==4},'function call inventory')
        require(set(contract.addresses)=={name for _,name,kind in refs if kind==2},'function address inventory')
        require(set(contract.tls)=={name for _,name,kind in refs if kind==23},'TLS reference inventory')
        require(set(contract.got)=={name for _,name,kind in refs if kind==9},'GOT reference inventory')
        require(set(contract.tls_ie)=={name for _,name,kind in refs if kind==22},'TLS IE reference inventory')
        require((set(contract.tls)|set(contract.tls_ie))<=local_names and (set(contract.addresses)|set(contract.got))<=ordinary_names,'unresolved or wrong storage role')
        for target,arity in contract.calls.items():
            require(target in code_names and contracts[target].arity==arity,'wrong call provider/arity')
        at=sl.align(len(text),16);require(at+len(obj.text)<=sl.MAX_TEXT,'TLS text limit')
        positions[obj.name]=at
        text.extend(b'\xcc'*(at-len(text)));text.extend(obj.text)
    require(all(name in ordinary_names for obj in ordinary for _,name,_ in obj.references),'absolute64 target is missing or TLS')
    ordinary.extend(GOT.cells(codes,set(names),lambda name:tls.offset(template,name)))
    ro,ro_placements,_=gl.place_lane([obj for obj in ordinary if not obj.writable],False)
    rw,rw_placements,rw_memory=gl.place_lane([obj for obj in ordinary if obj.writable],True)
    base=gl.segment_plan(len(text),len(ro),len(rw),rw_memory)
    image=plan_image(base,template)
    text[:len(START)]=startup(image)
    symbols={obj.name:gl.Symbol(obj.name,sl.BASE+sl.PAGE+positions[obj.name],len(obj.text),'code') for obj in codes}
    for lane,placements,off in (('ro',ro_placements,base.ro_at),('rw',rw_placements,base.rw_at)):
        for obj,at in placements:symbols[obj.name]=gl.Symbol(obj.name,sl.BASE+off+at,obj.size,lane)
    ordinary_patches=[(ENTRY_PATCH,positions[entry])];tls_patches=[]
    for obj in codes:
        for at,name,kind in map(sl.reference_parts,obj.references):
            if kind==23:tls_patches.append((positions[obj.name]+at,name,23))
            else:ordinary_patches.append((positions[obj.name]+at,symbols[GOT.target(kind,name)].address-sl.BASE-sl.PAGE))
    data_patches=[]
    for lane,placements in (('ro',ro_placements),('rw',rw_placements)):
        for obj,base_at in placements:
            for at,name,addend in obj.references:
                require(name in symbols,'absolute64 target is missing or TLS')
                sym=symbols[name]
                require(addend==0 if sym.role=='code' else 0<=addend<sym.size,'absolute target addend')
                data_patches.append((lane,base_at+at,sym.address+addend))
    return Layout(bytes(text),ro,rw,image,template,tuple(symbols.values()),tuple(ordinary_patches),tuple(tls_patches),tuple(data_patches))

def header(image):
    p=image.plan;at=image.template_at;va=image.template_address;physical=image.template_physical
    eh=sl.EH.pack(sl.IDENT,2,62,1,sl.BASE+sl.PAGE,64,0,0,64,56,PHNUM,0,0,0)
    return (eh+gl.ph_load(5,0,p.text_end)+gl.ph_load(4,p.ro_at,p.ro_size)+
            gl.ph_load(6,p.rw_at,p.rw_size,p.rw_memory_size)+
            sl.PH.pack(1,4,at,va,va,physical,physical,sl.PAGE)+
            sl.PH.pack(0x6474e551,6,0,0,0,0,0,16)+
            sl.PH.pack(7,4,at,va,va,image.template_file,image.template_memory,image.alignment))

def encode(layout,text,ro,rw):
    image=layout.image;p=image.plan;template=layout.template.content or b'\0'
    require(len(text)==p.text_size and len(ro)==p.ro_size and len(rw)==p.rw_size,'TLS payload extent')
    return ((header(image).ljust(sl.PAGE,b'\0')+text).ljust(p.ro_at,b'\0')+ro+
            bytes(p.rw_at-p.ro_end)+rw+bytes(image.template_at-p.size)+template)

def read_image(image,layout):
    geometry=layout.image;p=geometry.plan
    require(isinstance(image,bytes) and len(image)==geometry.size,'TLS executable length')
    require(sl.EH.unpack_from(image)==(sl.IDENT,2,62,1,sl.BASE+sl.PAGE,64,0,0,64,56,PHNUM,0,0,0),'TLS ELF header')
    at=geometry.template_at;va=geometry.template_address;n=geometry.template_physical
    # Inspect all six headers separately; do not call the serializer.
    expected=((1,5,0,sl.BASE,sl.BASE,p.text_end,p.text_end,sl.PAGE),
              (1,4,p.ro_at,sl.BASE+p.ro_at,sl.BASE+p.ro_at,p.ro_size,p.ro_size,sl.PAGE),
              (1,6,p.rw_at,sl.BASE+p.rw_at,sl.BASE+p.rw_at,p.rw_size,p.rw_memory_size,sl.PAGE),
              (1,4,at,va,va,n,n,sl.PAGE),(0x6474e551,6,0,0,0,0,0,16),
              (7,4,at,va,va,geometry.template_file,geometry.template_memory,geometry.alignment))
    require(tuple(sl.PH.unpack_from(image,64+56*i) for i in range(PHNUM))==expected,'TLS program headers')
    require(not any(image[HEADER_SIZE:sl.PAGE]) and not any(image[p.text_end:p.ro_at]) and
            not any(image[p.ro_end:p.rw_at]) and not any(image[p.size:at]),'TLS segment padding')
    require(image[at:]==(layout.template.content or b'\0'),'TLS immutable template bytes')
    return image[sl.PAGE:p.text_end],image[p.ro_at:p.ro_end],image[p.rw_at:p.size]

def verify(codes,data,entry,contracts,image):
    layout=prepare(codes,data,entry,contracts)
    text,ro,rw=read_image(image,layout)
    check_startup(layout.image,layout.code_patches[0][1],text)
    masked=bytearray(text)
    for at,target in layout.code_patches:
        require(at+4+int.from_bytes(text[at:at+4],'little',signed=True)==target,'TLS image PC32/PLT32 readback')
        masked[at:at+4]=bytes(4)
    for ref in layout.tls_patches:
        require(tls.check(layout.template,ref,text),'TPOFF32 readback')
        masked[ref[0]:ref[0]+4]=bytes(4)
    require(bytes(masked)==layout.text,'TLS image text outside authorized patch changed')
    lanes={'ro':bytearray(ro),'rw':bytearray(rw)}
    for lane,at,address in layout.data_patches:
        require(int.from_bytes(lanes[lane][at:at+8],'little')==address,'TLS image absolute64 readback')
        lanes[lane][at:at+8]=bytes(8)
    require(lanes['ro']==layout.ro and lanes['rw']==layout.rw,'TLS image data outside relocation changed')

def link(codes,data,entry,contracts):
    layout=prepare(codes,data,entry,contracts)
    text=bytearray(layout.text)
    for at,target in layout.code_patches:
        delta=target-(at+4);require(-(1<<31)<=delta<1<<31,'TLS image PC32 overflow')
        struct.pack_into('<i',text,at,delta)
    for ref in layout.tls_patches:
        text=bytearray(tls.patch(layout.template,ref,bytes(text)))
    lanes={'ro':bytearray(layout.ro),'rw':bytearray(layout.rw)}
    for lane,at,address in layout.data_patches:struct.pack_into('<Q',lanes[lane],at,address)
    image=encode(layout,bytes(text),bytes(lanes['ro']),bytes(lanes['rw']))
    verify(codes,data,entry,contracts,image)
    return image,layout
