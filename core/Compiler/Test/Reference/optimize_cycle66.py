#!/usr/bin/env python3
"""Actual mapped AMD64 bridge execution, nominal interpreter differential,
scalar old/new parity, rejection and trapping canaries."""
import ctypes as C
import copy
import json
import platform
import random
import signal
import subprocess
import tempfile
from pathlib import Path
from optimize_cycle64 import cfg,fp,WORD,MASK,MappedCode,p,v,bits,word
from StaticLink import link_objects,LinkError
import EffectBridge as eb

def r(x):return ['r',x]
def a(x):return ['p',x]
def c(x):return ['c',x]
def op(x,o,*args):return dict(id=x,op=o,args=list(args))
def call(x,target,*args):return dict(id=x,op='call',target=target,args=list(args))
def jump(x):return dict(op='jump',target=x)
def br(x,y,n):return dict(op='branch',cond=x,yes=y,no=n)
def ret(x):return dict(op='return',arg=x)
def phi(x,*incoming):return dict(id=x,incoming=[list(z) for z in incoming])
def b(x,body,t,phis=()):return dict(id=x,body=list(body),term=t,phis=list(phis))
def f(name,params,entry,*blocks):return dict(name=name,entry=entry,params=list(params),blocks=list(blocks))
def doc(*fs):return dict(effect_functions=list(fs))
def signed(x):return x if x<1<<63 else x-(1<<64)
def signed_div(x,y):
    x,y=signed(x),signed(y)
    assert y and not (x==-(1<<63) and y==-1)
    return (abs(x)//abs(y))*(-1 if (x<0)!=(y<0) else 1)
def evaluate(o,x,y=0):
    n=y&63
    funcs={
        'copy':lambda:x,'neg':lambda:-x,'add':lambda:x+y,'sub':lambda:x-y,
        'mul':lambda:x*y,'and':lambda:x&y,'or':lambda:x|y,'xor':lambda:x^y,
        'eq':lambda:int(x==y),'lt':lambda:int(signed(x)<signed(y)),
        'sdiv':lambda:signed_div(x,y),'srem':lambda:signed(x)-signed_div(x,y)*signed(y),
        'udiv':lambda:x//y,'urem':lambda:x%y,'shl':lambda:x<<n,'lshr':lambda:x>>n,
        'ashr':lambda:signed(x)>>n,'rol':lambda:(x<<n)|(x>>(64-n)),
        'ror':lambda:(x>>n)|(x<<(64-n))}
    return funcs[o]()&MASK

def interp(functions,name,args,depth=0):
    assert depth<100
    source=functions[name];params=dict(zip(source['params'],args));regs={}
    blocks={z['id']:z for z in source['blocks']};current=source['entry'];prev=None
    def value(x):return (params[x[1]] if x[0]=='p' else regs[x[1]] if x[0]=='r' else x[1])&MASK
    for _ in range(1000):
        z=blocks[current]
        # All phi reads happen with the previous iteration's environment.
        regs.update({p['id']:value(dict(p['incoming'])[prev]) for p in z['phis']})
        for s in z['body']:
            vals=[value(x) for x in s['args']]
            regs[s['id']]=interp(functions,s['target'],vals,depth+1) if s['op']=='call' else evaluate(s['op'],*vals)
        t=z['term']
        if t['op']=='return':return value(t['arg'])
        prev,current=current,t['target'] if t['op']=='jump' else t['yes'] if value(t['cond']) else t['no']
    raise AssertionError('interpreter fuel')

def fixtures():
    main=f('main',[],10,b(10,[],ret(c(0))))
    chain=f('chain',[77,42],90,
        b(500,[op(104,'xor',r(11),a(42))],ret(r(104))),
        b(90,[op(11,'add',a(77),c(-11))],jump(12)),
        b(100,[],jump(500)),b(12,[],br(a(42),100,100)))
    diamond=f('diamond',[81,44],90,b(40,[],ret(r(36)),[phi(36,(6,r(15)),(8,r(22)))]),
        b(90,[op(10,'add',a(44),c(17))],br(a(81),6,8)),
        b(6,[op(15,'mul',r(10),c(3))],jump(40)),b(8,[op(22,'sub',r(10),c(9))],jump(40)))
    swap=f('swap',[90,99,44],100,
        b(80,[],ret(r(20))),
        b(25,[op(33,'sub',r(22),c(1))],jump(17)),
        b(100,[],jump(17)),
        b(17,[],br(r(22),25,80),[phi(20,(100,a(90)),(25,r(21))),
         phi(21,(100,a(99)),(25,r(20))),phi(22,(100,a(44)),(25,r(33)))]))
    rec=f('rec',[71],99,b(70,[op(1,'sub',a(71),c(1)),call(2,'rec',r(1)),op(3,'add',r(2),c(1))],ret(r(3))),
        b(99,[],br(a(71),70,4)),b(4,[],ret(c(0))))
    wide=f('wide',list(range(80,88)),5,b(5,[op(200,'add',a(86),a(87))],ret(r(200))))
    caller=f('caller',[9],17,b(17,[op(30,'mul',a(9),c(3))],jump(25)),
        b(25,[call(32,'wide',c(1),c(2),c(3),c(4),c(5),c(6),a(9),c(-8))],jump(40)),
        b(40,[op(33,'xor',r(30),r(32))],ret(r(33))))
    return [main,chain,diamond,swap,rec,wide,caller]

def randomized():
    rng=random.Random(6600);fs=[]
    for n in range(70):
        # Entry definition lives through an arbitrary diamond or chain.
        length=rng.randrange(4,12);ids=rng.sample(range(1,5000),length)
        registers=rng.sample(range(5001,10000),length)
        z=[]
        for i,k in enumerate(ids):
            operand=a(2) if i==0 else r(registers[0])
            body=[op(registers[i],rng.choice(('add','sub','mul','xor','and','or')),operand,c(rng.randrange(-100000,100000)))]
            term=ret(r(registers[i])) if i==length-1 else br(a(1),ids[i+1],ids[min(length-1,i+2)])
            z.append(b(k,body,term))
        rng.shuffle(z);fs.append(f('random'+str(n),[1,2],ids[0],*z))
    return fs

def cpu():
    fs=fixtures()+randomized()
    for o,arity in eb.ARITY.items():
        fs.append(f('primitive_'+o,range(1,arity+1),89,b(89,[op(12,o,*[a(i) for i in range(1,arity+1)])],ret(r(12)))))
    source=doc(*fs);mapping={z['name']:z for z in fs}
    compiled,layout=eb.compile_executable(source);mapped=MappedCode(compiled,layout)
    rng=random.Random(66);cases=0
    try:
        for x in fs:
            name=x['name'];n=len(x['params'])
            fun=mapped.fn(name,params=(C.c_uint64,)*n)
            for i in range(30):
                args=[rng.getrandbits(64) for _ in range(n)]
                if name in ('rec','swap'):args[-1]=i%12
                if name in ('chain','diamond') or name.startswith('random'):args[0]=i%2
                if name.startswith('primitive_'):
                    args[0]=[0,1,MASK,1<<63,(1<<63)-1,args[0]][i%6]
                    if n==2:args[1]=[0,1,63,64,65,127,args[1]][i%7]
                if name.startswith('primitive_') and name[-4:] in ('sdiv','srem','udiv','urem'):
                    args[-1]=[1,2,3,7,MASK][i%5]
                    if args[0]==1<<63 and args[-1]==MASK:args[-1]=2
                expected=interp(mapping,name,args)
                assert fun(*args)==expected,(name,args,expected,fun(*args))
                cases+=1
    finally:mapped.close()
    typed=eb.bridge_module(source)
    chain=next(x for x in typed['functions'] if x['name']=='chain')
    assert all(len(z['params'])==1 for z in chain['blocks'][1:])
    term=next(z['term'] for z in chain['blocks'] if z['term']['op']=='branch');assert term['yes']==term['no']
    return cases

def scalar():
    rng=random.Random(117);functions=[dict(name='main',params=[],result=WORD,body=[bits(WORD,0)],return_=v(0))]
    functions[0]['return']=functions[0].pop('return_')
    for n in range(30):
        body=[bits(WORD,rng.getrandbits(64)),word('iadd',p(0),v(0))]
        for i in range(2,42):
            body.append(word(rng.choice(('iadd','ixor','isub','imul')),v(i-1),p(1)))
        functions.append(dict(name='scalar'+str(n),params=[WORD,WORD],result=WORD,body=body,**{'return':v(41)}))
    source=dict(functions=functions)
    new=fp.compile_objects(source);canonical=cfg.compile_objects(source);old=fp.compile_objects_baseline(source)
    assert new==canonical
    oldmap=MappedCode(*link_objects(old[0],'main',old[1]));newmap=MappedCode(*link_objects(new[0],'main',new[1]))
    cases=0
    try:
        for f_ in functions[1:]:
            oldfn=oldmap.fn(f_['name'],params=(C.c_uint64,)*2)
            newfn=newmap.fn(f_['name'],params=(C.c_uint64,)*2)
            for _ in range(32):
                args=[rng.getrandbits(64),rng.getrandbits(64)]
                assert oldfn(*args)==newfn(*args)
                cases+=1
    finally:oldmap.close();newmap.close()
    return cases

def mutations():
    main,chain,diam,swap,rec,wide,caller=fixtures()
    bad=[]
    def mutate(source,update):
        source=copy.deepcopy(source);update(source);bad.append(source)
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'][0]['body'][0]['args'].__setitem__(0,r(99999)))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'][1]['body'][0]['args'].__setitem__(1,c(1<<63)))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'][1]['body'][0].__setitem__('op','Quot'))
    mutate(doc(main,diam),lambda d:d['effect_functions'][1]['blocks'][0]['phis'][0]['incoming'].pop())
    mutate(doc(main,diam),lambda d:d['effect_functions'][1]['blocks'][0]['phis'][0]['incoming'].__setitem__(1,[6,r(15)]))
    mutate(doc(main,diam),lambda d:d['effect_functions'][1]['blocks'][3]['body'][0]['args'].__setitem__(0,r(15)))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'][1]['term'].__setitem__('target',999))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'][1]['body'][0]['args'].__setitem__(0,r(11)))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'].append(b(888,[],ret(c(0)))))
    mutate(doc(main,chain),lambda d:d['effect_functions'][1]['blocks'].append(copy.deepcopy(d['effect_functions'][1]['blocks'][0])))
    bad.extend([doc(main,caller),doc(main,main),doc(main,f('bad',[],1,b(1,[call(5,'main',c(1))],ret(r(5)))))])
    for z in bad:
        try:eb.bridge_module(z)
        except LinkError:pass
        else:raise AssertionError(z)
    return len(bad)

def traps():
    cases=[(doc(f('main',[],11,b(11,[],dict(op='trap',reason=77)))),signal.SIGILL),
           (doc(f('main',[],11,b(11,[op(99,'sdiv',c(123),c(0))],ret(r(99))))),signal.SIGFPE),
           (doc(f('main',[],11,b(11,[op(99,'srem',c(-(1<<63)),c(-1))],ret(r(99))))),signal.SIGFPE)]
    ill=f('illegal',[],7,b(7,[],dict(op='trap',reason=1)))
    div=f('divide',[],7,b(7,[op(33,'udiv',c(1),c(0))],ret(r(33))))
    for first,second,sig in [('illegal','divide',signal.SIGILL),('divide','illegal',signal.SIGFPE)]:
        cases.append((doc(f('main',[],11,b(11,[call(1,first),call(2,second)],ret(r(2)))),ill,div),sig))
    with tempfile.TemporaryDirectory() as folder:
        for source,sig in cases:
            image,_=eb.compile_executable(source)
            path=Path(folder)/'program';path.write_bytes(image);path.chmod(0o700)
            assert subprocess.run([path],cwd=folder).returncode==-sig
    return len(cases)

def cli():
    import sys
    driver=Path(eb.__file__).with_name('scalar.py')
    with tempfile.TemporaryDirectory() as folder:
        source=Path(folder)/'input.json';out=Path(folder)/'out'
        source.write_text(json.dumps(doc(f('main',[],9,b(9,[],ret(c(42)))))))
        command=[sys.executable,'-B',str(driver),str(source),'-o',str(out),'--ui','plain']
        result=subprocess.run(command,capture_output=True,text=True)
        assert result.returncode==0,result.stderr+result.stdout
        assert subprocess.run([out]).returncode==42
        previous=out.read_bytes()
        source.write_text(json.dumps(doc(f('main',[],9,b(9,[],jump(88))))))
        result=subprocess.run(command,capture_output=True,text=True)
        assert result.returncode!=0 and previous==out.read_bytes()
    return 2

if __name__=='__main__':
    assert platform.machine() in ('x86_64','AMD64'),'AMD64 campaign requires AMD64'
    print(json.dumps(dict(nominal_cpu=cpu(),scalar_old_new=scalar(),rejected=mutations(),hardware_traps=traps(),cli_publication=cli()),sort_keys=True))
