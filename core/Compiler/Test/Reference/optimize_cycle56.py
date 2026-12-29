#!/usr/bin/env python3
"""C/CPU and ELF oracle for SysV scalar variadic caller and callee paths.
Native Monad source checking/evaluation remains a separate obligation."""
from pathlib import Path
import copy,itertools,json,random,subprocess,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import StaticLink as sl
import WideVector as wide
import VariadicABI as va
from optimize_cycle55 import p,v,fun,bits,run,execute,reject

CT={'i64':'uint64_t','ptr':'void *','f32':'float','f64':'double'}
MASK=(1<<64)-1
PRIME=1099511628211
INIT=14695981039346656037

def varfun(name,named,body,ret,result='i64'):
    return dict(fun(name,named,result,body,ret),variadic=True)
def vcall(name,named,tail,args,target=None):
    if target is None:return dict(op='callvar',target=name,named=named,tail=tail,args=args)
    return dict(op='icallvar',prototype=name,target=target,named=named,tail=tail,args=args)
def decl(name,named,result='i64'):return dict(name=name,params=named,result=result,variadic=True)
def vastart(named):return dict(op='vastart',named=named)
def vaarg(t,arg):return dict(op='vaarg',type=t,arg=arg)
def promote(t):return 'f64' if t=='f32' else t
def sig(types):return ','.join(CT[t] for t in types) or 'void'
def named_form(types):return ','.join(f'{CT[t]} a{i}' for i,t in enumerate(types))
def value_bits(t,expr):
    return {'i64':lambda:f'({expr})','ptr':lambda:f'((uintptr_t)({expr}))',
            'f32':lambda:f'fbits({expr})','f64':lambda:f'dbits({expr})'}[t]()
def checksum(body,values):
    def bind(expr):
        i=len(body);body.append(expr);return v(i)
    h=bind(bits(INIT));m=bind(bits(PRIME))
    for t,arg in values:
        if t=='ptr':arg=bind(dict(op='ptoword',arg=arg))
        elif t in ('f32','f64'):arg=bind(dict(op='bitout',type=t,arg=arg))
        h=bind(dict(op='ixor',type='i64',left=h,right=arg))
        h=bind(dict(op='imul',type='i64',left=h,right=m))
    return h

def callee(name,named,tail):
    body=[vastart(named)]
    values=[(t,p(i)) for i,t in enumerate(named)]
    for t in map(promote,tail):
        values.append((t,v(len(body))))
        body.append(vaarg(t,v(0)))
    ret=checksum(body,values)
    return varfun(name,named,body,ret)

def c_receiver(name,named,tail):
    code=[f'uint64_t {name}({named_form(named)},...) {{',
          f'uint64_t h=UINT64_C({INIT}); va_list ap; va_start(ap,a{len(named)-1});']
    for i,t in enumerate(named):code.append(f'h=(h^{value_bits(t,f"a{i}")})*P;')
    for t in map(promote,tail):code.append(f'h=(h^{value_bits(t,f"va_arg(ap,{CT[t]})")})*P;')
    return '\n'.join(code+['va_end(ap); return h; }'])

def c_value(t,i):
    if t=='i64':return f'next(&s) ^ UINT64_C({i})'
    if t=='ptr':return f'(void*)(buf+(next(&s)&127))'
    if t=='f32':return f'mkf(next(&s),{i})'
    return f'mkd(next(&s),{i})'

SHAPES=[
    (['i64'],[]),
    (['i64'],['i64','ptr']*5),
    (['f32','i64'],['f32','f64']*6),
    (['i64'],['f32','ptr','i64','f64']*6),
    (['i64']*8,['f32','f64','ptr','i64']*4),
    (['f32','f64']*5+['i64'],['ptr','f32','i64','f64']*4),
    (['i64','f32','ptr','f64']*6+['i64'],['i64','f64','f32','ptr']*3),
    (['ptr','f32','i64'],['f64','ptr','f32','i64','f32','f64','f64']),
    (['i64']*6+['f64']*8+['i64'],['ptr','f32','i64','f64']),
    (['f64','i64'],['f32']),
]

HEADER=f"""#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#define P UINT64_C({PRIME})
static uint64_t next(uint64_t *x){{*x^=*x<<13;*x^=*x>>7;*x^=*x<<17;return *x;}}
static uint64_t dbits(double x){{uint64_t u;memcpy(&u,&x,8);return u;}}
static uint64_t fbits(float x){{uint32_t u;memcpy(&u,&x,4);return u;}}
static float mkf(uint64_t x,int i){{uint32_t u=x;u=(u&0x807fffff)|((i%3?((u>>23)%254):0)<<23);float f;memcpy(&f,&u,4);return f;}}
static double mkd(uint64_t x,int i){{uint64_t u=(x&UINT64_C(0x800fffffffffffff))|((i%3?((x>>52)%2046):0)<<52);double f;memcpy(&f,&u,8);return f;}}
static void check(uint64_t a,uint64_t b,const char *label){{if(a!=b){{fprintf(stderr,"%s: %llx != %llx\\n",label,(unsigned long long)a,(unsigned long long)b);abort();}}}}
"""
def fixture(is_cfg):
    fs=[];externals=[];cs=[HEADER];checks=[];groups=0
    for i,(named,tail) in enumerate(SHAPES):
        types=named+tail;args=[p(j) for j in range(len(types))]
        c=f'c_receives_{i}';m=f'm_receives_{i}';d=f'm_direct_{i}';ind=f'm_ind_{i}';internal=f'm_internal_{i}';raw=f'm_raw_{i}'
        externals.append(decl(c,named));fs.append(callee(m,named,tail))
        fs.extend([fun(d,types,'i64',[vcall(c,named,tail,args)],v(0)),
                   fun(ind,types,'i64',[dict(op='fnaddr',target=c),vcall(c,named,tail,args,v(0))],v(1)),
                   fun(internal,types,'i64',[vcall(m,named,tail,args)],v(0)),
                   fun(raw,['ptr']+types,'i64',[vcall(c,named,tail,[p(j+1) for j in range(len(types))],p(0))],v(0))])
        cs.append(c_receiver(c,named,tail))
        cs.extend([f'extern uint64_t {m}({sig(named)},...);',
                   *(f'extern uint64_t {n}({sig(types)});' for n in (d,ind,internal)),
                   f'extern uint64_t {raw}(void *,{sig(types)});'])
        args_c=','.join(f'x{j}' for j in range(len(types)))
        lines=['{']
        for j,t in enumerate(types):lines.append(f'{CT[t]} x{j}={c_value(t,j)};')
        lines.append(f'uint64_t expect={c}({args_c});')
        for n in (m,d,ind,internal):lines.append(f'check({n}({args_c}),expect,"{n}");')
        lines.append(f'check({raw}((void*){c},{args_c}),expect,"{raw}");')
        checks.append('\n'.join(lines+['}']));groups+=5
    # Explicit AL count with all register counts, including no vector args.
    # A C naked/assembly receiver returns AL directly before any prologue.
    externals.append(decl('capture_al',['i64']))
    cs.append('extern uint64_t capture_al(uint64_t,...);')
    cs.append('__asm__(".text\\n.globl capture_al\\n.type capture_al,@function\\ncapture_al:\\nmovzbl %al,%eax\\nret\\n.size capture_al,.-capture_al");')
    for i in range(11):
        name=f'al_{i}';types=['i64']+['f32']*i+['i64']*7
        # The FP operands are SSA literals, not parameters. This checks the
        # block-local allocation barrier and stack-staging scratch discipline.
        body=[bits(0x3f800000+j,'f32') for j in range(i)]
        body+=[bits(123+j) for j in range(8)]
        args=[v(i)]+[v(j) for j in range(i)]+[v(i+j) for j in range(1,8)]
        body.append(vcall('capture_al',['i64'],types[1:],args))
        fs.append(fun(name,[],'i64',body,v(len(body)-1)))
        cs.append(f'extern uint64_t {name}(void);')
        checks.append(f'check({name}(),{min(i,8)},"AL {i}");');groups+=1
    # Existing C descriptor handed to Monad, then returned to C with the
    # exact cursor advancement. Also C consuming the Monad-owned descriptor.
    fs.append(fun('m_cursor',['ptr'],'i64',[vaarg('i64',p(0)),vaarg('f64',p(0)),dict(op='bitout',type='f64',arg=v(1)),dict(op='ixor',type='i64',left=v(0),right=v(2))],v(3)))
    externals.append(dict(name='c_cursor',params=['ptr'],result='i64'))
    fs.append(varfun('m_pass',['i64'],[vastart(['i64']),dict(op='call',target='c_cursor',args=[v(0)]),vaarg('i64',v(0)),dict(op='ixor',type='i64',left=v(1),right=v(2))],v(3)))
    fs.append(varfun('m_reset',['i64'],[vastart(['i64']),vaarg('i64',v(0)),vastart(['i64']),vaarg('i64',v(2)),dict(op='ixor',type='i64',left=v(1),right=v(3))],v(4)))
    cs.append("""extern uint64_t m_cursor(void *),m_pass(uint64_t,...),m_reset(uint64_t,...);
uint64_t c_cursor(void *p){va_list *a=p;uint64_t x=va_arg(*a,uint64_t);double y=va_arg(*a,double);return x^dbits(y);}
uint64_t via_c(uint64_t a,...){va_list ap;va_start(ap,a);uint64_t x=m_cursor(ap);uint64_t y=va_arg(ap,uint64_t);va_end(ap);return x^y;}""")
    checks.append('''{uint64_t a=next(&s),b=next(&s);double d=mkd(next(&s),2);
check(via_c(0,a,d,b),a^dbits(d)^b,"C-to-Monad va_list");
check(m_pass(0,a,d,b),a^dbits(d)^b,"Monad-to-C va_list");
check(m_reset(0,a,b),0,"reset cursor");}''');groups+=3
    # Architectural pointer, binary64 and binary32 result classes, and a
    # scalar floating value live over a variadic call under allocation.
    fs.extend([
        varfun('m_va_ptr',['i64'],[vastart(['i64']),vaarg('ptr',v(0))],v(1),'ptr'),
        varfun('m_va_double',['i64'],[vastart(['i64']),vaarg('f64',v(0))],v(1),'f64'),
        varfun('m_va_float',['i64'],[vastart(['i64']),vaarg('f64',v(0)),dict(op='narrow',arg=v(1))],v(2),'f32'),
        fun('m_call_ptr',['ptr'],'ptr',[bits(1),vcall('m_va_ptr',['i64'],['ptr'],[v(0),p(0)])],v(1)),
        fun('m_call_double',['f32'],'f64',[bits(1),vcall('m_va_double',['i64'],['f32'],[v(0),p(0)])],v(1)),
        fun('m_call_float',['f32'],'f32',[bits(1),bits(0x3f800000,'f32'),vcall('m_va_float',['i64'],['f32'],[v(0),p(0)]),
            dict(op='add',type='f32',left=v(1),right=v(2))],v(3))])
    cs.append('extern void *m_va_ptr(uint64_t,...),*m_call_ptr(void *); extern double m_va_double(uint64_t,...),m_call_double(float); extern float m_va_float(uint64_t,...),m_call_float(float);')
    checks.append('''{void *q=buf+(next(&s)&127);float f=mkf(next(&s),2);double d=mkd(next(&s),2);
check((uintptr_t)m_va_ptr(0,q),(uintptr_t)q,"va pointer result");
check((uintptr_t)m_call_ptr(q),(uintptr_t)q,"call pointer result");
check(dbits(m_va_double(0,d)),dbits(d),"va double result");
check(dbits(m_call_double(f)),dbits((double)f),"call double result");
check(fbits(m_va_float(0,(double)f)),fbits(f),"va float result");
check(fbits(m_call_float(f)),fbits(f+1.0f),"float live across var call");}''');groups+=6
    # A CFG loop consumes a cursor through a block parameter; both register
    # banks and the overflow pointer persist across block boundaries.
    if is_cfg:
        fs.append(dict(name='m_loop',params=['i64'],result='i64',cells=[],variadic=True,blocks=[
            dict(params=[],body=[vastart(['i64']),bits(0)],term={'op':'jump','edge':{'target':1,'args':[v(0),p(0),v(1)]}}),
            dict(params=['ptr','i64','i64'],body=[],term={'op':'branch','cond':p(2),'yes':{'target':2,'args':[p(1),p(2),p(3)]},'no':{'target':3,'args':[p(3)]}}),
            dict(params=['ptr','i64','i64'],body=[vaarg('i64',p(1)),dict(op='ixor',type='i64',left=p(3),right=v(0)),bits(1),dict(op='isub',type='i64',left=p(2),right=v(2))],term={'op':'jump','edge':{'target':1,'args':[p(1),v(3),v(1)]}}),
            dict(params=['i64'],body=[],term={'op':'return','arg':p(1)})]))
        cs.append('extern uint64_t m_loop(uint64_t,...);')
        checks.append('''{uint64_t a[12],x=0;for(int j=0;j<12;j++){a[j]=next(&s);x^=a[j];}
check(m_loop(12,a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7],a[8],a[9],a[10],a[11]),x,"CFG cursor loop");}''');groups+=1
    cs.append('int main(void){uint64_t s=UINT64_C(123456789);unsigned char buf[128];for(int i=0;i<512;i++){')
    cs.extend(checks);cs.append('}return 0;}')
    return dict(functions=fs,externals=externals),'\n'.join(cs),groups*512

def closed():
    named=['i64'];tail=['f32','i64']
    leaf=varfun('reader',named,[vastart(named),vaarg('f64',v(0)),vaarg('i64',v(0))],v(2))
    main=fun('main',[],'i64',[bits(1),bits(0x3f800000,'f32'),bits(73),vcall('reader',named,tail,[v(0),v(1),v(2)])],v(3))
    return dict(functions=[main,leaf])

def negative_cases():
    count=0
    for route in (fp,cfg):
        original=closed()
        mutations=[
            lambda d:d['functions'][0]['body'][3].update(op='call'),
            lambda d:d['functions'][0]['body'][3].update(named=[]),
            lambda d:d['functions'][0]['body'][3].update(tail=['f64','i64']),
            lambda d:d['functions'][0]['body'][3].update(tail=['v2f64','i64']),
            lambda d:d['functions'][0]['body'][3].update(args=[v(0)]),
            lambda d:d['functions'][0]['body'][3].update(target='main'),
            lambda d:d['functions'][1].pop('variadic'),
            lambda d:d['functions'][1].update(variadic=False),
            lambda d:d['functions'][1]['body'][0].update(named=[]),
            lambda d:d['functions'][1]['body'][1].update(type='f32'),
            lambda d:d['functions'][1]['body'][1].update(arg=p(0)),
            lambda d:d['functions'][1].update(params=['v2f64']),
            lambda d:d['functions'][0]['body'][3].update(op='icallvar',prototype='reader',target=v(0)),
        ]
        for change in mutations:
            d=copy.deepcopy(original);change(d)
            reject(lambda:route.compile_objects(d,packed_enabled=True));count+=1
        d=copy.deepcopy(original)
        d['functions'][0]['body'][3]=dict(op='call',target='reader',args=[v(0)])
        reject(lambda:route.compile_objects(d));count+=1
        d=copy.deepcopy(original)
        d['functions'][0]['variadic']=True
        reject(lambda:route.compile_executable(d));count+=1
    return count

def campaigns(root):
    host=wide.host_state();modes=[None]
    if host.avx:modes.append(wide.VectorState(1,(1<<26)|(1<<27)|(1<<28),0,6))
    if host.avx2:modes.append(host)
    groups=closed_count=total=0
    for route,obs,allocated in itertools.product((fp,cfg),modes,(False,True)):
        doc,source,n=fixture(route is cfg)
        objects,contracts,_=route.compile_objects(doc,True,True,obs,allocated)
        paths=[]
        for i,obj in enumerate(objects):
            parsed=sl.parse_object(obj)
            path=root/f'case{i}.o';path.write_bytes(obj);paths.append(path.name)
        (root/'host.c').write_text(source)
        run(['cc','-O2','-fno-strict-aliasing','-no-pie','-Wl,-z,noexecstack','host.c',*paths,'-o','host'],root)
        run([str(root/'host')],root)
        image,_=route.compile_executable(closed(),observation=obs,allocate_vectors=allocated)
        execute(root,image,73);groups+=n;total+=1;closed_count+=1
    return dict(campaigns=total,oracle_groups=groups,closed_images=closed_count)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='cycle56-') as name:
        metrics=campaigns(Path(name))
    metrics['negative_cases']=negative_cases()
    print(json.dumps(metrics,sort_keys=True))
