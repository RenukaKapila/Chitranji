// DATA and ASSETS are inserted by build.py from reviewed public records.
const headers = {"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Permissions-Policy":"camera=(), microphone=(), geolocation=(), payment=()","Strict-Transport-Security":"max-age=31536000","X-Frame-Options":"SAMEORIGIN"};
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{...headers,"Content-Type":"application/json; charset=utf-8","Cache-Control":status===200?"public, max-age=300":"no-store"}});
const err=(message,status=400)=>json({error:message},status);
const norm=s=>String(s??"").toLowerCase().normalize("NFKD").replace(/\p{Diacritic}/gu,"").replace(/[^a-z0-9]+/g," ").trim();
const matches=(value,q)=>!q || norm(q).split(" ").every(t=>norm(value).includes(t));
function pagination(rows,params,max=100){
  const limitRaw=params.get("limit")??"30",offsetRaw=params.get("offset")??"0";
  if(!/^\d+$/.test(limitRaw)||!/^\d+$/.test(offsetRaw)) throw new Error("limit and offset must be nonnegative integers");
  const limit=Math.min(max,Math.max(1,Number(limitRaw))),offset=Math.min(100000,Number(offsetRaw));
  return {total:rows.length,limit,offset,items:rows.slice(offset,offset+limit)};
}
const listSummary=s=>({id:s.id,name:s.name,city:s.city,state:s.state,category:s.category,website:s.website,identity_sources:s.identity_sources.length,program_count:s.program_count,current_grading:s.grading.some(g=>!g.historical),detailed_plans:s.plans.length,minimum_records:s.minimum_records});
const schoolDetail=s=>({...listSummary(s),federal_id:s.federal_id,aliases:s.aliases,registry:s.registry,coverage:s.coverage,completion_rows:s.completion_rows,grading:s.grading,policies:s.policies,plans:s.plans.map(({groups,course_details,...p})=>p)});
function api(path,params){
  if(path==="status")return json(DATA.release);
  if(path==="states")return json({items:[{name:"Texas",available:true,school_records:DATA.release.school_records}]});
  if(path==="sources")return json({items:Object.values(DATA.observations)});
  if(path==="schools"){
    const q=(params.get("q")||"").slice(0,120),state=params.get("state");
    if(state && !["texas","tx"].includes(norm(state)))return json({items:[],total:0,limit:30,offset:0,note:"Only Texas data is populated."});
    const category=params.get("category");
    let items=Object.values(DATA.schools).filter(s=>(!category||s.category===category)&&matches([s.name,s.city,...s.aliases].join(" "),q));
    items.sort((a,b)=>a.name.localeCompare(b.name));
    return json(pagination(items.map(listSummary),params));
  }
  const m=path.match(/^schools\/([a-zA-Z0-9_-]+)(?:\/(programs|grading|minimum-credits|transfers))?$/);
  if(m){
    const s=Object.hasOwn(DATA.schools,m[1])?DATA.schools[m[1]]:null;if(!s)return err("School not found",404);
    if(!m[2])return json(schoolDetail(s));
    if(m[2]==="transfers")return json({school:s.id,items:DATA.transfers?.[s.id]||[]});
    if(m[2]==="grading")return json({school:s.id,items:s.grading,policies:s.policies});
    if(m[2]==="minimum-credits")return json(pagination(s.minimum.filter(r=>matches(r.title,params.get("q")||"")),params));
    const q=(params.get("q")||"").slice(0,120),level=params.get("level"),evidence=params.get("evidence");
    const rows=s.programs.filter(p=>(!level||p.level===level)&&matches(p.title+" "+p.cip+" "+(DATA.levels[p.level]||"")+" "+p.minimum.map(m=>m.credential).join(" "),q)&&(!evidence||(evidence==="historic"&&p.corroborated)||(evidence==="minimum"&&p.minimum.length)));
    return json({...pagination(rows,params),school:s.id,levels:DATA.levels,note:"State listings are not actual degree plans. Historical completions and minimum hours are supporting evidence only."});
  }
  const p=path.match(/^plans\/([a-zA-Z0-9_-]+)$/);
  if(p && Object.hasOwn(DATA.plans,p[1]))return json(DATA.plans[p[1]]);
  return err("Endpoint not found",404);
}
export default {async fetch(request,env={}){
  const url=new URL(request.url);
  if(request.method!=="GET"&&request.method!=="HEAD")return new Response(JSON.stringify({error:"Read-only API; method not allowed"}),{status:405,headers:{...headers,"Content-Type":"application/json","Allow":"GET, HEAD","Cache-Control":"no-store"}});
  if(url.pathname.length>240 || url.search.length>1500)return err("Request too long",414);
  if(url.pathname.startsWith("/api/v1/")){
    try{const response=api(url.pathname.slice(8).replace(/\/$/,""),url.searchParams);return request.method==="HEAD"?new Response(null,{status:response.status,headers:response.headers}):response}catch(e){return err(e.message==="limit and offset must be nonnegative integers"?e.message:"Unable to process this request",400)}
  }
  if(url.pathname.startsWith("/ocr/")){
    const name=url.pathname.slice(5);
    if(!OCR_FILES.includes(name)||!env.OCR_ASSETS)return new Response("Not found",{status:404,headers});
    const response=await env.OCR_ASSETS.fetch(new Request(url.origin+url.pathname,{method:request.method}));
    const mime=name.endsWith(".js")?"text/javascript":/\.(gz|pfb|ttf)$/.test(name)?"application/octet-stream":"text/plain";
    return new Response(request.method==="HEAD"?null:response.body,{status:response.status,headers:{...headers,"Content-Type":mime,"Cache-Control":"public, max-age=86400","Content-Security-Policy":"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; worker-src 'self'; object-src 'none'"}});
  }
  const map={"/":"index.html","/index.html":"index.html","/styles.css":"styles.css","/app.js":"app.js","/academic-import.mjs":"academic-import.mjs","/planning.mjs":"planning.mjs","/pdf.renderer.min.mjs":"pdf.renderer.min.mjs","/pdf.min.mjs":"pdf.min.mjs","/pdf.worker.min.mjs":"pdf.worker.min.mjs","/pdfjs-license.txt":"pdfjs-license.txt"};
  if(!Object.hasOwn(map,url.pathname))return new Response("Not found",{status:404,headers});
  const file=map[url.pathname],type=file.endsWith(".css")?"text/css":(file.endsWith(".js")||file.endsWith(".mjs"))?"text/javascript":file.endsWith(".txt")?"text/plain":"text/html";
  return new Response(request.method==="HEAD"?null:ASSETS[file],{headers:{...headers,"Content-Type":type+"; charset=utf-8","Cache-Control":"no-cache","Content-Security-Policy":"default-src 'self'; script-src 'self'; worker-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"}});
}};

