"""Closed TLSGD -> local-exec, exactly 16 bytes, no synthetic resolver."""
from dataclasses import replace
import StaticLink as sl

def replayed(original,rewritten):
    if original.name!=rewritten.name or len(original.text)!=len(rewritten.text):return False
    restored=bytearray(rewritten.text)
    before=list(map(sl.reference_parts,original.references))
    after=list(map(sl.reference_parts,rewritten.references))
    i=j=0
    while i<len(before):
        at,name,kind=before[i]
        if j>=len(after):return False
        if kind==19:
            if i+1>=len(before) or before[i+1]!=(at+8,sl.TLS_RESOLVER,4) or after[j]!=(at+8,name,23):
                return False
            start=at-4
            if restored[start:start+16]!=sl.reference_prefix(23)+bytes(4):return False
            restored[start:start+16]=sl.TLS_GD_BYTES
            i+=2
        else:
            if before[i]!=after[j]:return False
            i+=1
        j+=1
    return j==len(after) and bytes(restored)==original.text

def relax(codes,contracts,providers):
    if any(c.tls_gd for c in contracts.values()) or any(
        k==19 for obj in codes for _,_,k in map(sl.reference_parts,obj.references)):
        sl.require(sl.TLS_RESOLVER not in providers,'TLS resolver provider collision')
    result=[];checked={}
    for obj in codes:
        c=contracts[obj.name]
        pairs=sl.gd_pairs(obj.text,obj.references)
        actual={name for _,name in pairs}
        sl.require(set(c.tls_gd)==actual,'TLS GD reference inventory')
        sl.require(set(c.tls)=={name for _,name,k in map(sl.reference_parts,obj.references) if k==23},
                   'original TLS LE reference inventory')
        sl.require(sl.TLS_RESOLVER not in c.calls,'TLS resolver is not a user call')
        if not pairs:
            result.append(obj);checked[obj.name]=c;continue
        text=bytearray(obj.text);refs=[]
        for start,name in pairs:
            text[start:start+16]=sl.reference_prefix(23)+bytes(4)
        for ref in obj.references:
            at,name,k=sl.reference_parts(ref)
            if k==19:refs.append((at+8,name,23))
            elif name!=sl.TLS_RESOLVER:refs.append(ref)
        # Re-admit the generated canonical object; lengths/positions of
        # all other sites and branch displacements are invariant.
        import ScalarFP as fp
        rewritten=sl.parse_object(fp.canonical_object(obj.name,bytes(text),refs))
        sl.require(replayed(obj,rewritten),'TLS relaxation inverse replay')
        result.append(rewritten)
        checked[obj.name]=replace(c,tls=tuple(dict.fromkeys((*c.tls,*c.tls_gd))),tls_gd=())
    return result,checked
