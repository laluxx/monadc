"""Cycle 55–60 reference: named globals, TLS and canonical data ET_REL.
The Monad source has its own independent implementation. This module is
an executable reference for its supported representations and envelope.
"""
from dataclasses import dataclass
import VariadicABI as variadic
import struct
import StaticLink as sl
from StaticLink import require, LinkError

ADDR=('gaddr','tlsaddr','gotaddr','tlsieaddr','tlsgdaddr')
LOAD=('gload','tlsload','gotload','tlsieload','tlsgdload')
STORE=('gstore','tlsstore','gotstore','tlsiestore','tlsgdstore')
OPS=ADDR+LOAD+STORE
MAX_DATA=16*1024**2
MAX_FIELDS=4096
ALIGNMENTS=tuple(1<<n for n in range(13))

@dataclass(frozen=True)
class GlobalSpec:
    representation:str | None
    writable:bool
    size:int
    alignment:int
    tls:bool=False

@dataclass(frozen=True)
class DataObject:
    name:str
    writable:bool
    alignment:int
    content:bytes
    references:tuple[tuple[int,str,int],...]
    zero_size:int=0
    tls:bool=False

    @property
    def size(self):return self.zero_size or len(self.content)

    @property
    def zero(self):return self.zero_size!=0


def spec(decl,packed_enabled):
    import ScalarFP as fp
    tls=decl.get('tls',False)
    require('tls' not in decl or (tls is True and decl['writable'] is True),'TLS requires explicit writable storage')
    if 'size' in decl:
        size,alignment=decl['size'],decl['alignment']
        require(type(decl['writable']) is bool and type(size) is int and 0<size<=MAX_DATA and
                type(alignment) is int and alignment in ALIGNMENTS,'storage size/alignment/permissions')
        return GlobalSpec(None,decl['writable'],size,alignment,tls)
    t=decl['type']
    require(isinstance(t,str) and t in fp.TYPES and type(decl['writable']) is bool,
            'data representation or permissions')
    require(packed_enabled or t not in (*fp.packed.SHAPES,*fp.wide.TYPES),'packed global feature disabled')
    return GlobalSpec(t,decl['writable'],fp.WIDTHS[t],fp.WIDTHS[t],tls)


def add_globals(document,signatures,packed_enabled):
    """Populate distinct storage contracts before admitting function bodies.
    Initializer resolution follows full function/global inventory collection.
    """
    import ScalarFP as fp
    globals_=document.get('globals',[])
    require(isinstance(globals_,list) and len(globals_)<=sl.MAX_OBJECTS,'global count')
    for decl in globals_:
        require(isinstance(decl,dict) and (set(decl)-{'tls'}) in ({'name','type','writable','init'},
                {'name','size','alignment','writable','init'}),'global definition shape')
        name=decl['name']
        require(sl.symbol_name(name) and name not in signatures,'duplicate/invalid global name')
        signatures[name]=spec(decl,packed_enabled)
    return signatures


def check_expr(expr,params,locals_,signatures):
    import ScalarFP as fp
    op=expr['op']
    fields=('op','target') if op in ADDR else ('op','target','type') if op in LOAD else ('op','target','type','value')
    fp.record(expr,fields,op)
    name=expr['target']
    require(sl.symbol_name(name) and isinstance(signatures.get(name),GlobalSpec),'missing data symbol')
    storage=signatures[name]
    if op.startswith('tlsgd'):require(sl.TLS_RESOLVER not in signatures,'reserved TLS resolver declaration')
    require(storage.tls==op.startswith('tls'),'TLS/ordinary storage role mismatch')
    if op in ADDR:return 'ptr'
    require(storage.representation is not None and expr['type']==storage.representation,'global representation mismatch')
    if op in LOAD:return storage.representation
    require(storage.writable,'read-only global')
    require(fp.lookup(expr['value'],params,locals_)==storage.representation,'global store type mismatch')
    return 'ptr'


def initializer(definition,signatures):
    import ScalarFP as fp
    name=definition['name']; storage=signatures[name];t=storage.representation;width=storage.size
    init=definition['init']
    require(isinstance(init,dict),'global initializer shape')
    keys=set(init)
    if keys=={'zero'}:
        require(init['zero'] is True and storage.writable,'NOBITS requires explicit zero and writable storage')
        return b'',()
    if t is None:
        require(keys in ({'bytes'},{'bytes','relocations'}),'raw storage initializer shape')
        raw=init['bytes'];fields=init.get('relocations',[])
        require(isinstance(raw,list) and len(raw)==width and all(type(b) is int and 0<=b<=255 for b in raw),
                'raw storage byte extent')
        require(isinstance(fields,list) and len(fields)<=min(width//8,MAX_FIELDS),'raw relocation inventory')
        require(not storage.tls or not fields,'TLS initializer relocations unsupported')
        refs=[]
        for field in fields:
            require(isinstance(field,dict) and set(field) in ({'at','function'},{'at','data','offset'}),'raw pointer field shape')
            at=field['at']
            if 'function' in field:
                target=field['function']
                require(sl.symbol_name(target) and variadic.function_signature(signatures.get(target)),'missing function initializer target')
                refs.append((at,target,0))
            else:
                target,offset=field['data'],field['offset']
                require(sl.symbol_name(target) and isinstance(signatures.get(target),GlobalSpec) and not signatures[target].tls,'missing ordinary data initializer target')
                require(type(offset) is int and 0<=offset<signatures[target].size,'global initializer offset')
                refs.append((at,target,offset))
        content=bytes(raw)
        valid_shape(name,storage.writable,storage.alignment,content,refs)
        return content,tuple(refs)
    if keys=={'bits'}:
        value=init['bits']
        require(type(value) is int and 0<=value<1<<(width*8),'global initial bit width')
        require(t!='ptr' or value==0,'non-null pointer bits')
        return value.to_bytes(width,'little'),()
    require(not storage.tls,'TLS initializer relocations unsupported')
    require(t=='ptr','address initializer requires ptr')
    if keys=={'function'}:
        target=init['function']
        require(sl.symbol_name(target) and variadic.function_signature(signatures.get(target)),'missing function initializer target')
        return bytes(8),((0,target,0),)
    require(keys=={'data','offset'},'invalid address initializer')
    target,offset=init['data'],init['offset']
    require(sl.symbol_name(target) and isinstance(signatures.get(target),GlobalSpec) and not signatures[target].tls,'missing ordinary data initializer target')
    require(type(offset) is int and 0<=offset<signatures[target].size,'global initializer offset')
    return bytes(8),((0,target,offset),)


def validate_initializers(document,signatures):
    for definition in document.get('globals',[]):initializer(definition,signatures)


def compile_data_objects(document,signatures):
    import ScalarFP as fp
    result=[]
    for definition in document.get('globals',[]):
        content,refs=initializer(definition,signatures)
        storage=signatures[definition['name']]
        result.append(data_object(definition['name'],storage.writable,storage.alignment,content,refs,
                                  zero_size=storage.size if 'zero' in definition['init'] else 0,tls=storage.tls))
    return result


def emit(expr,address,code,refs,mode):
    import ScalarFP as fp
    from PointerMemory import read,write
    op=expr['op']
    if op.startswith('tlsgd'):
        # The enclosing canonical frame is 16-byte aligned at the call.
        # All values crossing the resolver are in physical homes.
        refs.extend(((len(code)+4,expr['target'],19),(len(code)+12,sl.TLS_RESOLVER)))
        code.extend(sl.TLS_GD_BYTES)
    else:
        kind=22 if op.startswith('tlsie') else 23 if op.startswith('tls') else 9 if op.startswith('got') else 2
        prefix=sl.reference_prefix(kind)
        refs.append((len(code)+len(prefix),expr['target'],kind))
        code.extend(prefix+bytes(4))
    if op in LOAD:code.extend(read(expr['type'],mode))
    if op in STORE:code.extend(write(expr['type'],address(expr['value']),mode))


def section_names(writable,zero=False,tls=False):
    section=(b'.tbss' if zero else b'.tdata') if tls else b'.bss' if zero else b'.data' if writable else b'.rodata'
    strings=b'\0'+section+b'\0.rela'+section+b'\0.symtab\0.strtab\0.shstrtab\0'
    return strings,tuple(strings.index(name+b'\0') for name in (section,b'.rela'+section,b'.symtab',b'.strtab',b'.shstrtab'))


def section_specs(writable,alignment,zero=False,tls=False):
    return ((8 if zero else 1,1027 if tls else 3 if writable else 2,0,0,alignment,0),(4,0,3,1,8,24),
            (2,0,4,2,8,24),(3,0,0,0,1,0),(3,0,0,0,1,0))


def referenced_names(refs,owner):
    # Same last-occurrence stable deduplication as the native data writer.
    return list(reversed(list(dict.fromkeys(target for _,target,_ in reversed(refs) if target!=owner))))


def valid_shape(name,writable,alignment,content,refs,zero_size=0,tls=False):
    require(type(tls) is bool and (not tls or (writable and not refs)),'TLS data shape')
    require(sl.symbol_name(name) and type(writable) is bool and type(alignment) is int and alignment in ALIGNMENTS,
            'invalid data symbol or alignment')
    require(type(zero_size) is int and 0<=zero_size<=MAX_DATA,'zero storage extent')
    require(isinstance(content,bytes),'data bytes')
    if zero_size:
        require(writable and not content and not refs,'NOBITS payload/relocations/permissions')
    else:
        require(0<len(content)<=MAX_DATA,'data extent')
    require(all(isinstance(ref,(tuple,list)) and len(ref)==3 for ref in refs),'data relocation shape')
    require(all(type(ref[0]) is int and sl.symbol_name(ref[1]) and type(ref[2]) is int for ref in refs),
            'data relocation field type')
    previous=0
    for at,target,addend in sorted(refs,key=lambda x:x[0]):
        require(type(at) is int and type(addend) is int and sl.symbol_name(target) and
                0<=addend<1<<63 and alignment>=8 and at%8==0 and at>=previous and
                at+8<=len(content) and content[at:at+8]==bytes(8),'invalid absolute64 relocation')
        previous=at+8


def data_object(name,writable,alignment,content,refs=(),zero_size=0,tls=False):
    refs=tuple(refs)
    valid_shape(name,writable,alignment,content,refs,zero_size,tls)
    size=zero_size or len(content)
    refs=tuple(tuple(ref) for ref in refs)
    names=[name,*referenced_names(refs,name)]
    strings=bytearray(b'\0')
    symtab=bytearray(24)+sl.SYM.pack(0,3,0,1,0,0)
    for i,symbol in enumerate(names):
        symtab+=sl.SYM.pack(len(strings),(22 if tls else 17) if i==0 else 16,0,int(i==0),0,size if i==0 else 0)
        strings+=symbol.encode('ascii')+b'\0'
    rela=b''.join(sl.RELA.pack(at,((names.index(target)+2)<<32)|1,addend) for at,target,addend in refs)
    shstr,names_at=section_names(writable,bool(zero_size),tls)
    result=bytearray(64)
    headers=bytearray(64)
    for at,payload,spec_ in zip(names_at,(content,rela,symtab,strings,shstr),section_specs(writable,alignment,bool(zero_size),tls)):
        kind,flags,link,info,boundary,entsize=spec_
        result.extend(bytes(sl.align(len(result),boundary)-len(result)))
        off=len(result);result.extend(payload)
        headers+=sl.SH.pack(at,kind,flags,0,off,zero_size if kind==8 else len(payload),link,info,boundary,entsize)
    result.extend(bytes(sl.align(len(result),8)-len(result)))
    shoff=len(result);result.extend(headers)
    result[:64]=sl.EH.pack(sl.IDENT,1,62,1,0,0,shoff,0,64,0,0,64,6,5)
    raw=bytes(result)
    require(parse_data_object(raw)==DataObject(name,writable,alignment,content,refs,zero_size,tls),'data-object roundtrip')
    return raw


def parse_data_object(raw):
    require(isinstance(raw,bytes) and 64<=len(raw)<=sl.MAX_OBJECT_BYTES,'data object size')
    shoff=sl.EH.unpack_from(raw)[6]
    require(sl.EH.unpack_from(raw)==(sl.IDENT,1,62,1,0,0,shoff,0,64,0,0,64,6,5),'data ELF header')
    require(shoff>=64 and shoff%8==0 and shoff+384==len(raw),'data section table bounds')
    sections=[sl.SH.unpack_from(raw,shoff+64*i) for i in range(6)]
    require(sections[0]==(0,)*10,'non-null section zero')
    flags=sections[1][2];alignment=sections[1][8];zero=sections[1][1]==8
    zero_size=sections[1][5] if zero else 0
    require(not zero or (flags in (3,1027) and 0<zero_size<=MAX_DATA),'NOBITS metadata')
    require(flags in (2,3,1027) and alignment in ALIGNMENTS,'data section flags/alignment')
    tls=flags==1027
    writable=flags in (3,1027)
    shstr,offsets=section_names(writable,zero,tls)
    end=64;payloads=[]
    for name,spec_,record in zip(offsets,section_specs(writable,alignment,zero,tls),sections[1:]):
        kind,fl,link,info,boundary,entsize=spec_
        off,size=record[4:6]
        require(record==(name,kind,fl,0,off,size,link,info,boundary,entsize),'data section metadata')
        physical=0 if kind==8 else size
        require(off==sl.align(end,boundary) and off+physical<=shoff,'data section bounds')
        require(not any(raw[end:off]),'data section padding')
        payloads.append(raw[off:off+physical]);end=off+physical
    require(shoff==sl.align(end,8) and not any(raw[end:shoff]),'data table padding')
    content,rela,symtab,strings,names=payloads
    require(names==shstr and strings.startswith(b'\0'),'data strings')
    require(len(symtab)>=72 and len(symtab)%24==0 and len(rela)%24==0,'data symbol/rela table extent')
    entries=list(sl.SYM.iter_unpack(symtab))
    require(entries[0]==(0,)*6 and entries[1]==(0,3,0,1,0,0),'data local symbols')
    require(entries[2]==(1,22 if tls else 17,0,1,0,zero_size or len(content)),'defined symbol storage role')
    cursor=1;names=[]
    for i,rec in enumerate(entries[2:],2):
        require(rec[0]==cursor,'data symbol name offset')
        if i>2:require(rec==(cursor,16,0,0,0,0),'data undefined symbol')
        tail=strings.find(b'\0',cursor)
        require(tail>cursor,'data symbol name termination')
        try:name=strings[cursor:tail].decode('ascii')
        except UnicodeDecodeError as err:raise LinkError('non-ASCII data symbol') from err
        require(sl.symbol_name(name),'invalid data symbol')
        names.append(name);cursor=tail+1
    require(cursor==len(strings) and len(names)==len(set(names)),'data symbol inventory')
    refs=[]
    for at,info,addend in sl.RELA.iter_unpack(rela):
        index,kind=info>>32,info&0xffffffff
        require(2<=index<len(entries) and kind==1,'data relocation must be R_X86_64_64')
        refs.append((at,names[index-2],addend))
    valid_shape(names[0],writable,alignment,content,refs,zero_size,tls)
    require(names[1:]==referenced_names(refs,names[0]),'data import inventory/order')
    return DataObject(names[0],writable,alignment,content,tuple(refs),zero_size,tls)
