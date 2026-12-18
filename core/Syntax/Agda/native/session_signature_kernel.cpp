// Cycle 61 — process-owned, revisioned, transactional reference signature.
// NO PRODUCTION MONADC AUTHORITY. The bootstrap is supplied by the process
// launcher; the frontend cannot replace it through the request channel.
// Cycle 62 adds strictly ordered global references, but NOT inductives,
// termination, positivity, or the production compiler HIR ABI.
#define MONAD_AGDA_KERNEL_REUSE
#include "independent_kernel.cpp"

static constexpr const char* protocol="monad.agda.session.cycle61.v1";
// The old wire protocol remains supported; the new global term is a kernel
// constructor, not a client-provided registration operation.
static constexpr const char* global_policy_transparent="transparent";
static constexpr const char* global_policy_opaque="opaque";

// Collect direct uses *syntactically*, before normalisation. A global name is
// not permission to reference a future declaration: all dependencies must
// already have been checked into the private staged symbol environment.
void collect_global_dependencies(const J& t,set<string>& out,int depth=0){
  condition(depth<128,"dependency expression exceeds depth budget");
  const string name=tag(t);
  if(name=="Global"){
    out.insert(txt(child(t,"origin")));
    return;
  }
  if(name=="Fold"){
    out.insert(txt(child(t,"family")));
    collect_global_dependencies(child(t,"result"),out,depth+1);
    collect_global_dependencies(child(t,"scrutinee"),out,depth+1);
    for(const auto& arm:fold_branches(t)){
      out.insert(arm.first);
      collect_global_dependencies(arm.second,out,depth+1);
    }
    return;
  }
  auto it=constructors.find(name);
  condition(it!=constructors.end(),"unknown constructor in dependency scan");
  for(const string& c:it->second)
    if(c!="index"&&c!="level")collect_global_dependencies(child(t,c),out,depth+1);
}

// Closure of Δ ⊢ A : U and Δ ⊢ t : A to a *closed* dependent constant:
// Π Δ . A and λ Δ . t. It uses the exact de Bruijn telescope from Cycle 60.
J close_global_type(const Context& ctx,J t){
  for(size_t i=ctx.size();i>0;--i)t=term("Pi",{{"domain",ctx[i-1]},{"codomain",t}});
  return t;
}
J close_global_body(const Context& ctx,J t){
  for(size_t i=ctx.size();i>0;--i)t=term("Lam",{{"domain",ctx[i-1]},{"body",t}});
  return t;
}
void register_global(KernelGlobals& globals,const Module& module,const Entry& entry,bool transparent){
  // A declaration without a checked body is not made available as an axiom.
  condition(entry.has_body,"global definitions require a checked body");
  set<string> dependencies;
  collect_global_dependencies(entry.type,dependencies);
  collect_global_dependencies(entry.body,dependencies);
  for(const string& dependency:dependencies)
    condition(globals.find(dependency)!=globals.end(),"forward, self or cyclic global dependency");
  KernelGlobal g{close_global_type(module.ctx,entry.type),
                 close_global_body(module.ctx,entry.body),transparent,dependencies};
  condition(globals.emplace(entry.origin,std::move(g)).second,"duplicate global identity");
}
KernelGlobals bootstrap_globals(const map<string,Module>& signature){
  KernelGlobals result;
  // The inherited Cycle 61 bootstrap is checked without global references.
  // Initial postulates remain registry entries, NOT valid global evidence.
  for(const auto& owner:signature)
    for(const auto& item:owner.second.members)
      if(item.second.has_body)register_global(result,owner.second,item.second,true);
  return result;
}

static constexpr const char* bootstrap_protocol="monad.agda.session-bootstrap.cycle61.v1";

// A monotonically advancing process-local revision detects stale proposals.
// It is neither an authenticating signature nor a cryptographic proof.
struct Session {
  map<string,Module> signature;
  KernelGlobals globals;
  KernelInductives inductives;
  uint64_t revision=0;
  explicit Session(const J& initial) {
    keys(initial,{"schema","registry"});
    condition(txt(field(initial,"schema"))==bootstrap_protocol,"invalid bootstrap version");
    const auto& entries=sequence(field(initial,"registry"));
    condition(entries.size()<=128,"too many bootstrap modules");
    for(const J& module:entries){
      keys(module,{"path","parameters","exports"});
      for(const J& entry:sequence(field(module,"exports"))){
        keys(entry,{"origin","kind","typ","body"});
        condition(txt(field(entry,"kind"))=="name","unsupported bootstrap export kind");
      }
    }
    reset_kernel_budget();
    signature=load_registry(field(initial,"registry"));
    globals=bootstrap_globals(signature);
  }
};

string read_bounded(ifstream& stream){
  string raw;char c;
  while(stream.get(c)){
    condition(raw.size()<1048576,"bootstrap file exceeds 1MiB");raw.push_back(c);
  }
  condition((bool)stream.eof(),"bootstrap read failed");
  return raw;
}

// Never permit unbounded line buffering or malformed truncated requests.
bool read_request(istream& stream,string& line){
  line.clear();char c;
  while(stream.get(c)){
    if(c=='\n')return true;
    condition(line.size()<1048576,"request exceeds 1MiB");
    line+=c;
  }
  if(!stream.eof())throw Reject("request stream failed");
  return !line.empty();
}

string safe_json_string(const string& raw){
  string result="\"";
  for(unsigned char c:raw){
    if(c=='"'||c=='\\'){result+='\\';result+=char(c);}
    else if(c<32){result+='?';}
    else result+=char(c);
  }
  return result+'"';
}

J inspect_dependencies(Session& session,const J& command){
  keys(command,{"schema","op"});
  vector<J> edges;
  for(const auto& definition:session.globals){
    vector<J> deps;
    for(const auto& dep:definition.second.direct_dependencies)deps.push_back(J::str(dep));
    J policy=J::str(definition.second.transparent?"transparent":"opaque");
    edges.push_back(J::obj({{"origin",J::str(definition.first)},
                            {"dependencies",J::arr(std::move(deps))},
                            {"transparency",policy}}));
  }
  J trusted;trusted.k=J::Bool;trusted.b=false;
  return J::obj({{"status",J::str("SESSION_GLOBAL_DAG_NOT_MONADC")},
                 {"revision",J::num(session.revision)},
                 {"globals",J::arr(std::move(edges))},
                 {"trusted",trusted},{"publication",J::str("NONE")}});
}

J inspect(Session& session,const J& command){
  keys(command,{"schema","op"});
  int declarations=0;
  for(const auto& m:session.signature)declarations+=(int)m.second.members.size();
  return J::obj({{"status",J::str("SESSION_SNAPSHOT_NOT_MONADC")},
    {"revision",J::num(session.revision)},
    {"modules",J::num(session.signature.size())},
    {"declarations",J::num(declarations)},
    {"trusted",[](){J x;x.k=J::Bool;x.b=false;return x;}()},
    {"publication",J::str("NONE")}});
}

void admit_into(map<string,Module>& staged,KernelGlobals& globals,const J& declarations){
  const auto& proposals=sequence(declarations);
  condition(!proposals.empty()&&proposals.size()<=64,"expected 1..64 declarations");
  for(const J& proposal:proposals){
    condition(proposal.k==J::Object,"invalid declaration proposal");
    condition(proposal.o.size()==4 || proposal.o.size()==5,"unexpected declaration fields");
    keys(proposal,proposal.o.size()==4
      ?initializer_list<const char*>{"owner","origin","typ","body"}
      :initializer_list<const char*>{"owner","origin","typ","body","transparency"});
    bool transparent=true;
    if(proposal.o.size()==5){
      string policy=txt(field(proposal,"transparency"));
      condition(policy==global_policy_transparent||policy==global_policy_opaque,
                "unknown unfolding policy");
      transparent=policy==global_policy_transparent;
    }
    string owner=txt(field(proposal,"owner")),origin=txt(field(proposal,"origin"));
    auto it=staged.find(owner);
    condition(it!=staged.end(),"unknown declaration module");
    condition(origin.size()>owner.size()+1 && origin.compare(0,owner.size()+1,owner+".")==0,
              "new declaration must belong to module prefix");
    condition(origin.substr(owner.size()+1).find('.')==string::npos,
              "new declaration may not spoof nested module ownership");
    Module& m=it->second;
    condition(m.members.find(origin)==m.members.end(),"duplicate declaration identity");
    const J& ty=field(proposal,"typ"),body=field(proposal,"body");
    // No postulates or type-only admissions; globals resolve only from staged checked definitions.
    validate_term(ty,m.ctx.size());validate_term(body,m.ctx.size());
    universe(m.ctx,ty);check(m.ctx,body,ty);
    Entry checked;checked.origin=origin;checked.type=ty;checked.body=body;checked.has_body=true;
    condition(m.members.emplace(origin,std::move(checked)).second,"duplicate declaration");
    // The staged global environment is extended *after* the current type
    // and body have been checked. Self/forward references fail closed.
    register_global(globals,m,m.members.at(origin),transparent);
  }
}

// Construct output only after checking all members. On failure, the caller
// leaves Session unchanged; there is no intermediate signature publication.
J submit(Session& session,const J& command){
  keys(command,{"schema","op","expected_revision","hir","declarations"});
  condition((uint64_t)integer(field(command,"expected_revision"))==session.revision,
            "stale signature revision");
  const J& hir=field(command,"hir"),d=field(command,"declarations");
  condition(hir.k!=J::Null || !sequence(d).empty(),"empty submission");
  condition(session.revision<100000,"session revision limit");
  ReviewCounts counts;
  bool committing=!sequence(d).empty();
  // All checks take place against owned, non-client supplied environments.
  // The staged environment is separate from the visible snapshot; a failed
  // submission cannot publish even the first definition of a batch.
  map<string,Module> staged=session.signature;
  KernelGlobals staged_globals=session.globals;
  {
    GlobalContext scope(staged_globals);
    InductiveContext inductive_scope(session.inductives);
    if(hir.k!=J::Null)counts=review_hir(hir,session.signature);
    if(committing)admit_into(staged,staged_globals,d);
  }
  if(committing){
    session.signature.swap(staged);
    session.globals.swap(staged_globals);
    ++session.revision;
  }
  J trusted;trusted.k=J::Bool;trusted.b=false;
  return J::obj({{"status",J::str(committing?"SESSION_LOCAL_ADMITTED_NOT_MONADC":"NATIVE_SESSION_RECHECKED_NOT_MONADC")},
    {"revision",J::num(session.revision)},
    {"checked_nodes",J::num(counts.checked)},
    {"checked_declarations",J::num(counts.decls)},
    {"checked_applications",J::num(counts.apps)},
    {"admitted_declarations",J::num(committing?sequence(d).size():0)},
    {"trusted",trusted},
    {"publication",J::str(committing?"SESSION_LOCAL_ONLY":"NONE")}});
}

// Cycle 63 admission: closed, ordinary inductives with direct strictly-positive
// recursive fields. The standalone native checker synthesizes constructor types:
// no client-supplied constructor theorem is accepted.
void add_inductives(map<string,Module>& staged,KernelGlobals& globals,
                    KernelInductives& inductives,const J& families){
  const auto& batch=sequence(families);
  condition(!batch.empty()&&batch.size()<=8,"expected 1..8 inductive families");
  for(const J& item:batch){
    keys(item,{"owner","origin","level","constructors"});
    const string owner=txt(field(item,"owner")),origin=txt(field(item,"origin"));
    int level=integer(field(item,"level"));
    condition(level<=16,"inductive universe level exceeded");
    auto module_it=staged.find(owner);
    condition(module_it!=staged.end(),"unknown inductive owner");
    Module& m=module_it->second;
    condition(m.ctx.empty(),"parameterised inductive families are not yet supported");
    condition(origin.size()>owner.size()+1&&origin.compare(0,owner.size()+1,owner+".")==0&&
              origin.substr(owner.size()+1).find('.')==string::npos,"inductive family owner mismatch");
    condition(m.members.count(origin)==0&&globals.count(origin)==0,"duplicate inductive family");
    InductiveFamily family;family.origin=origin;family.level=level;
    const auto& cs=sequence(field(item,"constructors"));
    condition(cs.size()<=16,"inductive constructor budget exceeded");
    // Provisional family identity is available ONLY in private staging. No
    // constructor is visible until its fields have passed positivity checks.
    condition(globals.emplace(origin,KernelGlobal{sort(level),J{},false,{}}).second,
              "duplicate family identity");
    Entry ty;ty.origin=origin;ty.type=sort(level);
    condition(m.members.emplace(origin,ty).second,"duplicate family export");
    set<string> names;
    for(const J& c:cs){
      keys(c,{"origin","fields"});
      string cname=txt(field(c,"origin"));
      condition(cname.size()>owner.size()+1&&cname.compare(0,owner.size()+1,owner+".")==0&&
        cname.substr(owner.size()+1).find('.')==string::npos,"constructor owner mismatch");
      condition(cname!=origin&&names.insert(cname).second&&m.members.count(cname)==0&&
                globals.count(cname)==0,"duplicate constructor identity");
      const auto& args=sequence(field(c,"fields"));
      condition(args.size()<=12,"constructor field count exceeded");
      InductiveConstructor ctor;ctor.origin=cname;
      J result=term("Global",{{"origin",J::str(origin)}});
      for(const J& f:args){
        condition(f.k==J::Object,"invalid constructor field");
        string kind=txt(field(f,"kind"));
        if(kind=="recursive"){
          keys(f,{"kind"});ctor.fields.push_back({true,J{}});
        } else if(kind=="constant"){
          keys(f,{"kind","typ"});J fty=field(f,"typ");
          validate_term(fty,0);
          // A direct recursive field is represented by 'recursive'. All
          // other occurrences of this family are refused, even when positive
          // in a higher-order type. Avoid claiming full Agda positivity.
          set<string> refs;collect_global_dependencies(fty,refs);
          condition(refs.count(origin)==0,"inductive occurrence in constant field");
          J normal=norm(fty,0);refs.clear();collect_global_dependencies(normal,refs);
          condition(refs.count(origin)==0,"hidden inductive occurrence in constant field");
          universe({},fty);
          ctor.fields.push_back({false,fty});
        }else throw Reject("unsupported constructor field kind");
      }
      for(size_t i=ctor.fields.size();i>0;--i){
        const auto& fld=ctor.fields[i-1];
        result=term("Pi",{{"domain",fld.self?term("Global",{{"origin",J::str(origin)}}):fld.type},
                          {"codomain",shift(result,1)}});
      }
      universe({},result);
      condition(globals.emplace(cname,KernelGlobal{result,J{},false,{origin}}).second,
                "duplicate constructor global");
      Entry e;e.origin=cname;e.type=result;
      condition(m.members.emplace(cname,e).second,"duplicate constructor export");
      family.constructors.push_back(std::move(ctor));
    }
    condition(inductives.emplace(origin,std::move(family)).second,"duplicate inductive owner");
  }
}

J inspect_inductives(Session& session,const J& command){
  keys(command,{"schema","op"});
  vector<J> families;
  for(const auto& kv:session.inductives){
    vector<J> ctors;
    for(const auto& c:kv.second.constructors){
      vector<J> fields;
      for(const auto& f:c.fields)fields.push_back(f.self?J::str("recursive"):J::str("constant"));
      ctors.push_back(J::obj({{"origin",J::str(c.origin)},
                               {"fields",J::arr(std::move(fields))}}));
    }
    families.push_back(J::obj({{"origin",J::str(kv.first)},
      {"level",J::num(kv.second.level)},{"constructors",J::arr(std::move(ctors))}}));
  }
  J trusted;trusted.k=J::Bool;
  return J::obj({{"status",J::str("SESSION_INDUCTIVES_NOT_MONADC")},
      {"revision",J::num(session.revision)},{"families",J::arr(std::move(families))},
      {"trusted",trusted},{"publication",J::str("NONE")}});
}

J submit_inductive(Session& session,const J& command){
  keys(command,{"schema","op","expected_revision","families"});
  condition((uint64_t)integer(field(command,"expected_revision"))==session.revision,
            "stale signature revision");
  condition(session.revision<100000,"session revision limit");
  map<string,Module> staged=session.signature;
  KernelGlobals globals=session.globals;
  KernelInductives families=session.inductives;
  {
    GlobalContext gc(globals);
    InductiveContext ic(families);
    add_inductives(staged,globals,families,field(command,"families"));
  }
  session.signature.swap(staged);
  session.globals.swap(globals);
  session.inductives.swap(families);
  ++session.revision;
  J trusted;trusted.k=J::Bool;
  return J::obj({{"status",J::str("SESSION_INDUCTIVE_ADMITTED_NOT_MONADC")},
    {"revision",J::num(session.revision)},
    {"admitted_families",J::num(sequence(field(command,"families")).size())},
    {"trusted",trusted},{"publication",J::str("SESSION_LOCAL_ONLY")}});
}


void encode_json(ostream& out,const J& j){
  switch(j.k){
    case J::Null:out<<"null";break;
    case J::Bool:out<<(j.b?"true":"false");break;
    case J::Number:out<<j.n;break;
    case J::Text:out<<safe_json_string(j.s);break;
    case J::Array:{out<<'[';bool first=true;for(const J& x:j.a){if(!first)out<<',';first=false;encode_json(out,x);}out<<']';break;}
    case J::Object:{out<<'{';bool first=true;for(const auto& kv:j.o){if(!first)out<<',';first=false;out<<safe_json_string(kv.first)<<':';encode_json(out,kv.second);}out<<'}';break;}
  }
}

int main(int argc,char** argv){
  try{
    condition(argc==2,"usage: monad-agda-session-kernel BOOTSTRAP.json");
    ifstream input(argv[1],ios::binary);
    condition((bool)input,"bootstrap file not found");
    Session session(JSON(read_bounded(input)).parse());
    string line;
    for(unsigned long long messages=0;messages<10000;messages++){
      bool has_line;
      try{has_line=read_request(cin,line);}catch(const exception& e){
        cerr<<"REJECTED: "<<e.what()<<'\n';return 1;
      }
      if(!has_line)return 0;
      try{
        reset_kernel_budget();
        const J command=JSON(line).parse();
        const string schema=txt(field(command,"schema"));
        condition(schema==protocol,"incorrect request protocol");
        const string op=txt(field(command,"op"));
        J response;
        if(op=="inspect")response=inspect(session,command);
        else if(op=="dependencies")response=inspect_dependencies(session,command);
        else if(op=="submit")response=submit(session,command);
        else if(op=="inductives")response=inspect_inductives(session,command);
        else if(op=="submit_inductive")response=submit_inductive(session,command);
        else throw Reject("unknown session operation");
        encode_json(cout,response);cout<<'\n'<<flush;
      }catch(const exception& e){
        // No admission and no revision change on any failed request.
        J failure=J::obj({{"status",J::str("REJECTED")},
          {"revision",J::num(session.revision)},
          {"reason",J::str(e.what())},
          {"publication",J::str("NONE")}});
        encode_json(cout,failure);cout<<'\n'<<flush;
      }
    }
    cerr<<"REJECTED: session request budget exceeded\n";return 1;
  }catch(const exception& e){cerr<<"REJECTED: "<<e.what()<<'\n';return 1;}
}
