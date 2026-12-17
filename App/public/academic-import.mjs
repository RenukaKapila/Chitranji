// Pure document interpretation. Do not treat an extracted value as verified.
const normalize=s=>String(s??"").replace(/[\u00a0\u2007\u202f]/g," ").replace(/\s+/g," ").trim();
const number=s=>{const n=Number(s);return Number.isFinite(n)?n:null};
const bounded=(s,max)=>{const n=number(s);return n!==null&&n>=0&&n<=max?n:null};
const courseRE=/^([A-Z]{2,6})\s*[- ]?\s*(\d{3,5}[A-Z]?)\s+(.+)$/;
const grade="(?:[ABCDF][+-]?|P|NP|S|U|W|I|CR|NC|IP|AU)";
const credits="(\\d{1,2}(?:\\.\\d{1,3})?)";
const creditGrade=new RegExp("^(.+?)\\s+"+credits+"\\s+("+grade+")(?:\\s+\\d{1,3}(?:\\.\\d{1,3})?)?$");
const gradeCredit=new RegExp("^(.+?)\\s+("+grade+")\\s+"+credits+"(?:\\s+\\d{1,3}(?:\\.\\d{1,3})?)?$");
export function textLines(items,page){
  const rows=[];
  for(const item of items){
    if(typeof item.str!=="string"||!item.str.trim()||!Array.isArray(item.transform))continue;
    const [,b,c,,x,y]=item.transform;
    if(!Number.isFinite(x)||!Number.isFinite(y)||Math.abs(b)>0.2||Math.abs(c)>0.2)continue;
    rows.push({x,y,text:item.str});
  }
  rows.sort((a,b)=>b.y-a.y||a.x-b.x);
  const grouped=[];
  for(const item of rows){
    let last=grouped[grouped.length-1];
    if(!last||Math.abs(last.y-item.y)>2){last={y:item.y,parts:[]};grouped.push(last)}
    last.parts.push(item);
  }
  return grouped.map(row=>({page,text:normalize(row.parts.sort((a,b)=>a.x-b.x).map(x=>x.text).join(" "))})).filter(r=>r.text);
}
export function interpretAcademicLines(lines,{layout="generic"}={}){
  const courses=[], totals={gpa:[],gpaHours:[],applied:[]}, warnings=[];
  let term=null,termPage=0,unrecognized=0,ambiguous=0,columns=false,totalsColumns=false;
  const add=(key,value,max,row)=>{const parsed=bounded(value,max);if(parsed!==null)totals[key].push({value:parsed,page:row.page})};
  for(const row of lines){
    if(row.page!==termPage){term=null;termPage=row.page;columns=false;totalsColumns=false}
    const line=normalize(row.text);
    if(!line||line.length>500){unrecognized++;continue}
    if(layout==="uta"){
      if(/\b(?:Attempted|Attempt)\b.*\bEarned\b.*\bGrade\b.*\bPoints\b/i.test(line)){columns=true;continue}
      if(/\bAttempted\b.*\bEarned\b.*\bGPA (?:Units|Hours)\b.*\bPoints\b/i.test(line)){totalsColumns=true;continue}
      // PeopleSoft-like labels are only used when the totals headings and arithmetic agree.
      const cum=line.match(/^Cum(?:ulative)? GPA\s*[:=]?\s*(\d+(?:\.\d+)?)\s+Cum(?:ulative)? Totals\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)$/i);
      if(cum&&totalsColumns){
        const [gpa,,earned,hours,points]=cum.slice(1).map(Number);
        if(gpa<=4&&hours>0&&hours<=1000&&earned<=1000&&Math.abs(points/hours-gpa)<=.005){add("gpa",gpa,4,row);add("gpaHours",hours,1000,row)}
        else warnings.push("Cumulative totals failed arithmetic consistency; review manually.");
        continue
      }
    }
    const termMatch=line.match(/^(?:Term\s*[:–-]?\s*)?(Fall|Spring|Summer|Winter)\s+(20\d{2}|19\d{2})\s*$/i);
    if(termMatch){term=termMatch[1]+" "+termMatch[2];continue}
    // Anchored labels only: semester, earned, attempted and transfer hours are NOT GPA or applied hours.
    let match=line.match(/^Cumulative\s+GPA\s*[:=]?\s*(\d+(?:\.\d{1,4})?)\s*$/i);
    if(match){add("gpa",match[1],10,row);continue}
    match=line.match(/^Cumulative\s+GPA\s+(?:Hours|Credits)\s*[:=]?\s*(\d+(?:\.\d{1,3})?)\s*$/i);
    if(match){add("gpaHours",match[1],1000,row);continue}
    match=line.match(/^(?:Degree\s+)?Credits\s+Applied\s*[:=]?\s*(\d+(?:\.\d{1,3})?)\s*$/i);
    if(match){add("applied",match[1],1000,row);continue}
    const code=line.match(courseRE);
    if(!code){unrecognized++;continue}
    if(courses.length>=1000){warnings.push("Course candidate limit reached; remaining rows were not imported.");break}
    const rest=code[3],a=rest.match(creditGrade),b=rest.match(gradeCredit);
    let credit=null,letter=null,title=null;
    const table=columns&&rest.match(new RegExp("^(.+?)\\s+(\\d{1,2}(?:\\.\\d{1,3})?)\\s+(\\d{1,2}(?:\\.\\d{1,3})?)\\s+("+grade+")\\s+(\\d{1,3}(?:\\.\\d{1,3})?)$"));
    if(table&&Number(table[3])<=Number(table[2])){title=table[1];credit=bounded(table[2],30);letter=table[4]}
    if(!table&&a&&!b){title=a[1];credit=bounded(a[2],30);letter=a[3]}
    if(!table&&b&&!a){title=b[1];letter=b[2];credit=bounded(b[3],30)}
    if(credit===null||!letter){ambiguous++;title=null;letter=null;credit=null}
    courses.push({code:code[1]+" "+code[2],title,credits:credit,grade:letter,term,page:row.page,needsReview:credit===null||!letter});
  }
  const candidates={};
  for(const [key,values] of Object.entries(totals)){
    const unique=[...new Set(values.map(x=>x.value))];
    candidates[key]=unique.length===1?{value:unique[0],pages:values.map(x=>x.page)}:null;
    if(unique.length>1)warnings.push("Multiple conflicting "+key+" values found; enter the correct value manually.");
  }
  if(ambiguous)warnings.push(ambiguous+" course-like rows have ambiguous grades or credits.");
  if(unrecognized)warnings.push(unrecognized+" lines did not match supported academic patterns; compare the original document.");
  return {courses,candidates,warnings};
}

