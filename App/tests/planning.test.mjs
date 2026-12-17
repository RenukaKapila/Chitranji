import {test} from "node:test";
import assert from "node:assert/strict";
import {reviewCourses,matchPlan,suggestTerms,transferCandidates} from "../public/planning.mjs";
import {interpretAcademicLines} from "../public/academic-import.mjs";
const policy={values:[{symbol:"A",points:4,earns_credit:"yes"},{symbol:"C",points:2,earns_credit:"yes"},{symbol:"D",points:1,earns_credit:"yes"},{symbol:"F",points:0,earns_credit:"no"}]};
const completed=(code,grade="A")=>({code,grade,credits:3,confirmed:true});
const group=(id,courses,kind="all",parent=null,count=null)=>({id,label:id,kind,parent,count,courses:courses.map(code=>({code,credits:3,min_grade:"C"}))});
const plan={groups:[group("required",["MATH 1000","MATH 2000","MATH 3000"]),group("options",["MATH 4000","MATH 4001"],"choose_count",null,1)],course_details:[{code:"MATH 2000",credits:3,rules:[{status:"structured",expression:{course:"MATH 1000",min_grade:"C"}}]},{code:"MATH 3000",credits:3,rules:[{status:"structured",expression:{course:"MATH 2000",min_grade:"C"}}]}]};
test("completed record rejects unconfirmed and failing rows, withholds repeats",()=>{
 const r=reviewCourses([completed("MATH 1000"),completed("MATH 1000","C"),completed("MATH 2000","F"),{...completed("MATH 3000"),confirmed:false}],policy);
 assert.deepEqual([...r.completed.keys()],[]);assert.deepEqual(r.conflicts,["MATH 1000"]);
});
test("matching applies explicit credit and grade conditions without double counting",()=>{
 const r=matchPlan(plan,[completed("MATH 1000"),completed("MATH 2000","D")],policy);
 assert.deepEqual(r.groups[0].courses.map(x=>x.state),["meets_explicit_rule","candidate_review","missing"]);
 assert.equal(r.groups[0].state,"incomplete");
 assert.equal(r.groups[1].state,"incomplete");
});
test("scheduler respects prerequisite order, load caps, and leaves elective choices open",()=>{
 const r=suggestTerms(plan,[completed("MATH 1000")],policy,3);
 assert.deepEqual(r.terms,[{credits:3,courses:["MATH 2000"]},{credits:3,courses:["MATH 3000"]}]);
 assert.ok(r.manual.includes("options"));assert.deepEqual(r.unplaced,[]);
 const fail=suggestTerms(plan,[completed("MATH 1000","D")],policy,15);assert.deepEqual(fail.terms,[]);
 assert.deepEqual(fail.unplaced,["MATH 2000","MATH 3000"]);
});
test("missing prerequisites and branches do not imply eligibility",()=>{
 const r=suggestTerms(plan,[],policy,15);assert.equal(r.terms.length,0);assert.equal(r.unplaced.length,3);
});
test("transfer only matches exact institution pair and code",()=>{
 const mappings=[{from:"tccd",to:"uta",code:"MATH 2413",target:"MATH 1426",status:"conditional",min_grade:null,program:null}];
 const r=transferCandidates([completed("MATH 2413"),completed("MATH 2414")],mappings,"tccd","uta",null,policy);
 assert.equal(r[0].state,"candidate_review");assert.equal(r[0].match.target,"MATH 1426");assert.equal(r[1].state,"no_mapping");
 assert.equal(transferCandidates([completed("MATH 2413")],mappings,"other","uta",null,policy)[0].state,"no_mapping");
});
test("UTA-style layout validates labeled columns and GPA arithmetic, not ambiguous totals",()=>{
 const lines=["Fall 2026","Course Description Attempted Earned Grade Points","MATH 3313 Probability 3.000 3.000 A 12.000","Attempted Earned GPA Units Points","Cum GPA: 3.250 Cum Totals 48.000 45.000 48.000 156.000"].map(text=>({page:1,text}));
 const r=interpretAcademicLines(lines,{layout:"uta"});assert.equal(r.courses[0].credits,3);assert.equal(r.courses[0].grade,"A");assert.equal(r.candidates.gpa.value,3.25);assert.equal(r.candidates.gpaHours.value,48);
 lines[4].text=lines[4].text.replace("156.000","155.000");assert.equal(interpretAcademicLines(lines,{layout:"uta"}).candidates.gpa,null);
});
test("simple explicit corequisite courses are bundled or withheld under a low cap",()=>{
 const p={groups:[group("capstone",["DATA 4380","DATA 4381"])],course_details:[
  {code:"DATA 4380",credits:3,rules:[{status:"structured",relation:"prerequisite",expression:{course:"MATH 1000"}}]},
  {code:"DATA 4381",credits:3,rules:[{status:"structured",relation:"corequisite",expression:{course:"DATA 4380"}}]}]};
 assert.deepEqual(suggestTerms(p,[completed("MATH 1000")],policy,6).terms,[{credits:6,courses:["DATA 4380","DATA 4381"]}]);
 assert.deepEqual(suggestTerms(p,[completed("MATH 1000")],policy,3).terms,[]);
});
