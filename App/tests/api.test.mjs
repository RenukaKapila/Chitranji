import {test} from "node:test";
import assert from "node:assert/strict";
import worker from "../dist/server/index.js";
const fetch=(path,method="GET")=>worker.fetch(new Request("https://chitranji.test"+path,{method}));
const body=async(path)=>{const r=await fetch(path);assert.equal(r.status,200);return r.json()};
test("reviewed release and Texas-only scope",async()=>{
 const release=await body("/api/v1/status");
 assert.ok(release.school_records>=474);assert.ok(release.raw_state_rows>=11652);
 assert.equal(release.live_refresh,false);assert.ok(release.data_gates_passed.length>=7);
 assert.ok(release.unmatched_source_rows>0);
 assert.equal((await body("/api/v1/states")).items[0].name,"Texas");
 assert.equal((await body("/api/v1/schools?state=California")).total,0);
});
test("search, source references, pagination and no unsupported claims",async()=>{
 const found=await body("/api/v1/schools?q=university%20of%20texas%20at%20arlington");
 const school=found.items.find(r=>r.name.includes("Arlington"));
 assert.ok(school);assert.ok(school.current_grading);
 const detail=await body("/api/v1/schools/"+school.id);
 assert.ok(detail.grading.length>0);assert.ok(detail.plans.length>0);
 const sources=await body("/api/v1/sources");const sourceIds=new Set(sources.items.map(s=>s.id));
 for(const g of detail.grading)assert.ok(sourceIds.has(g.source));
 const programs=await body("/api/v1/schools/"+school.id+"/programs?limit=1000&evidence=historic");
 assert.ok(programs.items.length>0&&programs.items.length<=100);
 for(const p of programs.items){assert.ok(p.corroborated);assert.ok(p.completion.some(c=>c.count>0));for(const s of p.source_rows)assert.ok(sourceIds.has(s.source));}
 const plan=await body("/api/v1/plans/"+detail.plans[0].id);assert.equal(plan.school,school.id);
 assert.ok(plan.credits>0);
});
test("public API rejects writes, unrecognized routes and input abuse",async()=>{
 for(const m of ["POST","PUT","DELETE","PATCH","OPTIONS"])assert.equal((await fetch("/api/v1/schools",m)).status,405);
 for(const p of ["/api/v1/admin","/api/v1/schools/__proto__","/api/v1/schools/constructor","/api/v1/plans/toString","/.env","/Database/Texas/state.json"])assert.equal((await fetch(p)).status,404);
 assert.equal((await fetch("/api/v1/schools?limit=-1")).status,400);
 assert.equal((await fetch("/api/v1/schools?q="+ "x".repeat(1600))).status,414);
 assert.equal((await fetch("/api/v1/schools?offset=not-a-number")).status,400);
 const r=await fetch("/api/v1/status","HEAD");assert.equal(r.status,200);assert.equal(await r.text(),"");
 assert.equal(r.headers.get("access-control-allow-origin"),null);
});
test("static application security headers and real assets",async()=>{
 const r=await fetch("/");const csp=r.headers.get("content-security-policy");
 assert.match(csp,/script-src 'self'/);assert.match(csp,/connect-src 'self'/);assert.match(csp,/object-src 'none'/);assert.ok(!csp.includes("unsafe-inline"));assert.equal(r.headers.get("x-content-type-options"),"nosniff");assert.match(await r.text(),/Chitranji/);
 assert.match((await fetch("/app.js")).headers.get("content-type"),/javascript/);
 assert.match((await fetch("/styles.css")).headers.get("content-type"),/text\/css/);
});

test("student overview provides real school search and links to existing planners",async()=>{
 const html=await (await fetch("/")).text();
 for(const id of ["home","home-search-form","home-search","home-school-name","home-stats","explore","gpa","graduation","sources"])assert.match(html,new RegExp('id="'+id+'"'));
 for(const view of ["home","explore","gpa","graduation","sources"])assert.match(html,new RegExp('data-view="'+view+'"'));
 assert.match(html,/data-view="home" aria-current="page"/);
 assert.match(html,/data-go="gpa"/);assert.match(html,/data-go="graduation"/);
 assert.doesNotMatch(html,/\son(?:click|submit|load)=/i);
 const script=await (await fetch("/app.js")).text();
 assert.match(script,/home-search-form/);
 assert.doesNotMatch(script,/selectSchool\("uta"\)/);
 assert.doesNotMatch(script,/localStorage|sessionStorage/);
});

test("PDF importer assets are same-origin and no upload endpoint exists",async()=>{
 const html=await (await fetch("/")).text();assert.match(html,/id="academic-pdf"/);assert.match(html,/id="confirm-import"/);
 for(const path of ["/academic-import.mjs","/pdf.min.mjs","/pdf.worker.min.mjs"]){const r=await fetch(path);assert.equal(r.status,200);assert.match(r.headers.get("content-type"),/javascript/);assert.match(r.headers.get("content-security-policy"),/worker-src 'self'/);assert.ok(!r.headers.get("content-security-policy").includes("unsafe-eval"))}
 assert.equal((await fetch("/pdfjs-license.txt")).status,200);
 assert.equal((await fetch("/api/v1/import","POST")).status,405);
});

