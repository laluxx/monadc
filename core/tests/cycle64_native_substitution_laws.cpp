// Cycle 64: white-box, separately compiled property gate for the SAME native
// substitution/shift functions used by the Cycle 60--63 session checker.
// This binary is a test executable, not a trusted proof kernel.
#define MONAD_AGDA_KERNEL_REUSE
#include "../Syntax/Agda/native/independent_kernel.cpp"
#include <random>

static std::mt19937 gen(0xC164A6DA);
int randn(int max){return int(gen()%unsigned(max));}
J mk(const string& tagname,initializer_list<pair<string,J>> args={}){
 vector<pair<string,J>> fields(args.begin(),args.end());return term(tagname,fields);
}
J randomized(int n,int depth){
 if(depth==0){int k=randn(n>0?5:4);
  if(n>0&&k==0)return index(randn(n));
  if(k==1)return sort(randn(3));
  if(k==2)return mk("Unit");
  return mk("Star");
 }
 int k=randn(16);
 if(k==0&&n>0)return index(randn(n));
 if(k==1)return mk("Pi",{{"domain",randomized(n,depth-1)}, {"codomain",randomized(n+1,depth-1)}});
 if(k==2)return mk("Sigma",{{"domain",randomized(n,depth-1)}, {"codomain",randomized(n+1,depth-1)}});
 if(k==3)return mk("Lam",{{"domain",randomized(n,depth-1)}, {"body",randomized(n+1,depth-1)}});
 if(k==4)return mk("App",{{"function",randomized(n,depth-1)}, {"argument",randomized(n,depth-1)}});
 if(k==5)return mk("Let",{{"ty",randomized(n,depth-1)}, {"value",randomized(n,depth-1)}, {"body",randomized(n+1,depth-1)}});
 if(k==6)return mk("J",{{"ty",randomized(n,depth-1)}, {"anchor",randomized(n,depth-1)}, {"motive",randomized(n+2,depth-1)}, {"base",randomized(n,depth-1)}, {"target",randomized(n,depth-1)}, {"path",randomized(n,depth-1)}});
 if(k==7)return mk("Pair",{{"first",randomized(n,depth-1)}, {"second",randomized(n,depth-1)}, {"sigma",randomized(n,depth-1)}});
 if(k==8)return mk("Fst",{{"pair",randomized(n,depth-1)}});
 if(k==9)return mk("Snd",{{"pair",randomized(n,depth-1)}});
 if(k==10)return mk("Id",{{"ty",randomized(n,depth-1)}, {"left",randomized(n,depth-1)}, {"right",randomized(n,depth-1)}});
 if(k==11)return mk("Refl",{{"ty",randomized(n,depth-1)}, {"value",randomized(n,depth-1)}});
 if(k==12)return mk("Ann",{{"term",randomized(n,depth-1)}, {"ty",randomized(n,depth-1)}});
 if(k==13)return mk("Fold",{{"family",J::str("M.F")},{"result",randomized(n,depth-1)}, {"scrutinee",randomized(n,depth-1)}, {"branches",J::arr({J::obj({{"origin",J::str("M.zero")},{"algebra",randomized(n,depth-1)}}),J::obj({{"origin",J::str("M.step")},{"algebra",randomized(n,depth-1)}})})}});
 return randomized(n,depth-1);
}
void must(bool yes,const string& what,int i){if(!yes)throw runtime_error(what+" case="+to_string(i));}
int main(){try{
 for(int i=0;i<2100;i++){
  reset_kernel_budget();
  J t=randomized(2,1+i%4),a=randomized(1,i%3),b=randomized(0,i%3);
  must(subst(t,{})==t,"empty substitution identity",i);
  must(shift(t,0)==t,"zero shift",i);
  must(shift(shift(t,1),2)==shift(t,3),"shift composition",i);
  must(subst(shift(t,2),{mk("Unit"),mk("Star")})==t,"weaken-then-drop",i);
  J left=subst(subst(t,{a}),{b});
  J right=subst(t,{subst(a,{b}),b});
  must(left==right,"sequential/simultaneous fusion",i);
 }
 // A hard-coded two-binder motive ensures the random distribution cannot
 // accidentally omit the main dependent-eliminator hygiene obligation.
 J j=mk("J",{{"ty",mk("Unit")},{"anchor",index(0)},
   {"motive",mk("App",{{"function",index(3)},{"argument",index(0)}})},
   {"base",index(1)},{"target",index(0)},{"path",index(1)}});
 J a=index(0),b=mk("Star");
 must(subst(subst(j,{a}),{b})==subst(j,{subst(a,{b}),b}),"J motive binder fusion",2100);
 // Native proof-free tests do not substitute for Agda typechecking.
 cout<<"CYCLE64_NATIVE_SUBSTITUTION_LAWS_PASS 2101\n";
 return 0;
 }catch(const exception& e){cerr<<"CYCLE64_NATIVE_SUBSTITUTION_LAWS_REJECTED "<<e.what()<<"\n";return 1;}}
