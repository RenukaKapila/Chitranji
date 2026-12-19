// Synthetic academic records only. Never place student PDFs in the repository.
import {chromium} from "playwright";
import {spawn} from "node:child_process";
import assert from "node:assert/strict";
import {setTimeout as delay} from "node:timers/promises";
const lines=["Fall 2026","MATH 3313 Probability 3.000 A","Cumulative GPA: 3.25","Cumulative GPA Hours: 45","Degree Credits Applied: 60"];
const pdf=objects=>{
 let chunks=[Buffer.from("%PDF-1.4\n")],length=chunks[0].length,offsets=[0];
 for(const [i,obj] of objects.entries()){const b=Buffer.concat([Buffer.from((i+1)+" 0 obj\n"),Buffer.from(obj),Buffer.from("\nendobj\n")]);offsets.push(length);chunks.push(b);length+=b.length}
 chunks.push(Buffer.from("xref\n0 "+offsets.length+"\n0000000000 65535 f \n"+offsets.slice(1).map(o=>String(o).padStart(10,"0")+" 00000 n \n").join("")+"trailer\n<< /Size "+offsets.length+" /Root 1 0 R >>\nstartxref\n"+length+"\n%%EOF\n"));return Buffer.concat(chunks);
};
const stream=(body,extra="")=>Buffer.concat([Buffer.from("<< /Length "+Buffer.byteLength(body)+" "+extra+" >>\nstream\n"),Buffer.from(body),Buffer.from("\nendstream")]);
const base=["<< /Type /Catalog /Pages 2 0 R >>","<< /Type /Pages /Kids [3 0 R] /Count 1 >>"];
const textPdf=()=>pdf([...base,"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>","<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",stream("BT /F1 16 Tf 50 740 Td "+lines.map((l,i)=>(i?"0 -32 Td ":"")+"("+l+") Tj").join(" ")+" ET")]);
const scanPdf=async(page)=>{
 const data=await page.evaluate(lines=>{const c=document.createElement("canvas");c.width=1300;c.height=850;const ctx=c.getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,1300,850);ctx.fillStyle="black";ctx.font="38px sans-serif";lines.forEach((l,i)=>ctx.fillText(l,60,100+i*70));return c.toDataURL("image/jpeg",.96).split(",")[1]},lines);
 return pdf([...base,"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>",stream(Buffer.from(data,"base64"),"/Type /XObject /Subtype /Image /Width 1300 /Height 850 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode"),stream("q 570 0 0 373 20 350 cm /Im0 Do Q")]);
};
const port=18787,origin="http://127.0.0.1:"+port;
const server=spawn(process.execPath,["local-server.mjs"],{env:{...process.env,PORT:String(port)},stdio:"ignore"});
let browser;
try{
 for(let i=0;i<50;i++){try{if((await fetch(origin+"/api/v1/status")).ok)break}catch{}await delay(100)}
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE}:{} )});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],external=[],apiRequests=[];
 page.on("pageerror",e=>errors.push(e.message));page.on("request",r=>{if(r.url().includes("/api/v1/"))apiRequests.push(r.url())});
 await page.route("**/*",r=>r.request().url().startsWith(origin+"/")?r.continue():(external.push(r.request().url()),r.abort()));
 await page.goto(origin);
 assert.equal(await page.locator("#home-gpa").textContent(),"—");
 assert.equal(await page.locator("#home-reviewed").textContent(),"—");
 await page.locator("#home-search").fill("Arlington");await page.getByRole("button",{name:"Find a school"}).click();
 await page.locator("#schools .school-item").filter({hasText:"University of Texas at Arlington"}).click();await page.locator(".school-title").waitFor();
 await page.locator(".navbtn[data-view=import]").click();
 for(const buffer of [textPdf(),await scanPdf(page)]){
  await page.locator("#clear-import").click();await page.locator("#academic-pdf").setInputFiles({name:"synthetic.pdf",mimeType:"application/pdf",buffer});await page.locator("#extract-pdf").click();
  await page.waitForFunction(()=>!document.getElementById("extract-pdf").disabled,{},{timeout:125000});
  assert.match(await page.locator("#import-status").textContent(),/Extraction finished/);
  assert.equal(await page.locator("#import-gpa").inputValue(),"3.25");assert.equal(await page.locator("#import-hours").inputValue(),"45");assert.equal(await page.locator("#import-courses tbody tr").count(),1);
 }
 await page.locator("#confirm-import").check();await page.locator("#apply-gpa").click();assert.equal(await page.locator("#prior-gpa").inputValue(),"3.25");
 await page.locator(".navbtn[data-view=import]").click();await page.locator("#import-courses .review-row").check();page.once("dialog",d=>d.accept());await page.locator("#use-reviewed-courses").click();await page.locator("#match-results").getByText(/unique reviewed/).waitFor();
 await page.locator("#calculate-terms").click();await page.locator("#term-results").getByText(/Projected sequence/).waitFor();
 await page.locator(".navbtn[data-view=home]").click();
 assert.match(await page.locator("#home-school-name").textContent(),/University of Texas at Arlington/);
 assert.match(await page.locator("#home-gpa").textContent(),/^3\.25/);
 assert.equal(await page.locator("#home-reviewed").textContent(),"1");
 await page.getByRole("button",{name:"Plan semesters"}).click();
 assert.equal(await page.locator("#graduation").isVisible(),true);
 await page.locator(".navbtn[data-view=home]").click();
 await page.getByRole("button",{name:"Transfer review"}).click();
 assert.equal(await page.locator("#transfer-section").isVisible(),true);
 await page.locator(".navbtn[data-view=home]").click();
 await page.setViewportSize({width:390,height:844});
 for(const view of ["home","explore","import","gpa","graduation","sources"]){
   await page.locator(".navbtn[data-view="+view+"]").click();
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),view+" overflows at mobile width");
 }
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert.ok(!apiRequests.some(url=>url.includes("3.25")||url.includes("synthetic.pdf")));
 console.log("Browser checks passed: text PDF, scanned PDF, GPA, requirement matching, sequence, mobile layout, same-origin privacy.");
}finally{await browser?.close();server.kill()}
