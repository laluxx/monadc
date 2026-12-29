"""Independent GNU-assembler reference support reconstructed in Cycle 69.

The supplied snapshot lacks optimize_cycle37.py. These are new implementations
of the helper interfaces required by cycles 38 and 45, not a reconstruction
of the missing historical campaign. Keep cycle 37 itself reported absent.
"""
from dataclasses import dataclass
import subprocess

R64 = ('rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi',*(f'r{i}' for i in range(8,16)))
R32 = ('eax','ecx','edx','ebx','esp','ebp','esi','edi',*(f'r{i}d' for i in range(8,16)))
R8 = ('al','cl','dl','bl','spl','bpl','sil','dil',*(f'r{i}b' for i in range(8,16)))
MASK64=(1<<64)-1
MIN64=-(1<<63);MAX64=(1<<63)-1
MIN32=-(1<<31);MAX32=(1<<31)-1

@dataclass(frozen=True)
class Case:
    assembly:str
    encoding:bytes
    alternatives:tuple=()

def rex(w,r=0,x=0,b=0):
    return 0x40+(8 if w else 0)+((r>>3)<<2)+((x>>3)<<1)+(b>>3)

def modrm(mode,r,rm):
    return (mode<<6)|((r&7)<<3)|(rm&7)

def signed(value,width):
    return value.to_bytes(width,'little',signed=True)

def imm8(value):
    return -128<=value<=127

def address(opcode,reg,base,index=None,scale=1,displacement=0):
    if not MIN32<=displacement<=MAX32 or scale not in (1,2,4,8) or index==4:
        raise ValueError('unsupported address')
    sib=index is not None or base is None or base&7==4
    mode=0 if base is None or displacement==0 and base&7!=5 else 1 if imm8(displacement) else 2
    tail=b''
    if sib:
        tail=bytes([(scale.bit_length()-1)*64+((4 if index is None else index&7)*8)+(5 if base is None else base&7)])
    width=4 if base is None or mode==2 else 1 if mode==1 else 0
    return bytes([rex(1,reg,0 if index is None else index,0 if base is None else base),*opcode,
                  modrm(mode,reg,4 if sib else base)])+tail+(signed(displacement,width) if width else b'')

def address_asm(base,index,scale,displacement):
    disp=str(displacement) if displacement else ''
    if base is None and index is None:return disp or '0'
    return disp+'('+('%'+R64[base] if base is not None else '')+(
        ',%'+R64[index]+','+str(scale) if index is not None else '')+')'

def materialize(dst,value):
    if MIN32<=value<=MAX32:return bytes([rex(1,b=dst),0xc7,modrm(3,0,dst)])+signed(value,4)
    if not MIN64<=value<=MASK64:raise ValueError('word range')
    return bytes([rex(1,b=dst),0xb8+(dst&7)])+(value&MASK64).to_bytes(8,'little')

def materialize_asm(dst,value):
    return f'{"movq" if MIN32<=value<=MAX32 else "movabsq"} ${value}, %{R64[dst]}'

def imul(dst,src,value):
    width=1 if imm8(value) else 4
    return bytes([rex(1,dst,b=src),0x6b if width==1 else 0x69,modrm(3,dst,src)])+signed(value,width)

def shift(op,dst,count):
    ext={'shl':4,'shr':5,'sar':7,'ror':1}[op]
    return bytes([rex(1,b=dst),0xd1 if count==1 else 0xc1,modrm(3,ext,dst)])+(b'' if count==1 else bytes([count]))

def low_rex(r,b,byte):
    prefix=rex(0,r,b=b)
    return bytes([prefix]) if prefix!=0x40 or byte and (b&7)>=4 else b''

def movzx(dst,src,width):
    return low_rex(dst,src,width==8)+bytes([0x0f,0xb6 if width==8 else 0xb7,modrm(3,dst,src)])

def setcc(cc,dst):
    return low_rex(0,dst,True)+bytes([0x0f,{'e':0x94,'l':0x9c}[cc],modrm(3,0,dst)])

def run(argv,root):
    return subprocess.run(argv,cwd=root,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)

def emit_byte_function(name,body):
    return f'.globl {name}\n.type {name}, @function\n{name}:\n.byte '+','.join(map(str,body+b'\xc3'))+f'\n.size {name}, .-{name}'

def check_assembler(root,cases):
    # Every instruction receives an independent symbol extent, so one
    # alternate-length encoding cannot desynchronize the remaining cases.
    rows=['.text']
    for i,case in enumerate(cases):rows.extend((f'case_{i:06}:',case.assembly))
    rows.append(f'case_{len(cases):06}:')
    (root/'reference.s').write_text('\n'.join(rows)+'\n')
    run(['as','--64','-o','reference.o','reference.s'],root)
    run(['objcopy','-O','binary','-j','.text','reference.o','reference.bin'],root)
    symbols=run(['nm','-n','reference.o'],root).stdout.decode().splitlines()
    offsets={name:int(addr,16) for addr,_,name in (row.split() for row in symbols)
             if name.startswith('case_')}
    data=(root/'reference.bin').read_bytes();alternate=0
    for i,case in enumerate(cases):
        actual=data[offsets[f'case_{i:06}']:offsets[f'case_{i+1:06}']]
        if actual!=case.encoding:
            assert actual in case.alternatives,(case.assembly,case.encoding.hex(),actual.hex())
            alternate+=1
    return alternate
