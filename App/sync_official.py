"""Download official IPEDS releases into quarantine, never into the public database.

Explicit release year required. Check NCES release documentation before selecting a
new year. Local zip flags support inspected exports and offline testing.
"""
import argparse, csv, hashlib, io, json, re, ssl, zipfile
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler, Request
from build import ROOT, read_state

ORIGIN="https://nces.ed.gov/ipeds/complete-data-files/"
MAX_DOWNLOAD=80*1024*1024
MAX_UNCOMPRESSED=512*1024*1024
MAX_ROWS=2_000_000
HD_FIELDS={"UNITID","INSTNM","STABBR","CITY","ZIP","WEBADDR"}
C_FIELDS={"UNITID","CIPCODE","AWLEVEL","MAJORNUM","CTOTALT","XCTOTALT"}

def official(url):
    u=urlsplit(url)
    return u.scheme=="https" and u.hostname=="nces.ed.gov" and not u.username and not u.password and u.port in (None,443) and u.path.startswith("/ipeds/complete-data-files/") and not u.query and not u.fragment

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official(newurl): raise ValueError("Redirect outside official download scope")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download(url):
    if not official(url):raise ValueError("Unauthorized source origin")
    opener=build_opener(HTTPSHandler(context=ssl.create_default_context()),SafeRedirect())
    with opener.open(Request(url,headers={"User-Agent":"ChitranjiDataReview/1.0","Accept":"application/zip, application/octet-stream"}),timeout=35) as response:
        if not official(response.geturl()):raise ValueError("Unauthorized final URL")
        raw=response.read(MAX_DOWNLOAD+1)
    if len(raw)>MAX_DOWNLOAD:raise ValueError("Download too large")
    return raw

def archive_rows(raw, required):
    if len(raw)>MAX_DOWNLOAD:raise ValueError("Archive too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members=archive.infolist()
        if len(members)>30 or sum(x.file_size for x in members)>MAX_UNCOMPRESSED:raise ValueError("Archive limits exceeded")
        candidates=[x for x in members if not x.is_dir() and x.filename.lower().endswith(".csv")]
        if len(candidates)!=1:raise ValueError("Expected exactly one CSV table")
        with archive.open(candidates[0]) as binary, io.TextIOWrapper(binary,encoding="utf-8-sig",errors="strict",newline="") as stream:
            # Federal data may use Windows-1252; require explicitly reviewed encoding if changed.
            reader=csv.DictReader(stream)
            if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not required<=set(reader.fieldnames):raise ValueError("Unexpected CSV schema")
            for i,r in enumerate(reader,1):
                if i>MAX_ROWS:raise ValueError("Row limit exceeded")
                if None in r or any(v is None for v in r.values()):raise ValueError("Malformed CSV row")
                yield r

def stage(hd_raw,c_raw,state,year,origin):
    known=read_state(state)
    canonical={s["federal_unitid"]:s for s in known["institutions"] if s["federal_unitid"]}
    directory={}; all_uid=set(); issues=[]
    for r in archive_rows(hd_raw,HD_FIELDS):
        uid=r["UNITID"].strip()
        if not re.fullmatch(r"\d{6,8}",uid) or uid in all_uid or not r["INSTNM"].strip():raise ValueError("Invalid or duplicate directory identity")
        all_uid.add(uid)
        if r["STABBR"]=="TX":directory[uid]={k:r[k] for k in sorted(HD_FIELDS)}
    if not 100<=len(directory)<=1500 or len(all_uid)<1000:raise ValueError("Directory coverage sanity gate failed")
    completions=[]; seen=set()
    for r in archive_rows(c_raw,C_FIELDS):
        uid=r["UNITID"].strip()
        if uid not in all_uid:raise ValueError("Completion reporting ID absent from same-release directory")
        if uid not in directory:continue
        cip=r["CIPCODE"].strip();level=r["AWLEVEL"].strip();major=r["MAJORNUM"].strip();count=r["CTOTALT"].strip()
        if not (cip=="99" or re.fullmatch(r"\d{2}\.\d{4}",cip)) or not level.isdigit() or not major.isdigit() or (count and not re.fullmatch(r"-?\d+",count)):raise ValueError("Invalid completion schema value")
        key=(uid,cip,level,major)
        if key in seen:raise ValueError("Duplicate completion key")
        seen.add(key)
        completions.append({k:r[k] for k in sorted(C_FIELDS)})
    if len(completions)<1000:raise ValueError("Completion coverage sanity gate failed")
    prior={r["source_key"]:r for r in known["registry_records"] if r["snapshot_id"].startswith("ipeds-hd")}
    for uid,r in directory.items():
        p=prior.get(uid)
        if p is None:issues.append({"type":"new_federal_identity","unitid":uid,"name":r["INSTNM"]})
        elif (r["INSTNM"].strip().casefold(),r["CITY"].strip().casefold())!=(p["source_name"].strip().casefold(),(p["city"] or "").strip().casefold()):
            issues.append({"type":"identity_change","unitid":uid,"old_name":p["source_name"],"new_name":r["INSTNM"],"old_city":p["city"],"new_city":r["CITY"]})
    for uid in sorted(set(prior)-set(directory)):issues.append({"type":"missing_or_out_of_state","unitid":uid,"old_name":prior[uid]["source_name"]})
    return {"status":"quarantined_pending_review","not_app_data":True,"release_year":year,"retrieved_at":datetime.now(timezone.utc).isoformat(),"provenance":origin,"hashes":{"directory_sha256":hashlib.sha256(hd_raw).hexdigest(),"completion_sha256":hashlib.sha256(c_raw).hexdigest()},"counts":{"texas_directory":len(directory),"texas_completion_rows":len(completions),"directory_ids_already_mapped":len(set(directory)&set(canonical)),"identity_issues":len(issues)},"identity_review":issues,"required_review":["Confirm official release and data dictionary","Compare Texas identity changes with THECB records","Confirm differences with institution catalogs where relevant","Review coverage changes and approve canonical JSON independently","Rebuild and pass all release tests"],"directory":directory,"completion_rows":completions}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--year",type=int,required=True);p.add_argument("--hd-file",type=Path);p.add_argument("--completions-file",type=Path)
    p.add_argument("--database",type=Path,default=ROOT.parent/"Database"/"Texas");args=p.parse_args()
    if not 2020<=args.year<=datetime.now(timezone.utc).year:raise SystemExit("Invalid release year")
    if bool(args.hd_file)!=bool(args.completions_file):raise SystemExit("Provide both local archives or neither")
    urls=[ORIGIN+f"HD{args.year}.zip",ORIGIN+f"C{args.year}_A.zip"]
    if args.hd_file:
        files=[args.hd_file,args.completions_file]
        if any(x.stat().st_size>MAX_DOWNLOAD for x in files):raise SystemExit("Local archive exceeds size limit")
        raw=[x.read_bytes() for x in files];origin={"mode":"local_unverified_files","expected_urls":urls}
    else:
        raw=[download(url) for url in urls];origin={"mode":"official_https","urls":urls}
    result=stage(*raw,args.database,args.year,origin)
    out=ROOT/".cache"/"review"/str(args.year)
    out.mkdir(parents=True,exist_ok=True)
    stamp=result["hashes"]["directory_sha256"][:12]+"-"+result["hashes"]["completion_sha256"][:12]
    path=out/f"review-{stamp}.json"
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2));tmp.replace(path)
    print(json.dumps({"status":result["status"],"counts":result["counts"],"review_file":str(path)},indent=2))
if __name__=="__main__":main()
