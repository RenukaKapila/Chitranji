import {test} from "node:test";
import assert from "node:assert/strict";
import {textLines,interpretAcademicLines} from "../public/academic-import.mjs";

const records=(...lines)=>interpretAcademicLines(lines.map((text,i)=>({page:1,text})));
test("recognizes explicit labeled totals and both common credit/grade orders",()=>{
 const result=records("Fall 2026","MATH 3313 Probability 3.000 A","DATA 2301 Data Visualization B 3.000","Cumulative GPA: 3.25","Cumulative GPA Hours: 45","Degree Credits Applied: 60");
 assert.deepEqual(result.courses.map(x=>[x.code,x.credits,x.grade,x.term]),[["MATH 3313",3,"A","Fall 2026"],["DATA 2301",3,"B","Fall 2026"]]);
 assert.equal(result.candidates.gpa.value,3.25);
 assert.equal(result.candidates.gpaHours.value,45);
 assert.equal(result.candidates.applied.value,60);
});
test("never substitutes earned, attempted, transfer or semester totals",()=>{
 const r=records("Semester GPA 4.0","Earned Credits 72","Attempted Hours 82","Transfer Credits 18","GPA Hours: 20");
 assert.deepEqual(r.candidates,{gpa:null,gpaHours:null,applied:null});
});
test("conflicts are withheld; repeated courses remain separate; unknown grades require review",()=>{
 const r=records("Fall 2025","MATH 3313 Probability 3.000 F","Spring 2026","MATH 3313 Probability 3.000 A","Cumulative GPA 2.2","Cumulative GPA 3.1","MATH 3345 Numerical Analysis TBA");
 assert.equal(r.courses.length,3);assert.equal(r.courses[0].term,"Fall 2025");assert.equal(r.courses[1].term,"Spring 2026");
 assert.equal(r.candidates.gpa,null);assert.equal(r.courses[2].needsReview,true);assert.equal(r.courses[2].credits,null);
 const overlap=records("MATH 3313 Probability 3.000 A 12.000");assert.equal(overlap.courses[0].needsReview,true);
});
test("reconstructs normal unrotated PDF text by visual row and page",()=>{
 const item=(str,x,y)=>({str,transform:[12,0,0,12,x,y]});
 const rows=textLines([item("3.000 A",400,600),item("MATH 3313",30,600),item("Probability",150,600.5),item("Fall 2026",30,640)],2);
 assert.deepEqual(rows,[{page:2,text:"Fall 2026"},{page:2,text:"MATH 3313 Probability 3.000 A"}]);
 assert.equal(interpretAcademicLines(rows).courses[0].page,2);
});
test("does not retain generic private text or infer course eligibility",()=>{
 const r=records("Student name: Fictional Person","Student ID: 123456","SSN 123-45-6789","BIOL 1441 Biology 4.000 A");
 assert.equal(r.courses.length,1);assert.doesNotMatch(JSON.stringify(r),/Fictional|123456|123-45/);
 assert.equal(r.candidates.applied,null);
});

test("extracts fields from a real generated text-based PDF using pinned PDF.js",async()=>{
 const pdfjs=await import("pdfjs-dist/legacy/build/pdf.mjs");
 const stream="BT /F1 12 Tf 50 740 Td (Fall 2026) Tj 0 -20 Td (MATH 3313 Probability 3.000 A) Tj 0 -20 Td (Cumulative GPA: 3.25) Tj 0 -20 Td (Cumulative GPA Hours: 45) Tj ET";
 const objects=["<< /Type /Catalog /Pages 2 0 R >>","<< /Type /Pages /Kids [3 0 R] /Count 1 >>","<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>","<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>","<< /Length "+Buffer.byteLength(stream)+" >>\nstream\n"+stream+"\nendstream"];
 let pdf="%PDF-1.4\n";const offsets=[0];
 for(const [i,obj] of objects.entries()){offsets.push(Buffer.byteLength(pdf));pdf+=(i+1)+" 0 obj\n"+obj+"\nendobj\n"}
 const xref=Buffer.byteLength(pdf);pdf+="xref\n0 "+offsets.length+"\n0000000000 65535 f \n"+offsets.slice(1).map(o=>String(o).padStart(10,"0")+" 00000 n \n").join("")+"trailer\n<< /Size "+offsets.length+" /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n";
 const task=pdfjs.getDocument({data:new Uint8Array(Buffer.from(pdf)),stopAtErrors:true,isEvalSupported:false,enableXfa:false,disableFontFace:true,useWasm:false});
 try{const doc=await task.promise;assert.equal(doc.numPages,1);const page=await doc.getPage(1);const result=interpretAcademicLines(textLines((await page.getTextContent()).items,1));assert.equal(result.courses[0].code,"MATH 3313");assert.equal(result.courses[0].grade,"A");assert.equal(result.candidates.gpa.value,3.25);assert.equal(result.candidates.gpaHours.value,45)}finally{await task.destroy()}
});

