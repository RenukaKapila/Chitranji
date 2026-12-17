// Conservative local planning: zero guessed credits, no implied official degree audit.
export const canonicalCode=s=>String(s??"").trim().toUpperCase().replace(/\s+/g," ");
const gradeValue=(grade,policy)=>policy?.values.find(x=>x.symbol===grade);
const passed=(row,policy,min)=>{const v=gradeValue(row.grade,policy),m=gradeValue(min,policy);return v?.earns_credit==="yes"&&min!=null&&m?.points!=null&&v.points!=null&&v.points>=m.points};
export function reviewCourses(rows,policy){
 const map=new Map(),conflicts=new Set(),seen=new Set();
 for(const row of rows){
  const code=canonicalCode(row.code),value=gradeValue(row.grade,policy);
  if(!row.confirmed||!code)continue;
  if(seen.has(code)){conflicts.add(code);continue}seen.add(code);
  if(!Number.isFinite(row.credits)||row.credits<=0||row.credits>30||value?.earns_credit!=="yes")continue;
  map.set(code,{...row,code});
 }
 for(const code of conflicts)map.delete(code);
 return {completed:map,conflicts:[...conflicts].sort()};
}
export function matchPlan(plan,rows,policy){
 const {completed,conflicts}=reviewCourses(rows,policy);
 const groups=plan.groups||[],children=new Map();
 for(const g of groups){if(g.parent){const list=children.get(g.parent)||[];list.push(g);children.set(g.parent,list)}}
 const visit=(g)=>{
  const courses=(g.courses||[]).map(c=>{
   const row=completed.get(canonicalCode(c.code));
   const creditsOK=row&&c.credits!=null&&row.credits>=c.credits;
   return {...c,state:!row?"missing":creditsOK&&passed(row,policy,c.min_grade)?"meets_explicit_rule":"candidate_review"};
  });
  const nested=(children.get(g.id)||[]).map(visit);
  const candidates=courses.filter(c=>c.state!=="missing").length+nested.filter(n=>n.state==="candidate_review"||n.state==="explicit_match").length;
  const explicit=courses.filter(c=>c.state==="meets_explicit_rule").length+nested.filter(n=>n.state==="explicit_match").length;
  const count=courses.length+nested.length;
  const manual=["manual","core","elective","choose_credits"].includes(g.kind)||!!g.constraints?.needs_advisor_verification;
  const required=g.kind==="choose_count"?g.count:count;
  const state=manual||!count||required==null?"manual_review":explicit>=required?"explicit_match":candidates>=required?"candidate_review":"incomplete";
  return {...g,state,courses,children:nested};
 };
 return {groups:groups.filter(g=>!g.parent).map(visit),conflicts,completed:[...completed.keys()]};
}
export function prerequisiteSatisfied(expr,done,policy){
 if(!expr||typeof expr!=="object")return false;
 if(expr.manual_condition)return false;
 if(Array.isArray(expr.all))return expr.all.length>0&&expr.all.every(x=>prerequisiteSatisfied(x,done,policy));
 if(Array.isArray(expr.any))return expr.any.some(x=>prerequisiteSatisfied(x,done,policy));
 if(expr.course){const row=done.get(canonicalCode(expr.course));return !!row&&(row.projected===true||expr.min_grade==null||passed(row,policy,expr.min_grade))}
 return false;
}
export function suggestTerms(plan,rows,policy,limit=15){
 if(!Number.isFinite(limit)||limit<1||limit>24)throw new Error("Enter a term credit limit from 1 to 24.");
 const {completed}=reviewCourses(rows,policy),catalog=new Map((plan.course_details||[]).map(c=>[canonicalCode(c.code),c]));
 const required=new Set(),manual=[];
 // Only mandatory, unambiguous groups. Choices, manual requirements and core categories remain separate.
 const groups=plan.groups||[],byId=new Map(groups.map(g=>[g.id,g]));
 for(const g of groups){
  let ancestor=g.parent?byId.get(g.parent):null,optional=false;
  while(ancestor){if(["choose_count","choose_credits","elective","manual"].includes(ancestor.kind))optional=true;ancestor=ancestor.parent?byId.get(ancestor.parent):null}
  if(optional||!["all","course","sequence"].includes(g.kind)){if(!optional)manual.push(g.label);continue}
  for(const c of g.courses||[]){const code=canonicalCode(c.code);if(!completed.has(code))required.add(code)}
 }
 const remaining=[...required].sort(),terms=[],done=new Map(completed);
 for(let k=0;k<12&&remaining.length;k++){
  const take=[],taken=new Set();let hours=0;
  // An explicit simple corequisite pair must be placed in the same term.
  const pending=new Set(remaining),linked=new Map(remaining.map(code=>[code,new Set()]));
  for(const code of remaining)for(const rule of catalog.get(code)?.rules||[]){
   if(rule.relation!=="corequisite"||!rule.expression?.course)continue;
   const other=canonicalCode(rule.expression.course);
   if(pending.has(other)){linked.get(code).add(other);linked.get(other).add(code)}
  }
  for(const code of remaining){
   if(taken.has(code))continue;
   const bundle=new Set([code]);for(const member of bundle)for(const neighbor of linked.get(member)||[])bundle.add(neighbor);
   const participants=[...bundle].map(x=>catalog.get(x));
   if(participants.some(c=>!c||!Number.isFinite(c.credits)||c.credits<=0||!c.rules?.length||c.rules.some(r=>r.status!=="structured"||(r.relation==="corequisite"?(!r.expression?.course||!bundle.has(canonicalCode(r.expression.course))):!prerequisiteSatisfied(r.expression,done,policy)))))continue;
   const sum=participants.reduce((n,c)=>n+c.credits,0);if(hours+sum>limit)continue;
   take.push(...participants);for(const x of bundle)taken.add(x);hours+=sum;
  }
  if(!take.length)break;
  terms.push({credits:hours,courses:take.map(c=>c.code)});
  for(const c of take){remaining.splice(remaining.indexOf(canonicalCode(c.code)),1);done.set(canonicalCode(c.code),{projected:true})}
 }
 return {terms,unplaced:remaining,manual,notes:"Projected sequence assumes meeting every prerequisite minimum grade in planned courses. Concurrent enrollment is conservatively sequenced; offerings, prerequisites not loaded, and advisor rules require verification."};
}
export function transferCandidates(rows,mappings,from,to,planId,policy,planCatalog){
 return rows.map(row=>{
  const code=canonicalCode(row.code), matches=mappings.filter(m=>m.from===from&&m.to===to&&canonicalCode(m.code)===code&&(!m.program||m.program===planId)&&(!m.catalog||!planCatalog||m.catalog===planCatalog));
  const eligible=matches.filter(m=>m.status==="equivalent"||m.status==="conditional");
  const gradeOK=m=>m.min_grade==null||passed(row,policy,m.min_grade);
  const unique=eligible.length===1?eligible[0]:null;
  return {code,grade:row.grade,credits:row.credits,match:unique,state:unique&&row.confirmed&&Number.isFinite(row.credits)&&row.credits>0&&/^[ABCD][+-]?$/.test(row.grade)&&gradeOK(unique)?"candidate_review":matches.length?"manual_review":"no_mapping"};
 });
}
