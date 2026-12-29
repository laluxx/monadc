"""Closed GOT slots: one read-only address or signed TP offset per target."""
import StaticLink as sl
from GlobalData import DataObject

def cell_name(kind,name):
    return ('.__monad_got_addr.' if kind==9 else '.__monad_got_tls.')+name

def requests(codes):
    return tuple(dict.fromkeys((kind,name) for obj in codes
        for _,name,kind in map(sl.reference_parts,obj.references) if kind in (9,22)))

def cells(codes,names,offset=None):
    result=[]
    for kind,name in requests(codes):
        private=cell_name(kind,name)
        sl.require(private not in names and sl.symbol_name(private),'GOT slot name collision or limit')
        if kind==9:
            result.append(DataObject(private,False,8,bytes(8),((0,name,0),)))
        else:
            sl.require(offset is not None,'TLS GOT requires thread pointer')
            result.append(DataObject(private,False,8,offset(name).to_bytes(8,'little',signed=True),()))
    sl.require(len(result)+len(names)<=sl.MAX_OBJECTS,'GOT provider limit')
    return result

def target(kind,name):
    return cell_name(kind,name) if kind in (9,22) else name
