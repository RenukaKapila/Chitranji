const $=id=>document.getElementById(id);
const el=(tag,attrs={},...children)=>{
  const node=document.createElement(tag);
  for(const [k,v] of Object.entries(attrs)){
    if(v===null||v===undefined)continue;
    if(k==="class")node.className=v;
    else if(k==="text")node.textContent=v;
    else if(k.startsWith("on")&&typeof v==="function")node.addEventListener(k.slice(2),v);
    else if(k==="value")node.value=v;
    else if(k==="disabled")node.disabled=!!v;
    else node.setAttribute(k,String(v));
  }
  for(const child of children.flat())if(child!==null&&child!==undefined)node.append(child instanceof Node?child:document.createTextNode(String(child)));
  return node;
};
const set=(id,...nodes)=>$(id).replaceChildren(...nodes);
const fmt=n=>Number(n).toLocaleString("en-US");
const category=c=>String(c||"").replaceAll("_"," ").replace(/\b\w/g,x=>x.toUpperCase());
const api=async(path,params={})=>{
  const u=new URL("/api/v1/"+path,location.origin);for(const [k,v] of Object.entries(params))if(v!==""&&v!==null&&v!==undefined)u.searchParams.set(k,v);
  const res=await fetch(u,{headers:{Accept:"application/json"}});if(!res.ok)throw new Error("Academic data request failed ("+res.status+")");return res.json();
};
function showError(e){$("error").textContent=e.message||String(e);$("error").hidden=false}
const clearError=()=>{$("error").hidden=true};
const safeURL=v=>{try{const u=new URL(v);return u.protocol==="https:"&&!u.username&&!u.password?u.href:null}catch{return null}};
const external=(label,url,cls="source-ref")=>{const target=safeURL(url);return target?el("a",{class:cls,href:target,target:"_blank",rel:"noopener noreferrer"},label):el("span",{class:cls},label)};
const chip=(label,type="")=>el("span",{class:"chip "+type},label);
let release,sources={},selected=null,schoolOffset=0,schoolTotal=0,schoolRequest=0,schoolQueryTimer,detailRequest=0,programRequest=0,programOffset=0,currentPlan=null,courseCounter=0;
const SCHOOL_LIMIT=18,PROGRAM_LIMIT=12;
let activeView="home";
const sourceLink=(id,label)=>{
  const s=sources[id];return s?external(label||s.publisher+" · "+s.observed_on,s.url):el("span",{class:"source-ref"},"Source unavailable");
};
function nav(view){
  activeView=view;
  for(const id of ["home","explore","gpa","graduation","sources"])$(id).hidden=id!==view;
  const names={home:"Overview",explore:"Explore schools",gpa:"GPA planner",graduation:"Degree planner",sources:"Data & trust"};$("view-name").textContent=names[view];
  document.querySelectorAll(".navbtn").forEach(b=>{b.classList.toggle("active",b.dataset.view===view);if(b.dataset.view===view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current")});
  if(view==="gpa")renderGPA();if(view==="graduation")renderDegree();
  window.scrollTo({top:0,behavior:"auto"});
}
document.querySelectorAll(".navbtn").forEach(b=>b.addEventListener("click",()=>nav(b.dataset.view)));
$("to-sources").addEventListener("click",()=>nav("sources"));
document.querySelectorAll("[data-go]").forEach(b=>b.addEventListener("click",()=>nav(b.dataset.go)));
$("home-school-select").addEventListener("click",()=>nav("explore"));
$("home-search-form").addEventListener("submit",event=>{
  event.preventDefault();
  $("school-search").value=$("home-search").value.trim();
  $("category").value="";schoolOffset=0;nav("explore");loadSchools();
  $("school-search").focus();
});
function renderHomeSchool(){
  $("home-school-name").textContent=selected?.name||"Choose your college";
  $("home-school-detail").textContent=selected
    ? [selected.city,selected.current_grading?"Reviewed GPA scale available":"GPA scale not yet available",selected.detailed_plans?selected.detailed_plans+" catalog outlines":"No catalog outline yet"].filter(Boolean).join(" · ")
    : "Your GPA and degree planner use the school you select.";
  $("home-school-select").textContent=selected?"Change college →":"Explore colleges →";
}

function renderStatus(){
  const entries=[[release.school_records,"Institution / campus records"],[release.raw_state_rows,"State inventory source rows"],[release.cross_source_completion_signals,"Program/award completion signals"],[release.current_grading_schools,"Schools with current GPA rules"]];
  $("home-snapshot").textContent="Reviewed snapshot · "+release.as_of;
  set("home-stats",...[[release.school_records,"Institution / campus records"],[release.current_grading_schools,"Schools with loaded current GPA scales"],[release.detailed_plans,"Starter catalog plans"]].map(([v,t])=>el("div",{class:"home-stat"},el("strong",{},fmt(v)),el("span",{},t))));
  set("stats",...entries.map(([v,t])=>el("div",{class:"stat"},el("strong",{},fmt(v)),el("span",{},t))));
  $("side-date").textContent="Snapshot · "+release.as_of;$("footer-date").textContent=release.as_of;
  set("gate-list",...release.data_gates_passed.map(g=>el("li",{},g)));
  $("source-summary").textContent=fmt(release.unmatched_source_rows)+" unresolved inventory rows and "+fmt(release.invalid_matched_rows)+" source anomalies are excluded from student search. "+release.detailed_plans+" starter program plans are available. Latest reviewed observations: "+release.as_of+". This release is not an unattended live feed.";
  set("sources-list",...Object.values(sources).map(s=>el("article",{class:"source-record"},external(s.title,s.url,""),el("p",{},s.publisher+" · "+s.observed_on+" · "+s.review_status.replaceAll("_"," ")),el("p",{},s.notes))));
}
async function loadSchools(){
  clearError();const seq=++schoolRequest;
  try{
    const data=await api("schools",{q:$("school-search").value,category:$("category").value,offset:schoolOffset,limit:SCHOOL_LIMIT,state:"Texas"});if(seq!==schoolRequest)return;
    schoolTotal=data.total;$("school-count").textContent=fmt(data.total)+" records";$("school-page").textContent=data.total?((data.offset+1)+"–"+Math.min(data.total,data.offset+data.items.length)):"0";
    $("school-prev").disabled=schoolOffset===0;$("school-next").disabled=schoolOffset+SCHOOL_LIMIT>=schoolTotal;
    set("schools",...(data.items.length?data.items.map(s=>el("button",{class:"school-item"+(s.id===selected?.id?" selected":""),"data-school":s.id,onclick:()=>selectSchool(s.id)},el("strong",{},s.name),el("span",{class:"small"},[s.city,category(s.category)].filter(Boolean).join(" · ")),el("span",{class:"small"},fmt(s.program_count)+" listed program/award entries"+(s.current_grading?" · GPA rules":"")))):[el("div",{class:"empty"},"No matching school records.")]));
  }catch(e){if(seq===schoolRequest)showError(e)}
}
$("school-search").addEventListener("input",()=>{clearTimeout(schoolQueryTimer);schoolQueryTimer=setTimeout(()=>{schoolOffset=0;loadSchools()},180)});
$("category").addEventListener("change",()=>{schoolOffset=0;loadSchools()});
$("school-prev").addEventListener("click",()=>{schoolOffset=Math.max(0,schoolOffset-SCHOOL_LIMIT);loadSchools()});
$("school-next").addEventListener("click",()=>{schoolOffset+=SCHOOL_LIMIT;loadSchools()});
async function selectSchool(id){
  const hasEntries=Boolean($("prior-gpa").value||$("prior-credits").value||$("applied-credits").value||[...$("course-rows").querySelectorAll("input,select")].some(input=>input.value));
  if(selected&&selected.id!==id&&hasEntries&&!window.confirm("Changing schools will clear your current private GPA and credit entries. Continue?"))return;
  const seq=++detailRequest;++programRequest;++planRequest;const previous=selected?.id;
  $("school-detail").replaceChildren(el("div",{class:"loading"},"Loading school…"));clearError();
  try{
    const s=await api("schools/"+id);if(seq!==detailRequest)return;selected=s;programOffset=0;currentPlan=null;
    if(previous&&previous!==s.id){clearStudentEntries();$("applied-credits").value=""}
    document.querySelectorAll(".school-item").forEach(b=>b.classList.toggle("selected",b.dataset.school===id));
    renderSchool();renderHomeSchool();
    if(activeView==="gpa")renderGPA();if(activeView==="graduation")renderDegree();
  }catch(e){if(seq===detailRequest){if(selected)renderSchool();else set("school-detail",el("div",{class:"empty"},"School data could not be loaded. Select a school to try again."));showError(e)}}
}
function renderSchool(){
  const s=selected;
  const head=el("div",{class:"detail-head"},el("h2",{class:"school-title"},s.name),
    el("p",{class:"school-meta"},[s.city,category(s.category)].filter(Boolean).join(" · ")),
    el("div",{class:"coverage-line"},chip(s.identity_sources+" registry observations","ok"),chip(s.current_grading?"Current GPA scale":"GPA rules not loaded",s.current_grading?"ok":"warn"),chip(s.detailed_plans?s.detailed_plans+" starter degree plans":"Degree plans not verified",s.detailed_plans?"ok":"warn")),
    el("div",{class:"detail-actions"},el("button",{class:"primary",onclick:()=>nav("gpa")},"GPA planner"),el("button",{class:"secondary",onclick:()=>nav("graduation")},"Degree planner"),s.website?external("Official school website",s.website):null));
  const evidence=el("details",{class:"program-row"},el("summary",{},el("strong",{},"School identity & sources")),el("div",{class:"evidence"},...s.registry.map(r=>el("div",{},el("p",{},r.name+" · "+r.status.replaceAll("_"," ")+" · "+r.method.replaceAll("_"," ")),sourceLink(r.source)))));
  const body=el("div",{class:"detail-content"},evidence,
    el("div",{class:"detail-title"},el("h3",{},"Program explorer"),el("p",{id:"program-count"},"Loading…")),
    el("p",{class:"small muted"},"Official state inventory listings. Supporting credit and historical completion observations do not certify a catalog degree plan."),
    el("div",{class:"program-filters"},el("div",{},el("label",{for:"program-search"},"Search programs"),el("input",{id:"program-search",type:"search",placeholder:"e.g. Data science",autocomplete:"off"})),el("div",{},el("label",{for:"program-level"},"Award level"),el("select",{id:"program-level"},...Object.entries({"":"All award levels",A:"Associate",B:"Bachelor",M:"Master",D:"Doctorate",P:"Professional",C:"Certificate",E:"Enhanced skills",O:"Occupational skills",T:"Advanced technical","?":"Unspecified"}).map(([k,v])=>el("option",{value:k},v))))),
    el("div",{class:"program-filters"},el("div",{},el("label",{for:"evidence-filter"},"Supporting evidence"),el("select",{id:"evidence-filter"},el("option",{value:""},"All listed programs"),el("option",{value:"historic"},"Positive historical completions"),el("option",{value:"minimum"},"Minimum-credit candidates")))),
    el("div",{class:"program-list",id:"program-list"}),
    el("div",{class:"pager"},el("button",{id:"program-prev",class:"ghost",onclick:()=>{programOffset=Math.max(0,programOffset-PROGRAM_LIMIT);loadPrograms()}},"Previous"),el("span",{id:"program-page"}),el("button",{id:"program-next",class:"ghost",onclick:()=>{programOffset+=PROGRAM_LIMIT;loadPrograms()}},"Next")));
  $("school-detail").replaceChildren(head,body);
  let timer;
  $("program-search").addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(()=>{programOffset=0;loadPrograms()},180)});
  $("program-level").addEventListener("change",()=>{programOffset=0;loadPrograms()});$("evidence-filter").addEventListener("change",()=>{programOffset=0;loadPrograms()});loadPrograms();
}
async function loadPrograms(){
  if(!selected||!$("program-list"))return;
  const seq=++programRequest,id=selected.id;
  try{
    const d=await api("schools/"+id+"/programs",{q:$("program-search").value,level:$("program-level").value,evidence:$("evidence-filter").value,offset:programOffset,limit:PROGRAM_LIMIT});if(seq!==programRequest||selected.id!==id)return;
    $("program-count").textContent=fmt(d.total)+" program/award entries";$("program-page").textContent=d.total?(d.offset+1)+"–"+Math.min(d.total,d.offset+d.items.length):"0";
    $("program-prev").disabled=programOffset===0;$("program-next").disabled=programOffset+PROGRAM_LIMIT>=d.total;
    set("program-list",...(d.items.length?d.items.map(p=>programCard(p,d.levels)):[el("div",{class:"empty"},"No matching state listings. Missing data does not mean the school has no programs.")]));
  }catch(e){if(seq===programRequest)showError(e)}
}
function programCard(p,levels){
  const unique=[...new Set(p.source_rows.map(r=>r.source))];
  const evidence=el("div",{class:"evidence"},
    el("p",{},el("strong",{},"State inventory: "),"Listed under CIP "+p.cip+" · "+levels[p.level]),
    ...unique.map(x=>sourceLink(x,"THECB inventory · "+sources[x]?.observed_on)),
    ...[...new Set(p.source_rows.flatMap(r=>r.footnotes))].map(t=>el("p",{class:"small muted"},"Source note: "+t)),
    el("p",{},el("strong",{},"Minimum credit candidates")),
    ...(p.minimum.length?p.minimum.map(m=>el("p",{},m.title+" · "+m.credential+" · "+(m.hours===null?"Hours unknown":m.hours+" minimum hours")," ",sourceLink(m.source,"State report"))):[el("p",{class:"muted"},"No matching minimum-credit record loaded.")]),
    el("p",{},el("strong",{},"Federal historical completion evidence")),
    ...(p.completion.length?p.completion.map(c=>el("p",{},(c.count===null?"Count unknown":c.count+" recorded completions")+" · "+(c.major===1?"First major":"Second major")+" · "+c.period_start+" to "+c.period_end," ",sourceLink(c.source,"IPEDS"))):[el("p",{class:"muted"},"No matching federal CIP/award evidence loaded. This is not evidence that the program is unavailable.")]),
    el("p",{class:"small muted"},"Matches use institution, CIP and broad award. A state minimum is not necessarily a specific degree-plan total; completions are historical, not a guarantee of present availability. Certificates and concentrations are not inferred."));
  return el("details",{class:"program-row"},el("summary",{},el("strong",{},p.title),chip(levels[p.level]||"Unspecified"),p.corroborated?chip("Historical signal","ok"):null,p.minimum.length?chip("Credit evidence","ok"):null),
    el("div",{class:"meta"},"CIP "+p.cip+" · State listing"),evidence);
}
function activeGrade(){return selected?.grading.find(g=>!g.historical)||null}
function clearStudentEntries(){
  set("course-rows");$("prior-gpa").value="";$("prior-credits").value="";$("term-gpa").textContent="—";$("total-gpa").textContent="—";$("planned-hours").textContent="0";
}
function renderGPA(){
  const g=activeGrade();$("gpa-school").textContent=selected?selected.name:"Select a school in Explore schools.";
  set("grade-scale",...(g?g.values.filter(x=>x.counts===1).map(x=>el("span",{},x.symbol+" = "+x.points)):[el("span",{class:"chip warn"},"No current school-specific GPA scale")]));
  set("grade-source",...(g?[sourceLink(g.source,"Official grading source · "+g.catalog)]:[]));
  const policies=selected?.policies.filter(p=>p.type==="course_repeat")||[];
  $("gpa-policy").textContent=g?(policies.length?policies.map(p=>p.summary).join(" "):"Repeat and special-grade exceptions require manual review."):"Current official grading policies are still being collected for this school. Select an institution with a loaded policy.";
  if(policies.length)$("grade-source").append(...policies.map(p=>sourceLink(p.source,"Repeat policy source")));
  $("add-course").disabled=!g;$("prior-gpa").disabled=!g;$("prior-credits").disabled=!g;
  if(!g){clearStudentEntries();$("gpa-warning").textContent="No GPA calculation until a current school-specific scale is available.";return}
  if(!$("course-rows").children.length)for(let i=0;i<3;i++)addCourse();
  calcGPA();
}
function addCourse(){
  const g=activeGrade();if(!g||$("course-rows").children.length>=30)return;
  const id=++courseCounter;
  const name=el("input",{id:"course-name-"+id,type:"text",maxlength:60,placeholder:"Course (optional)",autocomplete:"off"});
  const credits=el("input",{id:"credits-"+id,type:"number",min:0,max:30,step:.5,placeholder:"3",class:"credits"});
  const grade=el("select",{id:"grade-"+id,class:"grade"},el("option",{value:""},"Select"),...g.values.map(v=>el("option",{value:v.symbol},v.symbol+(v.counts===null?" (review)":v.counts===0?" (excluded)":""))));
  const row=el("div",{class:"course-row"},el("div",{},el("label",{for:name.id},"Course"),name),el("div",{},el("label",{for:credits.id},"Credits"),credits),el("div",{},el("label",{for:grade.id},"Grade"),grade),el("button",{type:"button","aria-label":"Remove course",onclick:()=>{row.remove();calcGPA()}},"×"));
  credits.addEventListener("input",calcGPA);grade.addEventListener("change",calcGPA);$("course-rows").append(row);
}
function calcGPA(){
  const g=activeGrade();if(!g)return;let hours=0,points=0,unknown=false,incomplete=false;
  for(const r of $("course-rows").children){
    const inp=r.querySelector(".credits"),sym=r.querySelector(".grade").value;
    if(inp.value===""&&!sym)continue;
    const c=Number(inp.value),v=g.values.find(x=>x.symbol===sym);
    if(inp.value===""||!sym||!Number.isFinite(c)||c<0||c>30){incomplete=true;continue}
    if(!v||v.counts===null){unknown=true;continue}
    if(v.counts===1){hours+=c;points+=c*v.points}
  }
  const precision=g.policy.rounding_decimals??3;
  const display=num=>{if(!Number.isFinite(num))return "—";const n=g.policy.rounding==="truncate"?Math.trunc((num+Number.EPSILON)*10**precision)/10**precision:num;return n.toFixed(precision)};
  $("term-gpa").textContent=!unknown&&!incomplete&&hours?display(points/hours):"—";$("planned-hours").textContent=String(hours);
  const gp=$("prior-gpa").value,cr=$("prior-credits").value,p=Number(gp),c=Number(cr),prior=gp!==""||cr!=="";
  const validPrior=!prior||(gp!==""&&cr!==""&&p>=0&&p<=g.scale&&c>=0&&c<=1000&&Number.isFinite(p)&&Number.isFinite(c));
  $("total-gpa").textContent=!unknown&&!incomplete&&validPrior&&hours+c>0?display((points+(prior?p*c:0))/(hours+(prior?c:0))):"—";
  $("gpa-warning").textContent=unknown?"One or more grade symbols require manual review; estimate withheld.":incomplete?"Complete all started course rows with valid hours and grades.":!validPrior?"Enter both a valid prior GPA and prior GPA credit hours.":hours?"Estimate only. Prior GPA values may already be rounded; repeated courses and special rules need review.":"Enter a course with a known GPA-bearing grade and credit hours.";
}
$("add-course").addEventListener("click",addCourse);$("clear-courses").addEventListener("click",()=>{clearStudentEntries();renderGPA()});$("prior-gpa").addEventListener("input",calcGPA);$("prior-credits").addEventListener("input",calcGPA);
function renderDegree(){
  $("degree-school").textContent=selected?.name||"Select a school";
  if(!selected?.plans.length){
    set("plan-options",el("div",{class:"notice"},"No detailed catalog degree plan available. Explore the state inventory, but do not treat minimum-credit reports or historical completions as a verified curriculum."));
    set("plan-content");currentPlan=null;$("applied-credits").disabled=true;updateProgress();return;
  }
  $("applied-credits").disabled=false;
  const select=el("select",{id:"plan-select"},...selected.plans.map(p=>el("option",{value:p.id},[p.credential,p.title,p.concentration?"("+p.concentration+")":"",p.catalog].filter(Boolean).join(" "))));
  set("plan-options",el("label",{for:"plan-select"},"Catalog program"),select);
  select.addEventListener("change",()=>loadPlan(select.value));loadPlan(select.value);
}
let planRequest=0;
async function loadPlan(id){
  const seq=++planRequest;currentPlan=null;updateProgress();set("plan-content",el("p",{class:"loading"},"Loading catalog outline…"));
  try{
    const p=await api("plans/"+id);if(seq!==planRequest||selected?.id!==p.school)return;currentPlan=p;
    const items=p.groups.map(g=>el("article",{class:"outline-group"},el("strong",{},(g.parent?"↳ ":"")+g.label+(g.credits===null?"":" · "+g.credits+" credits")),el("p",{},g.kind.replaceAll("_"," ")+(g.additive?" · top-level required credits":" · nested requirement (not additive)")),g.courses.length?el("ul",{},...g.courses.map(c=>el("li",{},c.code+(c.min_grade?" · minimum "+c.min_grade:"")))):null,g.notes?el("p",{},g.notes):null));
    set("plan-content",el("div",{class:"notice"},chip(p.coverage.replaceAll("_"," "),"warn"),el("p",{},p.notes),sourceLink(p.source,"Catalog source")), ...items);updateProgress();
  }catch(e){showError(e)}
}
function updateProgress(){
  $("degree-target").querySelector("strong").textContent=currentPlan?currentPlan.credits:"—";
  const entered=$("applied-credits").value;const v=Number(entered);
  if(!currentPlan||entered===""||!Number.isFinite(v)||v<0||v>1000){$("degree-progress").textContent=currentPlan?"Enter confirmed applicable credits.":"Select an available plan.";$("progress-bar").value=0;return}
  const remaining=Math.max(0,currentPlan.credits-v);$("degree-progress").textContent=remaining+" credit hours remaining by total only ("+Math.round(Math.min(100,v/currentPlan.credits*100))+"% of target).";$("progress-bar").value=Math.min(100,v/currentPlan.credits*100);
}
$("applied-credits").addEventListener("input",updateProgress);
(async()=>{try{const [r,obs]=await Promise.all([api("status"),api("sources")]);release=r;sources=Object.fromEntries(obs.items.map(s=>[s.id,s]));renderStatus();await loadSchools()}catch(e){showError(e)}})();
