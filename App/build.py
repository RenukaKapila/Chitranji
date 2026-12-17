"""Build a deterministic read-only Worker from Chitranji's canonical JSON.

No credentials or student data are compiled. Requires only Python 3.10+.
"""
from pathlib import Path
from collections import defaultdict, Counter
import argparse, json, sqlite3, re, hashlib, gzip, shutil
from datetime import date
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
TABLES=("sources","source_observations","institutions","institution_aliases","coverage","catalog_editions","programs","program_versions","courses","course_versions","requirement_groups","requirement_courses","prerequisite_rules","grading_policy_versions","grade_values","policy_versions","terms","course_offerings","transfer_equivalencies","inventory_snapshots","inventory_institutions","inventory_program_listings","inventory_awards","inventory_footnotes","registry_snapshots","registry_records","federal_completion_snapshots","federal_cip_codes","federal_award_levels","federal_completion_records","catalog_page_index","minimum_credit_snapshots","minimum_credit_records","report_selector_index")
LEVELS={"A":"Associate","B":"Bachelor","M":"Master","D":"Doctorate","P":"Professional","C":"Certificate","E":"Enhanced skills certificate","O":"Occupational skills achievement","T":"Advanced technical certificate","?":"Award unspecified"}
# Only broad, relatively direct federal award families; not a degree or concentration equivalency.
FED_LEVEL={"A":{3},"B":{5},"M":{7},"D":{17,19},"P":{18}}
def read_state(state):
    data={t:[] for t in TABLES}
    # Source archives and schema files are not canonical relational partitions.
    paths=[state/"state.json",*sorted((state/"institutions").rglob("*.json")),*sorted((state/"registry").rglob("*.json"))]
    for p in paths:
        obj=json.loads(p.read_text(encoding="utf-8"))
        if obj.get("format_version")!=1 or not isinstance(obj.get("tables"),dict): raise ValueError(f"Invalid partition: {p}")
        for t,rows in obj["tables"].items():
            if t not in data or not isinstance(rows,list): raise ValueError(f"Unknown table {t}")
            data[t].extend(rows)
    return data
def validate(data,state):
    db=sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys=ON")
    for f in ["schema.sql","inventory_schema.sql","registry_schema.sql"]:db.executescript((state/"schema"/f).read_text())
    db.execute("BEGIN");db.execute("PRAGMA defer_foreign_keys=ON")
    for t in TABLES:
        cols=[x[1] for x in db.execute(f"PRAGMA table_info({t})")]
        rows=data[t]
        if t=="requirement_groups":
            byid={r["id"]:r for r in rows}
            def depth(r,seen=frozenset()):
                if r["id"] in seen:raise ValueError("Requirement group cycle")
                return 0 if not r["parent_group_id"] else 1+depth(byid[r["parent_group_id"]],seen|{r["id"]})
            rows=sorted(rows,key=depth)
        if any(set(r)!=set(cols) for r in rows):raise ValueError(f"Unexpected schema {t}")
        db.executemany(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",([r[x] for x in cols] for r in rows))
    if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("Integrity check failed")
    db.close()
def verify_provenance(data,state):
    # HTTPS official agency/institution host allowlist: reviewed source domains only.
    official={"reportcenter.highered.texas.gov","www.highered.texas.gov","apps.highered.texas.gov","nces.ed.gov","lmi.twc.texas.gov","catalog.uta.edu","www.uta.edu","www.tccd.edu","catalog.tccd.edu","catalog.utexas.edu","catalog.tamu.edu","catalog.utdallas.edu","catalog.utsa.edu","catalog.twu.edu","ga.rice.edu","registrar.unt.edu","class.unt.edu","onestop.txst.edu","www.depts.ttu.edu","catalog.baylor.edu"}
    for s in data["sources"]:
        u=urlsplit(s["url"])
        if u.scheme!="https" or u.hostname not in official or u.username or u.password or u.port not in (None,443):
            raise ValueError(f"Unapproved source origin: {s['id']}")
    for o in data["source_observations"]:
        if o["review_status"] not in ("reviewed_excerpt","approved"):raise ValueError(f"Unreviewed observation must not be published: {o['id']}")
        date.fromisoformat(o["observed_on"])
        if o["observation_kind"]=="local_snapshot" and not re.fullmatch(r"[0-9a-f]{64}",o["content_sha256"] or ""):
            raise ValueError(f"Missing source fingerprint {o['id']}")
    byobs={r["id"]:r for r in data["source_observations"]}
    artifacts={
      "thecb_program_inventory_2026-12-16.html.gz":12,
      "thecb_authorized_program_inventory_2026-12-16.html.gz":22,
      "thecb_minimum_credit_uta_2026-12-16.html":19,
      "thecb_minimum_credit_tccd_2026-12-16.html":20,
      "ipeds_c2025a_dictionary_selected.json":17,
    }
    for name,obsid in artifacts.items():
        raw=(state/"sources"/name).read_bytes()
        if name.endswith(".gz"):raw=gzip.decompress(raw)
        if hashlib.sha256(raw).hexdigest()!=byobs[obsid]["content_sha256"]:
            raise ValueError(f"Retained source artifact fails fingerprint check: {name}")
    for i in data["institutions"]:
        if i["state"]!="TX":raise ValueError("Non-Texas record in Texas data")
    federal_ids={i["id"]:i["federal_unitid"] for i in data["institutions"]}
    for r in data["federal_completion_records"]:
        if federal_ids.get(r["institution_id"])!=r["unitid"]:
            raise ValueError(f"Federal reporting identity conflict: {r['unitid']}")
    for p in data["grading_policy_versions"]:
        cap=p["scale_max"]
        if any(g["points"] is not None and not 0<=g["points"]<=cap for g in data["grade_values"] if g["policy_id"]==p["id"]):
            raise ValueError(f"Grade value outside scale: {p['id']}")
    return ["Relational schema and foreign keys","Reviewed HTTPS source provenance","Five archived report fingerprints","Texas identity partition and federal reporting ID validation","Grade-scale numeric bounds","Exact institution/CIP/award evidence joins","Unmatched and malformed rows excluded from search"]
def index(rows,key="id"):return {r[key]:r for r in rows}
def group(rows,key):
    d=defaultdict(list)
    for r in rows:d[r[key]].append(r)
    return d
def json_value(s):
    return json.loads(s) if isinstance(s,str) else s
def compile_data(state):
    d=read_state(state);validate(d,state);gates=verify_provenance(d,state)
    inst=index(d["institutions"]);source=index(d["sources"]);obs=index(d["source_observations"])
    registry_snap=index(d["registry_snapshots"]);inventory_snap=index(d["inventory_snapshots"]);completion_snap=index(d["federal_completion_snapshots"]);min_snap=index(d["minimum_credit_snapshots"])
    inv_i=index(d["inventory_institutions"]);awards=group(d["inventory_awards"],"listing_id")
    footnotes={(r["snapshot_id"],r["number"]):r["note"] for r in d["inventory_footnotes"]}
    aliases=group(d["institution_aliases"],"institution_id");reg=group(d["registry_records"],"institution_id");cov=group(d["coverage"],"institution_id")
    minimum=group(d["minimum_credit_records"],"institution_id");comps=group(d["federal_completion_records"],"institution_id")
    comp_index=defaultdict(list);min_index=defaultdict(list)
    for r in d["federal_completion_records"]:comp_index[(r["institution_id"],r["cip_code"],r["award_level"])].append(r)
    for r in d["minimum_credit_records"]:min_index[(r["institution_id"],r["cip_code"],r["level_code"])].append(r)
    catalog=index(d["catalog_editions"]);program=index(d["programs"]);grades=group(d["grade_values"],"policy_id")
    policy=group(d["policy_versions"],"institution_id");grade_by=group(d["grading_policy_versions"],"institution_id")
    plan_by=defaultdict(list);requirement=group(d["requirement_groups"],"program_version_id");req_courses=group(d["requirement_courses"],"group_id");courses=index(d["courses"])
    cv=group(d["course_versions"],"catalog_id");pr=group(d["prerequisite_rules"],"course_version_id")
    def course_details(catalog_id):
        latest={}
        for v in cv[catalog_id]:
            if v["course_id"] not in latest or v["revision"]>latest[v["course_id"]]["revision"]:latest[v["course_id"]]=v
        return [{"code":courses[v["course_id"]]["code"],"credits":v["min_credits"] if v["min_credits"]==v["max_credits"] else None,
                 "source":v["source_observation_id"],"rules":[{"relation":r["relation"],"expression":json_value(r["expression_json"]),"status":r["interpretation_status"],"source":r["source_observation_id"]} for r in pr[v["id"]]]} for v in latest.values()]
    for version in d["program_versions"]:
        p=program[version["program_id"]];c=catalog[version["catalog_id"]]
        plan_by[p["institution_id"]].append({"id":version["id"],"title":p["title"],"credential":p["credential"],"concentration":p["concentration"],"catalog":c["label"],"revision":version["revision"],"credits":version["total_credits"],"coverage":version["coverage"],"source":version["source_observation_id"],"notes":version["notes"],"course_details":course_details(c["id"]),
           "groups":[{"id":g["id"],"parent":g["parent_group_id"],"label":g["label"],"kind":g["kind"],"credits":g["required_credits"],"count":g["required_count"],"additive":bool(g["additive"]),"notes":g["notes"],"constraints":json_value(g["constraints_json"]),"courses":[{"code":courses[x["course_id"]]["code"],"min_grade":x["min_grade"],"credits":x["required_credits"]} for x in req_courses[g["id"]]]} for g in sorted(requirement[version["id"]],key=lambda x:x["sort_order"])]})
    grouped=defaultdict(dict);unmatched=0;invalid=0
    for row in d["inventory_program_listings"]:
        ii=inv_i[row["inventory_institution_id"]]; school=ii["institution_id"]
        if not school:unmatched+=1;continue
        if not row["program_name"].strip() or not re.fullmatch(r"\d{2}\.\d{4}\.\d{2}",row["cip_code"]):invalid+=1;continue
        for aw in awards[row["id"]] or [{"award_code":"?","footnote_numbers_json":"[]"}]:
            level=aw["award_code"];key=(row["program_name"],row["cip_code"],level)
            dest=grouped[school].setdefault(key,{"title":row["program_name"],"cip":row["cip_code"],"level":level,"source_rows":[],"minimum":[],"completion":[]})
            dest["source_rows"].append({"id":row["id"],"source":inventory_snap[row["snapshot_id"]]["source_observation_id"],"sector":ii["sector"],"footnotes":[footnotes.get((row["snapshot_id"],n),f"Source footnote {n}") for n in json_value(aw["footnote_numbers_json"])]})
    def minimum_record(r):
        return {"title":r["source_program_name"],"cip":r["cip_code"],"level":r["level_code"],"credential":r["credential"],"hours":r["minimum_credit_hours"],"source":min_snap[r["snapshot_id"]]["source_observation_id"],"row":r["source_row"]}
    schools={};all_plans={};candidates=0;corroborated=0;with_min=0
    for school,s in inst.items():
        listings=list(grouped[school].values())
        for row in listings:
            # No fuzzy matching. Official minimum credit match uses full CIP + broad award within same campus.
            row["minimum"]=[minimum_record(r) for r in min_index[(school,row["cip"],row["level"])]]
            # Federal CIP excludes state suffix. Match broad level only, distinguish primary/secondary and year.
            matched=[]
            for level in FED_LEVEL.get(row["level"],set()):
                for c in comp_index[(school,row["cip"][:7],level)]:
                    sn=completion_snap[c["snapshot_id"]]
                    matched.append({"level":level,"major":c["major_number"],"count":c["completion_count"],"period_start":sn["period_start"],"period_end":sn["period_end"],"source":sn["source_observation_id"],"flag":c["reporting_flag"]})
            row["completion"]=matched
            row["corroborated"]=any(x["count"] is not None and x["count"]>0 for x in matched)
            corroborated+=row["corroborated"];with_min+=bool(row["minimum"])
        candidates+=len(listings)
        # Only a real Texas-address identity record is stronger evidence; source counts are not popularity.
        reg_rows=[{"name":r["source_name"],"city":r["city"],"state":r["state"],"status":r["registry_status"],"method":r["match_method"],"source":registry_snap[r["snapshot_id"]]["source_observation_id"]} for r in reg[school]]
        identity_sources=sorted({r["source"] for r in reg_rows if r["state"]=="TX" or r["status"]=="training_inventory_listed"})
        gp=[]
        for p in grade_by[school]:
            cat=catalog[p["catalog_id"]];v=json_value(p["policy_json"]);gp.append({"id":p["id"],"catalog":cat["label"],"start_year":cat["start_year"],"end_year":cat["end_year"],"level":p["academic_level"],"scale":p["scale_max"],"source":p["source_observation_id"],"policy":v,"values":[{"symbol":x["symbol"],"points":x["points"],"counts":x["counts_in_gpa"],"earns_credit":x["earns_credit"]} for x in grades[p["id"]]],"historical":bool(v.get("historical_only",False))})
        gp.sort(key=lambda p:(not p["historical"],p["start_year"],p["id"]),reverse=True)
        pol=[{"type":p["policy_type"],"summary":p["summary"],"details":json_value(p["details_json"]),"source":p["source_observation_id"],"status":p["verification_status"]} for p in policy[school]]
        plans=plan_by[school]
        for plan in plans:all_plans[plan["id"]]={**plan,"school":school}
        schools[school]={"id":school,"name":s["name"],"state":"Texas","category":s["category"],"website":s["official_website"],"federal_id":s["federal_unitid"],"aliases":[a["alias"] for a in aliases[school]],"city":next((r["city"] for r in reg_rows if r["state"]=="TX" and r["city"]),None),"identity_sources":identity_sources,"registry":reg_rows,"coverage":{r["domain"]:r["state"] for r in cov[school]},"program_count":len(listings),"completion_rows":len(comps[school]),"minimum_records":len(minimum[school]),"plans":plans,"grading":gp,"policies":pol,"programs":sorted(listings,key=lambda r:(r["title"].casefold(),r["level"],r["cip"])),"minimum":[minimum_record(r) for r in minimum[school]],"historic_completions":len(comps[school])}
    transfers=defaultdict(list)
    for r in d["transfer_equivalencies"]:
        sending=courses[r["sending_course_id"]];receiving=courses.get(r["receiving_course_id"])
        transfers[r["receiving_institution_id"]].append({"from":sending["institution_id"],"from_name":inst[sending["institution_id"]]["name"],"to":r["receiving_institution_id"],"code":sending["code"],"target":receiving["code"] if receiving else None,"status":r["status"],"catalog":catalog[r["catalog_id"]]["label"] if r["catalog_id"] else None,"program":r["applicable_program_version_id"],"min_grade":r["min_grade"],"source":r["source_observation_id"],"notes":r["notes"]})
    observations={r["id"]:{**r,"publisher":source[r["source_id"]]["publisher"],"title":source[r["source_id"]]["title"],"url":source[r["source_id"]]["url"]} for r in d["source_observations"]}
    latest=max(r["observed_on"] for r in d["source_observations"])
    return {"release":{"as_of":latest,"state":"Texas","snapshot_type":"reviewed repository snapshot","school_records":len(schools),"raw_state_rows":len(d["inventory_program_listings"]),"matched_display_program_awards":candidates,"cross_source_completion_signals":corroborated,"minimum_credit_candidates":with_min,"unmatched_source_rows":unmatched,"invalid_matched_rows":invalid,"historic_completion_rows":len(d["federal_completion_records"]),"minimum_credit_records":len(d["minimum_credit_records"]),"detailed_plans":len(all_plans),"current_grading_schools":sum(any(not p["historical"] for p in s["grading"]) for s in schools.values()),"historical_grading_schools":sum(any(p["historical"] for p in s["grading"]) for s in schools.values()),"live_refresh":False,"data_gates_passed":gates},"schools":schools,"plans":all_plans,"transfers":transfers,"observations":observations,"levels":LEVELS}
def main():
    p=argparse.ArgumentParser();p.add_argument("--database",type=Path,default=ROOT.parent/"Database"/"Texas");p.add_argument("--out",type=Path,default=ROOT/"dist"/"server"/"index.js");args=p.parse_args()
    data=compile_data(args.database)
    # Use JSON encoding for literal assets/data instead of evaluating input.
    assets={name:(ROOT/"public"/name).read_text(encoding="utf-8") for name in ["index.html","styles.css","app.js","academic-import.mjs","planning.mjs"]}
    pdfjs=ROOT/"node_modules"/"pdfjs-dist"
    try:
        package=json.loads((pdfjs/"package.json").read_text(encoding="utf-8"))
        if package.get("version")!="6.5.438":raise ValueError("Unexpected PDF.js dependency version")
        for name in ["pdf.min.mjs","pdf.worker.min.mjs","pdf.renderer.min.mjs"]:
            assets[name]=(pdfjs/"build"/name).read_text(encoding="utf-8")
        assets["pdfjs-license.txt"]=(pdfjs/"LICENSE").read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise SystemExit("Install locked dependencies: npm --prefix App ci --ignore-scripts --omit=optional") from exc
    # OCR model and WASM are generated static assets, not part of the Worker bundle.
    modules=ROOT/"node_modules"
    ocr=ROOT/"dist"/"assets"/"ocr"
    ocr.mkdir(parents=True,exist_ok=True)
    files={
        "tesseract.esm.min.js":modules/"tesseract.js"/"dist"/"tesseract.esm.min.js",
        "worker.min.js":modules/"tesseract.js"/"dist"/"worker.min.js",
        "eng.traineddata.gz":modules/"@tesseract.js-data"/"eng"/"4.0.0_best_int"/"eng.traineddata.gz",
        "tesseract-license.txt":modules/"tesseract.js"/"LICENSE.md",
        "core-license.txt":modules/"tesseract.js-core"/"LICENSE",
    }
    for variant in ["lstm","simd-lstm","relaxedsimd-lstm"]:
        name=f"tesseract-core-{variant}.wasm.js"
        files[name]=modules/"tesseract.js-core"/name
    for path in (pdfjs/"standard_fonts").iterdir():
        if path.suffix in (".pfb",".ttf") or path.name.startswith("LICENSE_"):files[path.name]=path
    for name,source in files.items():shutil.copyfile(source,ocr/name)
    text="const DATA = "+json.dumps(data,ensure_ascii=False,separators=(",",":"))+";\nconst ASSETS = "+json.dumps(assets,ensure_ascii=False,separators=(",",":"))+";\nconst OCR_FILES = "+json.dumps(sorted(files))+";\n"+(ROOT/"worker.js").read_text(encoding="utf-8")
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(text,encoding="utf-8")
    print(json.dumps({**data["release"],"worker_bytes":args.out.stat().st_size,"sha256":hashlib.sha256(args.out.read_bytes()).hexdigest()},indent=2))
if __name__=="__main__":main()

