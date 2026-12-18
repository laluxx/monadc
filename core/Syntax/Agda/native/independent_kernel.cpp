// Cycle 60: independent C++17 *standalone* bounded dependent kernel.
// The input registry is UNAUTHENTICATED. Successful checking is NOT monadc
// admission, an Agda proof, or proof of a trusted source-to-HIR translation.
// This implementation does not import any Python checker or Monad frontend code.
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
using namespace std;
struct Reject : runtime_error { using runtime_error::runtime_error; };
struct J {
  enum Kind {Null, Bool, Number, Text, Array, Object} k=Null;
  bool b=false; int64_t n=0; string s;
  vector<J> a; map<string,J> o;
  static J num(int64_t n){J v;v.k=Number;v.n=n;return v;}
  static J str(string s){J v;v.k=Text;v.s=std::move(s);return v;}
  static J arr(vector<J> a){J v;v.k=Array;v.a=std::move(a);return v;}
  static J obj(map<string,J> o){J v;v.k=Object;v.o=std::move(o);return v;}
  bool operator==(const J& x)const{return k==x.k && (k==Null || (k==Bool&&b==x.b) || (k==Number&&n==x.n) || (k==Text&&s==x.s) || (k==Array&&a==x.a) || (k==Object&&o==x.o));}
};
class JSON {
  const string& s; size_t p=0; size_t nodes=0;
  void ws(){while(p<s.size()&&(s[p]==' '||s[p]=='\n'||s[p]=='\t'||s[p]=='\r'))++p;}
  bool eat(char c){ws(); if(p<s.size()&&s[p]==c){++p;return true;}return false;}
  void need(char c){if(!eat(c))throw Reject("malformed JSON delimiter");}
  int hex(){if(p>=s.size())throw Reject("invalid Unicode escape");char c=s[p++];if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;throw Reject("invalid hex escape");}
  uint32_t unit(){uint32_t x=0;for(int i=0;i<4;i++)x=x*16+hex();return x;}
  void put_utf8(string& r,uint32_t cp){if(cp<=0x7f)r+=char(cp);else if(cp<=0x7ff){r+=char(0xc0|(cp>>6));r+=char(0x80|(cp&63));}else if(cp<=0xffff){r+=char(0xe0|(cp>>12));r+=char(0x80|((cp>>6)&63));r+=char(0x80|(cp&63));}else if(cp<=0x10ffff){r+=char(0xf0|(cp>>18));r+=char(0x80|((cp>>12)&63));r+=char(0x80|((cp>>6)&63));r+=char(0x80|(cp&63));}else throw Reject("Unicode scalar out of range");}
  string quoted(){need('"');string r;while(p<s.size()){
    unsigned char c=s[p++];if(c=='"')return r;
    if(c<32)throw Reject("raw JSON control character");
    if(c!='\\'){r+=char(c);continue;}
    if(p==s.size())throw Reject("unfinished JSON escape");
    char e=s[p++];
    switch(e){case '"':r+='"';break;case '\\':r+='\\';break;case '/':r+='/';break;case 'b':r+='\b';break;case 'f':r+='\f';break;case 'n':r+='\n';break;case 'r':r+='\r';break;case 't':r+='\t';break;
    case 'u':{uint32_t x=unit();if(x>=0xd800&&x<=0xdbff){if(p+2>s.size()||s.substr(p,2)!="\\u")throw Reject("unpaired surrogate");p+=2;uint32_t y=unit();if(y<0xdc00||y>0xdfff)throw Reject("unpaired surrogate");x=0x10000+((x-0xd800)<<10)+(y-0xdc00);}else if(x>=0xdc00&&x<=0xdfff)throw Reject("unpaired surrogate");put_utf8(r,x);break;}
    default:throw Reject("unknown JSON escape");}
  }throw Reject("unterminated JSON string");}
  J value(int depth){if(depth>100||++nodes>20000)throw Reject("JSON resource budget exhausted");ws();if(p>=s.size())throw Reject("incomplete JSON");
    if(s[p]=='"')return J::str(quoted());
    if(eat('{')){map<string,J> o;if(!eat('}'))for(;;){ws();if(p>=s.size()||s[p]!='"')throw Reject("object key required");string key=quoted();need(':');J v=value(depth+1);if(!o.emplace(key,std::move(v)).second)throw Reject("duplicate JSON object key");if(eat('}'))break;need(',');}return J::obj(std::move(o));}
    if(eat('[')){vector<J> a;if(!eat(']'))for(;;){a.push_back(value(depth+1));if(eat(']'))break;need(',');}return J::arr(std::move(a));}
    if(s.compare(p,4,"null")==0){p+=4;return J{};}
    if(s.compare(p,4,"true")==0){p+=4;J j;j.k=J::Bool;j.b=true;return j;}
    if(s.compare(p,5,"false")==0){p+=5;J j;j.k=J::Bool;return j;}
    if(s[p]=='-'||isdigit((unsigned char)s[p])){size_t b=p;if(s[p]=='-')p++;if(p>=s.size()||!isdigit((unsigned char)s[p]))throw Reject("integer required");if(s[p]=='0')p++;else while(p<s.size()&&isdigit((unsigned char)s[p]))p++;if(p<s.size()&&(s[p]=='.'||s[p]=='e'||s[p]=='E'))throw Reject("floating JSON values not supported");int64_t n;try{n=stoll(s.substr(b,p-b));}catch(...){throw Reject("integer overflow");}return J::num(n);}
    throw Reject("unknown JSON token");}
public:
  explicit JSON(const string& text):s(text){}
  J parse(){J j=value(0);ws();if(p!=s.size())throw Reject("trailing bytes");return j;}
};
const J& field(const J& o,const char* n){if(o.k!=J::Object)throw Reject(string("expected JSON object: ")+n);auto it=o.o.find(n);if(it==o.o.end())throw Reject(string("missing JSON field: ")+n);return it->second;}
string txt(const J& o){if(o.k!=J::Text)throw Reject("expected text");return o.s;}
int integer(const J& o){if(o.k!=J::Number||o.n<0||o.n>100000)throw Reject("invalid nonnegative integer");return (int)o.n;}
const vector<J>& sequence(const J& o){if(o.k!=J::Array)throw Reject("expected JSON array");return o.a;}
void keys(const J& o,initializer_list<const char*> names){if(o.k!=J::Object||o.o.size()!=names.size())throw Reject("unexpected object shape");for(auto name:names)field(o,name);}
void condition(bool yes,const string& error){if(!yes)throw Reject(error);}
static unsigned long long kernel_steps=0;
void reset_kernel_budget(){kernel_steps=0;}
void budget(){if(++kernel_steps>300000)throw Reject("kernel step budget exceeded");}
using Context=vector<J>;
// Cycle 62: the global environment is supplied ONLY by the native session.
// It is never read from a Global node or a request-side registry. The
// standalone Cycle 60 executable intentionally has no such environment.
struct KernelGlobal {J type; J body; bool transparent=false; set<string> direct_dependencies;};
using KernelGlobals=map<string,KernelGlobal>;
// Cycle 63: a *small* strictly-positive native fragment. No indexed,
// parameterised, higher-order, mutual or coinductive definitions are admitted.
struct InductiveField { bool self=false; J type; };
struct InductiveConstructor {string origin;vector<InductiveField> fields;};
struct InductiveFamily {string origin;int level=0;vector<InductiveConstructor> constructors;};
using KernelInductives=map<string,InductiveFamily>;
static const KernelInductives* active_inductives=nullptr;
struct InductiveContext {
  const KernelInductives* before;
  explicit InductiveContext(const KernelInductives& x):before(active_inductives){active_inductives=&x;}
  ~InductiveContext(){active_inductives=before;}
  InductiveContext(const InductiveContext&)=delete;
  InductiveContext& operator=(const InductiveContext&)=delete;
};
const InductiveFamily& resolve_family(const string& name){
  condition(active_inductives!=nullptr,"inductive eliminator requires session-owned families");
  auto i=active_inductives->find(name);
  condition(i!=active_inductives->end(),"unknown inductive family");
  return i->second;
}

static const KernelGlobals* active_globals=nullptr;
struct GlobalContext {
  const KernelGlobals* before;
  explicit GlobalContext(const KernelGlobals& globals):before(active_globals){active_globals=&globals;}
  ~GlobalContext(){active_globals=before;}
  GlobalContext(const GlobalContext&)=delete;
  GlobalContext& operator=(const GlobalContext&)=delete;
};
const KernelGlobal& resolve_global(const string& name){
  condition(active_globals!=nullptr,"global reference requires a native-owned signature");
  auto it=active_globals->find(name);
  condition(it!=active_globals->end(),"unknown or forward global reference");
  return it->second;
}

const map<string,vector<string>> constructors={
 {"Global",{"origin"}},{"Fold",{"family","result","scrutinee","branches"}},{"Var",{"index"}},{"Sort",{"level"}},{"Pi",{"domain","codomain"}},
 {"Lam",{"domain","body"}},{"App",{"function","argument"}},
 {"Sigma",{"domain","codomain"}},{"Pair",{"first","second","sigma"}},
 {"Fst",{"pair"}},{"Snd",{"pair"}},{"Unit",{}},{"Star",{}},
 {"Id",{"ty","left","right"}},{"Refl",{"ty","value"}},
 {"J",{"ty","anchor","motive","base","target","path"}},
 {"Let",{"ty","value","body"}},{"Ann",{"term","ty"}}
};
string tag(const J& t){return txt(field(t,"tag"));}
J term(string t,vector<pair<string,J>> children={}){map<string,J> o={{"tag",J::str(t)}};for(auto& x:children)o.emplace(x.first,x.second);return J::obj(std::move(o));}
J index(int i){return term("Var",{{"index",J::num(i)}});}
J sort(int i){return term("Sort",{{"level",J::num(i)}});}
J child(const J& t,const string& name){return field(t,name.c_str());}
// Every branch is a named algebra, not an arbitrary evaluation claim.
vector<pair<string,J>> fold_branches(const J& t){
  const auto& arr=sequence(field(t,"branches"));
  condition(arr.size()<=32,"fold branch count exceeded");
  vector<pair<string,J>> out;
  set<string> seen;
  for(const J& b:arr){
    keys(b,{"origin","algebra"});
    string origin=txt(field(b,"origin"));
    condition(!origin.empty()&&seen.insert(origin).second,"duplicate or empty fold branch");
    out.emplace_back(origin,field(b,"algebra"));
  }
  return out;
}
J make_fold(const string& family,const J& result,const J& scrutinee,
            const vector<pair<string,J>>& arms){
  vector<J> branches;
  for(const auto& a:arms)branches.push_back(J::obj({{"origin",J::str(a.first)},{"algebra",a.second}}));
  return term("Fold",{{"family",J::str(family)},{"result",result},{"scrutinee",scrutinee},
                      {"branches",J::arr(std::move(branches))}});
}

void validate_term(const J& t,int n,int depth=0){budget();if(depth>128||n>128)throw Reject("term depth/scope exceeded");string name=tag(t);auto it=constructors.find(name);if(it==constructors.end())throw Reject("unknown term constructor");condition(t.o.size()==it->second.size()+1,"extra constructor field");
  if(name=="Fold"){
    const string family=txt(child(t,"family"));
    condition(!family.empty()&&family.size()<256,"invalid fold family identity");
    (void)resolve_family(family);
    validate_term(child(t,"result"),n,depth+1);
    validate_term(child(t,"scrutinee"),n,depth+1);
    for(const auto& arm:fold_branches(t))validate_term(arm.second,n,depth+1);
    return;
  }
  for(auto& c:it->second){const J& a=field(t,c.c_str());
    if(name=="Global"&&c=="origin"){
      const string origin=txt(a);condition(!origin.empty()&&origin.size()<256,"invalid global identity");
      (void)resolve_global(origin);
    }else if(c=="index"||c=="level"){
      int v=integer(a);if(c=="index")condition(v<n,"de Bruijn variable out of scope");else condition(v<=1024,"universe level too large");
    }else validate_term(a,n+((name=="Pi"||name=="Sigma")&&c=="codomain")+((name=="Lam"||name=="Let")&&c=="body")+((name=="J"&&c=="motive")?2:0),depth+1);}}
J shift(const J& t,int by,int cutoff=0,int depth=0){budget();string name=tag(t);if(name=="Global")return t;
  if(name=="Fold"){
    vector<pair<string,J>> arms=fold_branches(t);
    for(auto& arm:arms)arm.second=shift(arm.second,by,cutoff,depth);
    return make_fold(txt(child(t,"family")),shift(child(t,"result"),by,cutoff,depth),
       shift(child(t,"scrutinee"),by,cutoff,depth),arms);
  }
  if(name=="Var"){
   int i=integer(child(t,"index"));if(i<depth+cutoff)return index(i);
   int j=i+by;condition(j>=depth&&j>=0,"substitution shift underflow");return index(j);}
  map<string,J> o={{"tag",J::str(name)}};
  for(auto& c:constructors.at(name)){if(c=="level")o.emplace(c,child(t,c));else {
    int delta=((name=="Pi"||name=="Sigma")&&c=="codomain")+((name=="Lam"||name=="Let")&&c=="body")+((name=="J"&&c=="motive")?2:0);
    o.emplace(c,shift(child(t,c),by,cutoff,depth+delta));}}
  return J::obj(std::move(o));}
J subst(const J& t,const vector<J>& repl,int depth=0){budget();string name=tag(t);if(name=="Global")return t;
  if(name=="Fold"){
    vector<pair<string,J>> arms=fold_branches(t);
    for(auto& arm:arms)arm.second=subst(arm.second,repl,depth);
    return make_fold(txt(child(t,"family")),subst(child(t,"result"),repl,depth),
       subst(child(t,"scrutinee"),repl,depth),arms);
  }
  if(name=="Var"){
    int i=integer(child(t,"index"));if(i<depth)return t;int j=i-depth;if((size_t)j<repl.size())return shift(repl[j],depth);return index(i-(int)repl.size());}
  map<string,J> o={{"tag",J::str(name)}};
  for(auto& c:constructors.at(name)){if(c=="level")o.emplace(c,child(t,c));else {
    int delta=((name=="Pi"||name=="Sigma")&&c=="codomain")+((name=="Lam"||name=="Let")&&c=="body")+((name=="J"&&c=="motive")?2:0);
    o.emplace(c,subst(child(t,c),repl,depth+delta));}}
  return J::obj(std::move(o));}
const InductiveConstructor& family_constructor(const InductiveFamily& family,const string& origin){
  for(const auto& c:family.constructors)if(c.origin==origin)return c;
  throw Reject("constructor not owned by fold family");
}
// A fold is the catamorphism of the polynomial functor generated by the
// constructor fields. Recursion is ONLY over immediate constructor children.
// This is a restricted structural termination discipline, not Agda's general
// size-change termination checker.
J norm(const J& t,int n){budget();string name=tag(t);
  if(name=="Global"){
    const KernelGlobal global=resolve_global(txt(child(t,"origin")));
    // Opaque constants are neutral, even when their checked bodies exist.
    return global.transparent?norm(global.body,n):t;
  }
  if(name=="Fold"){
    string family_name=txt(child(t,"family"));
    const InductiveFamily& family=resolve_family(family_name);
    J result=norm(child(t,"result"),n),scrutinee=norm(child(t,"scrutinee"),n);
    auto arms=fold_branches(t);
    for(auto& arm:arms)arm.second=norm(arm.second,n);
    vector<J> arguments;
    J head=scrutinee;
    while(tag(head)=="App"){
      condition(arguments.size()<32,"constructor spine too deep");
      arguments.push_back(child(head,"argument"));
      head=child(head,"function");
    }
    reverse(arguments.begin(),arguments.end());
    if(tag(head)=="Global"){
      string ctor_name=txt(child(head,"origin"));
      for(const auto& ctor:family.constructors)if(ctor.origin==ctor_name){
        condition(arguments.size()==ctor.fields.size(),"partial constructor in fold");
        for(const auto& arm:arms)if(arm.first==ctor_name){
          J result_term=arm.second;
          for(size_t i=0;i<arguments.size();++i){
            J arg=arguments[i];
            if(ctor.fields[i].self)
              arg=norm(make_fold(family_name,result,arg,arms),n);
            result_term=term("App",{{"function",result_term},{"argument",arg}});
          }
          return norm(result_term,n);
        }
        throw Reject("missing constructor branch in fold reduction");
      }
    }
    return make_fold(family_name,result,scrutinee,arms);
  }
  if(name=="Var"||name=="Unit"||name=="Star"||name=="Sort")return t;
  if(name=="Ann")return norm(child(t,"term"),n);
  if(name=="Let")return norm(subst(child(t,"body"),{child(t,"value")}),n);
  if(name=="App"){
    J f=norm(child(t,"function"),n),a=norm(child(t,"argument"),n);
    if(tag(f)=="Lam")return norm(subst(child(f,"body"),{a}),n);
    return term(name,{{"function",f},{"argument",a}});}
  if(name=="Fst"||name=="Snd"){
    J p=norm(child(t,"pair"),n);if(tag(p)=="Pair")return norm(child(p,name=="Fst"?"first":"second"),n);
    return term(name,{{"pair",p}});}
  if(name=="J"){
    J p=norm(child(t,"path"),n),a=norm(child(t,"anchor"),n),y=norm(child(t,"target"),n);
    if(tag(p)=="Refl"){
      J r=norm(child(p,"value"),n);
      condition(r==a&&r==y,"J beta reduction mismatched equality witness");
      return norm(child(t,"base"),n);}
    condition(tag(p)=="Var"||tag(p)=="App"||tag(p)=="Fst"||tag(p)=="Snd"||tag(p)=="J","nonneutral J proof");
    return term(name,{{"ty",norm(child(t,"ty"),n)},{"anchor",a},{"motive",norm(child(t,"motive"),n+2)},{"base",norm(child(t,"base"),n)},{"target",y},{"path",p}});}
  map<string,J> o={{"tag",J::str(name)}};
  for(auto& c:constructors.at(name)){
    if(c=="level")o.emplace(c,child(t,c));else {
      int delta=((name=="Pi"||name=="Sigma")&&c=="codomain")+((name=="Lam"||name=="Let")&&c=="body")+((name=="J"&&c=="motive")?2:0);
      o.emplace(c,norm(child(t,c),n+delta));}}
  return J::obj(std::move(o));}
bool conv(const J& a,const J& b,int n){validate_term(a,n);validate_term(b,n);return norm(a,n)==norm(b,n);}
J infer(const Context& ctx,const J& t);
int universe(const Context& ctx,const J& t){J x=infer(ctx,t);condition(tag(x)=="Sort","expected a type at a universe");return integer(child(x,"level"));}
void check(const Context& ctx,const J& t,const J& expected){universe(ctx,expected);condition(conv(infer(ctx,t),expected,ctx.size()),"dependent judgment rejected");}
Context extend(const Context& ctx,const J& ty){universe(ctx,ty);Context r=ctx;r.push_back(ty);return r;}
void check_context(const Context& ctx){Context c;for(auto& ty:ctx)c=extend(c,ty);}
J infer(const Context& ctx,const J& t){budget();validate_term(t,ctx.size());string name=tag(t);
  if(name=="Global")return resolve_global(txt(child(t,"origin"))).type;
  if(name=="Fold"){
    const string family_name=txt(child(t,"family"));
    const InductiveFamily& family=resolve_family(family_name);
    J result=child(t,"result");
    universe(ctx,result);
    check(ctx,child(t,"scrutinee"),term("Global",{{"origin",J::str(family_name)}}));
    auto arms=fold_branches(t);
    condition(arms.size()==family.constructors.size(),"nonexhaustive or excessive fold arms");
    for(const auto& arm:arms){
      const auto& ctor=family_constructor(family,arm.first);
      J expected=result;
      for(size_t i=ctor.fields.size();i>0;--i){
        const auto& fld=ctor.fields[i-1];
        J domain=fld.self?result:fld.type;
        expected=term("Pi",{{"domain",domain},{"codomain",shift(expected,1)}});
      }
      check(ctx,arm.second,expected);
    }
    return result;
  }
  if(name=="Var"){int i=integer(child(t,"index"));return shift(ctx[ctx.size()-1-i],i+1);}
  if(name=="Sort")return sort(integer(child(t,"level"))+1);
  if(name=="Unit")return sort(0);
  if(name=="Star")return term("Unit");
  if(name=="Pi"||name=="Sigma"){
    J a=child(t,"domain"),b=child(t,"codomain");int u=universe(ctx,a);int v=universe(extend(ctx,a),b);return sort(max(u,v));}
  if(name=="Lam"){
    J a=child(t,"domain");universe(ctx,a);J b=infer(extend(ctx,a),child(t,"body"));return term("Pi",{{"domain",a},{"codomain",b}});}
  if(name=="App"){
    J f=norm(infer(ctx,child(t,"function")),ctx.size());condition(tag(f)=="Pi","application requires dependent Pi");
    J a=child(t,"argument");check(ctx,a,child(f,"domain"));return subst(child(f,"codomain"),{a});}
  if(name=="Pair"){
    J ty=norm(child(t,"sigma"),ctx.size());universe(ctx,child(t,"sigma"));condition(tag(ty)=="Sigma","pair requires dependent Sigma");
    check(ctx,child(t,"first"),child(ty,"domain"));check(ctx,child(t,"second"),subst(child(ty,"codomain"),{child(t,"first")}));return child(t,"sigma");}
  if(name=="Fst"||name=="Snd"){
    J p=child(t,"pair"),ty=norm(infer(ctx,p),ctx.size());condition(tag(ty)=="Sigma","projection requires Sigma");
    if(name=="Fst")return child(ty,"domain");
    return subst(child(ty,"codomain"),{term("Fst",{{"pair",p}})});}
  if(name=="Id"){
    J a=child(t,"ty");int u=universe(ctx,a);check(ctx,child(t,"left"),a);check(ctx,child(t,"right"),a);return sort(u);}
  if(name=="Refl"){
    J a=child(t,"ty"),v=child(t,"value");universe(ctx,a);check(ctx,v,a);return term("Id",{{"ty",a},{"left",v},{"right",v}});}
  if(name=="J"){
    J a=child(t,"ty"),anchor=child(t,"anchor"),y=child(t,"target"),p=child(t,"path"),motive=child(t,"motive");
    universe(ctx,a);check(ctx,anchor,a);Context cy=extend(ctx,a);
    J pathTy=term("Id",{{"ty",shift(a,1)},{"left",shift(anchor,1)},{"right",index(0)}});
    universe(extend(cy,pathTy),motive);
    J refl=term("Refl",{{"ty",a},{"value",anchor}});
    check(ctx,child(t,"base"),subst(motive,{refl,anchor}));
    check(ctx,y,a);check(ctx,p,term("Id",{{"ty",a},{"left",anchor},{"right",y}}));
    return subst(motive,{p,y});}
  if(name=="Let"){
    J a=child(t,"ty"),v=child(t,"value");check(ctx,v,a);
    return subst(infer(extend(ctx,a),child(t,"body")),{v});}
  if(name=="Ann"){
    J a=child(t,"ty");check(ctx,child(t,"term"),a);return a;}
  throw Reject("unsupported term node");}
Context decode_ctx(const J& j){Context r;for(auto& t:sequence(j)){condition(r.size()<64,"context exceeds limit");validate_term(t,r.size());r=extend(r,t);}return r;}
vector<J> terms(const J& j){auto a=sequence(j);condition(a.size()<=64,"sequence exceeds limit");return a;}
void check_morphism(const Context& source,const Context& target,const vector<J>& args){condition(source.size()==args.size(),"substitution arity mismatch");
  vector<J> prefix;
  for(size_t i=0;i<args.size();++i){vector<J> reverse(prefix.rbegin(),prefix.rend());J expected=subst(source[i],reverse);check(target,args[i],expected);prefix.push_back(args[i]);}}
J reindex(const J& t,const vector<J>& args){vector<J> reverse(args.rbegin(),args.rend());return subst(t,reverse);}
struct Entry {string origin;J type;J body;bool has_body=false;};
struct Module {string name;Context ctx;vector<J> binders;vector<string> binder_names;map<string,Entry> members;};
map<string,Module> load_registry(const J& r){map<string,Module> out;for(const J& x:sequence(r)){
  keys(x,{"path","parameters","exports"});Module m;m.name=txt(field(x,"path"));
  for(const J& b:sequence(field(x,"parameters"))){keys(b,{"name","typ"});m.binder_names.push_back(txt(field(b,"name")));J typ=field(b,"typ");m.ctx=extend(m.ctx,typ);m.binders.push_back(typ);}
  for(const J& e:sequence(field(x,"exports"))){keys(e,{"origin","kind","typ","body"});string kind=txt(field(e,"kind"));
    if(kind!="name")continue;
    Entry item;item.origin=txt(field(e,"origin"));item.type=field(e,"typ");
    universe(m.ctx,item.type);item.has_body=field(e,"body").k!=J::Null;
    if(item.has_body){item.body=field(e,"body");check(m.ctx,item.body,item.type);}
    condition(m.members.emplace(item.origin,item).second,"duplicate declaration origin");}
  condition(out.emplace(m.name,std::move(m)).second,"duplicate module path");}
  return out;}
const Module& find_module(const map<string,Module>& modules,const string& name){auto x=modules.find(name);if(x==modules.end())throw Reject("unknown module owner");return x->second;}
struct ReviewCounts {int checked=0;int decls=0;int apps=0;};
// Shared native core review: no client registry parameter, no publication or certificate.
ReviewCounts review_hir(const J& hir,const map<string,Module>& modules){
    keys(hir,{"schema","source_sha256","registry_sha256","base_revision","result_revision","nodes","digest"});
    condition(txt(field(hir,"schema"))=="monad.agda.typed-hir.cycle59.v1","HIR version mismatch");
    for(const char* label : {"source_sha256","registry_sha256","base_revision","result_revision","digest"}) {
      string value=txt(field(hir,label));condition(value.size()==64,"invalid HIR hash/revision length");
      for(char ch:value)condition((ch>='0'&&ch<='9')||(ch>='a'&&ch<='f'),"invalid HIR hash/revision encoding");
    }
    int checked=0,decls=0,apps=0;
    for(const J& n:sequence(field(hir,"nodes"))){condition(++checked<=256,"too many HIR nodes");
      keys(n,{"kind","owner","origin","span","binders","term","typ","frozen","source_context","target_context","arguments","scope_revision"});
      string kind=txt(field(n,"kind")),owner=txt(field(n,"owner"));
      const J& bs=field(n,"binders");const Module* m=nullptr;Context c;
      if(!owner.empty()){m=&find_module(modules,owner);condition(sequence(bs).size()==m->binders.size(),"telescope arity mismatch");
        for(size_t i=0;i<m->binders.size();i++){
          const J& b=sequence(bs)[i];keys(b,{"name","identity","typ"});condition(txt(field(b,"name"))==m->binder_names[i],"renamed dependent binder");
          condition(txt(field(b,"identity"))==owner+"#parameter"+to_string(i),"forged binder identity");
          condition(field(b,"typ")==m->binders[i],"altered telescope type");c=extend(c,m->binders[i]);}}
      else condition(sequence(bs).empty(),"unowned binder context");
      const J& original=field(n,"origin");
      if(kind=="signature"||kind=="body"){
        condition(m&&original.k==J::Text,"declaration owner/origin missing");auto e=m->members.find(txt(original));
        condition(e!=m->members.end(),"origin not exported by frozen registry");const Entry& entry=e->second;
        const J& proposed=field(n,"term"),expected=field(n,"typ");
        if(kind=="signature"){
          condition(expected==entry.type,"signature type differs from frozen registry");
          universe(c,proposed);condition(conv(proposed,entry.type,c.size()),"source annotation differs from frozen type");}
        else{
          condition(entry.has_body&&expected==entry.body,"implementation differs from frozen registry");
          check(c,proposed,entry.type);condition(conv(proposed,entry.body,c.size()),"implementation not definitionally convertible");}
        condition(field(n,"frozen").k==J::Null&&sequence(field(n,"arguments")).empty()&&sequence(field(n,"source_context")).empty()&&sequence(field(n,"target_context")).empty(),"proof-like injection into declaration");
        ++decls;
      }else if(kind=="application"){
        condition(original.k==J::Text,"missing application origin");string original_name=txt(original);const Module& fm=find_module(modules,original_name);
        Context source=decode_ctx(field(n,"source_context")),target=decode_ctx(field(n,"target_context"));
        condition(source==fm.ctx,"module-application source telescope mismatch");
        vector<J> args=terms(field(n,"arguments"));check_morphism(source,target,args);
        condition(field(n,"term").k==J::Null&&field(n,"typ").k==J::Null&&field(n,"frozen").k==J::Null,"application tries to transport theorem evidence");
        for(auto& entry:fm.members){J ty=reindex(entry.second.type,args);universe(target,ty);
          if(entry.second.has_body)check(target,reindex(entry.second.body,args),ty);}
        ++apps;
      }else if(kind=="scope"){
        condition(original.k==J::Text,"scope origin missing");
        condition(field(n,"term").k==J::Null&&field(n,"typ").k==J::Null&&field(n,"frozen").k==J::Null,"scope carries forbidden theorem evidence");
        condition(sequence(field(n,"arguments")).empty()&&sequence(field(n,"source_context")).empty()&&sequence(field(n,"target_context")).empty(),"scope carries substitution evidence");
      }else throw Reject("unsupported HIR node kind");
      condition(sequence(field(n,"span")).size()==3,"invalid source span");for(const J& z:sequence(field(n,"span")))condition(integer(z)>0,"invalid source coordinate");
    }
    return ReviewCounts{checked,decls,apps};
}
#ifndef MONAD_AGDA_KERNEL_REUSE
int main(int argc,char** argv){try{
    condition(argc==2,"usage: monad-agda-independent-kernel INPUT.json");ifstream f(argv[1],ios::binary);
    condition((bool)f,"input file not found");string raw((istreambuf_iterator<char>(f)),{});condition(raw.size()<=1048576,"native input exceeds 1MiB limit");
    J input=JSON(raw).parse();keys(input,{"schema","hir","registry"});
    condition(txt(field(input,"schema"))=="monad.agda.native-review.cycle60.v1","unsupported native input version");
    ReviewCounts counts=review_hir(field(input,"hir"),load_registry(field(input,"registry")));
    int checked=counts.checked,decls=counts.decls,apps=counts.apps;
    cout<<"{\"status\":\"NATIVE_STANDALONE_RECHECKED_NOT_MONADC\",\"trusted\":false,\"checked_nodes\":"<<checked
        <<",\"checked_declarations\":"<<decls<<",\"checked_applications\":"<<apps<<",\"publication\":\"NONE\"}"<<endl;
    return 0;
  }catch(const exception& e){cerr<<"REJECTED: "<<e.what()<<'\n';return 1;}}

#endif // MONAD_AGDA_KERNEL_REUSE
