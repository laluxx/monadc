"""Portable Variant II TLS template placement/relocation oracle.

A planned block's start must be alignment-aligned, immediately before
the thread pointer. No thread-pointer installation is implied.
"""
from dataclasses import dataclass
import StaticLink as sl
from GlobalData import DataObject,MAX_DATA,valid_shape

@dataclass(frozen=True)
class Template:
    content:bytes
    memory:int
    alignment:int
    block_size:int
    placements:tuple[tuple[DataObject,int],...]

def audit(objects,layout):
    ordered=[o for o in objects if not o.zero]+[o for o in objects if o.zero]
    if not ordered or len(ordered)!=len(layout.placements):return False
    if not all(o.tls and o.writable and not o.references for o in ordered):return False
    if layout.alignment!=max(o.alignment for o in ordered):return False
    cursor=file_end=0
    for obj,(actual,at) in zip(ordered,layout.placements):
        if obj!=actual or at!=sl.align(cursor,obj.alignment):return False
        end=at+obj.size
        if not 0<obj.size or end>layout.memory:return False
        if obj.zero:
            if at<len(layout.content):return False
        else:
            if file_end!=cursor or end>len(layout.content):return False
            if any(layout.content[cursor:at]) or layout.content[at:end]!=obj.content:return False
            file_end=end
        cursor=end
    return (file_end==len(layout.content) and cursor==layout.memory and
            layout.block_size==sl.align(cursor,layout.alignment) and layout.block_size<=MAX_DATA)

def plan(objects):
    sl.require(0<len(objects)<=sl.MAX_OBJECTS,'TLS provider count')
    sl.require(len({o.name for o in objects})==len(objects),'duplicate TLS provider')
    for o in objects:
        sl.require(o.tls,'wrong TLS provider role')
        valid_shape(o.name,o.writable,o.alignment,o.content,o.references,o.zero_size,o.tls)
    alignment=max(o.alignment for o in objects)
    content=bytearray();cursor=0;placements=[]
    for o in [o for o in objects if not o.zero]+[o for o in objects if o.zero]:
        at=sl.align(cursor,o.alignment);cursor=at+o.size
        sl.require(cursor<=MAX_DATA,'TLS block extent')
        if not o.zero:content.extend(bytes(at-len(content))+o.content)
        placements.append((o,at))
    layout=Template(bytes(content),cursor,alignment,sl.align(cursor,alignment),tuple(placements))
    sl.require(audit(objects,layout),'TLS layout replay')
    return layout

def offset(layout,name):
    for obj,at in layout.placements:
        if obj.name==name:
            value=at-layout.block_size
            sl.require(-(1<<31)<=value<0,'TLS local offset range')
            return value
    raise sl.LinkError('missing TLS provider')

def patch(layout,ref,original):
    at,name,kind=sl.reference_parts(ref)
    prefix=sl.reference_prefix(23)
    sl.require(kind==23 and len(prefix)<=at and at+4<=len(original) and
               original[at-len(prefix):at+4]==prefix+bytes(4),'invalid TLS patch site')
    patched=original[:at]+offset(layout,name).to_bytes(4,'little',signed=True)+original[at+4:]
    sl.require(check(layout,ref,patched),'TLS patch readback')
    return patched

def check(layout,ref,text):
    at,name,kind=sl.reference_parts(ref)
    prefix=sl.reference_prefix(23)
    if kind!=23 or not len(prefix)<=at<=len(text)-4 or text[at-len(prefix):at]!=prefix:return False
    observed=layout.block_size+int.from_bytes(text[at:at+4],'little',signed=True)
    return any(obj.name==name and 0<=logical<layout.block_size and logical==observed
               for obj,logical in layout.placements)
