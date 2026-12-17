"""Download official IPEDS releases into quarantine, never into the public database.

Use an explicit release year or probe for the newest available official pair.
An available ZIP pair does not establish final release status. Local zip flags support inspected exports and offline testing.
"""
import argparse, csv, hashlib, io, json, re, ssl, zipfile
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler, Request
from build import ROOT, read_state, validate, verify_provenance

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

def discover_release(min_year, max_year, fetch=download):
    """Probe only known official paths, falling back only on explicit not-found responses."""
    for year in range(max_year, min_year - 1, -1):
        urls=[ORIGIN+f"HD{year}.zip",ORIGIN+f"C{year}_A.zip"]
        try:
            raw=[fetch(url) for url in urls]
        except HTTPError as exc:
            if exc.code in (404,410):
                continue
            raise
        if not all(zipfile.is_zipfile(io.BytesIO(blob)) for blob in raw):
            raise ValueError("Release probe returned non-ZIP content; cannot establish availability")
        return year, urls, raw
    raise ValueError("No complete official IPEDS release pair found")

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

def review_baseline(known, directory, completions, year, hashes):
    """Compare explicit source versions, without promoting corroboration to approval."""
    snapshots = [s for s in known["registry_snapshots"] if s["id"].startswith("ipeds-hd")]
    if not snapshots:
        raise ValueError("No approved federal directory baseline")
    same = [s for s in snapshots if s["source_year"] == year]
    if len(same) > 1:
        raise ValueError("Ambiguous same-year directory baseline")
    baseline = same[0] if same else max(snapshots, key=lambda s: (s["source_year"], s["id"]))
    prior = {}
    state_evidence = {}
    for row in known["registry_records"]:
        if row["snapshot_id"] == baseline["id"]:
            uid = row["source_key"]
            if uid in prior:
                raise ValueError("Duplicate baseline federal identity")
            prior[uid] = row
        elif row["snapshot_id"].startswith("thecb-") and row["state"] == "TX" and row["institution_id"]:
            state_evidence.setdefault(row["institution_id"], []).append(row)
    if len(prior) != baseline["record_count"]:
        raise ValueError("Baseline registry count mismatch")
    issues = []
    for uid in sorted(set(directory) | set(prior)):
        current, old = directory.get(uid), prior.get(uid)
        if old is None:
            issues.append({"type": "new_federal_identity", "unitid": uid, "name": current["INSTNM"]})
        elif current is None:
            issues.append({"type": "missing_or_out_of_state", "unitid": uid, "old_name": old["source_name"]})
        elif (current["INSTNM"].strip().casefold(), current["CITY"].strip().casefold(), current["ZIP"].strip()) != (
            old["source_name"].strip().casefold(), (old["city"] or "").strip().casefold(), (old["zip"] or "").strip()
        ):
            issues.append({"type": "identity_change", "unitid": uid, "old_name": old["source_name"],
                           "new_name": current["INSTNM"], "old_city": old["city"], "new_city": current["CITY"],
                           "old_zip": old["zip"], "new_zip": current["ZIP"]})
        else:
            continue
        # Prior state evidence is a research lead, never a live independent verification.
        issues[-1]["prior_state_evidence"] = [
            {"name": r["source_name"], "snapshot": r["snapshot_id"], "status": r["registry_status"]}
            for r in state_evidence.get(old["institution_id"] if old else None, [])
        ]
    comp_snapshots = [s for s in known["federal_completion_snapshots"] if s["directory_snapshot_id"] == baseline["id"]]
    if len(comp_snapshots) != 1:
        raise ValueError("Expected one completion baseline for selected directory")
    comp_base = comp_snapshots[0]
    old_rows = {}
    for r in known["federal_completion_records"]:
        if r["snapshot_id"] != comp_base["id"]:
            continue
        key = (r["unitid"], r["cip_code"], r["award_level"], r["major_number"])
        if key in old_rows:
            raise ValueError("Duplicate baseline completion key")
        old_rows[key] = (r["completion_count"], r["reporting_flag"] or "")
    if len(old_rows) != comp_base["detailed_rows"]:
        raise ValueError("Baseline completion count mismatch")
    # Only compare prior canonical keys: raw federal exports also contain aggregate
    # rows and reporting entities not eligible for the app's canonical dataset.
    fresh = {}
    for r in completions:
        if r["CIPCODE"].strip() == "99":
            continue
        key = (r["UNITID"].strip(), r["CIPCODE"].strip(), int(r["AWLEVEL"]), int(r["MAJORNUM"]))
        count = r["CTOTALT"].strip()
        fresh[key] = (int(count) if count and int(count) >= 0 else None, r["XCTOTALT"].strip())
    missing = sorted(old_rows.keys() - fresh.keys())
    changed = sorted(k for k in old_rows.keys() & fresh.keys() if old_rows[k] != fresh[k])
    additional = sorted(fresh.keys() - old_rows.keys())
    return {
        "baseline_year": baseline["source_year"],
        "comparison_kind": "same_release_revision" if same else "cross_year_change",
        "archive_hash_matches": {
            "directory": hashes["directory_sha256"] == baseline["original_sha256"] if same else None,
            "completions": hashes["completion_sha256"] == comp_base["original_sha256"] if same else None,
        },
        "identity_review": issues,
        "completion_review": {
            "missing_canonical_keys": [list(k) for k in missing],
            "changed_canonical_keys": [{"key": list(k), "previous": old_rows[k], "incoming": fresh[k]} for k in changed],
            "additional_raw_keys": [list(k) for k in additional],
            "additional_raw_keys_note": "May include unmapped or ineligible reporting entities; not approved new programs.",
        },
        "counts": {"baseline_directory": len(prior), "baseline_detailed_completions": len(old_rows),
                   "missing_canonical_keys": len(missing), "changed_canonical_keys": len(changed),
                   "additional_raw_keys": len(additional), "identity_issues": len(issues)},
        "state_crosscheck": "Retained THECB identity leads only; live state and catalog confirmation required.",
    }

def stage(hd_raw,c_raw,state,year,origin):
    known=read_state(state)
    validate(known,state)
    verify_provenance(known,state)
    canonical={}
    for s in known["institutions"]:
        uid=s["federal_unitid"]
        if uid:
            if uid in canonical:raise ValueError("Duplicate canonical federal identity")
            canonical[uid]=s
    directory={}; all_uid=set()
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
        key=(uid,cip,int(level),int(major))
        if key in seen:raise ValueError("Duplicate completion key")
        seen.add(key)
        completions.append({k:r[k] for k in sorted(C_FIELDS)})
    if len(completions)<1000:raise ValueError("Completion coverage sanity gate failed")
    hashes={"directory_sha256":hashlib.sha256(hd_raw).hexdigest(),"completion_sha256":hashlib.sha256(c_raw).hexdigest()}
    review=review_baseline(known,directory,completions,year,hashes)
    return {"status":"quarantined_pending_review","not_app_data":True,"release_year":year,"retrieved_at":datetime.now(timezone.utc).isoformat(),"provenance":origin,"hashes":hashes,"counts":{"texas_directory":len(directory),"texas_completion_rows":len(completions),"directory_ids_already_mapped":len(set(directory)&set(canonical)),**review["counts"]},"review":review,"required_review":["Confirm official release and data dictionary","Compare Texas identity changes with current THECB records","Confirm differences with institution catalogs where relevant","Review coverage changes and approve canonical JSON independently","Rebuild and pass all release tests"],"directory":directory,"completion_rows":completions}

def eligible_revision(result):
    """Only bounded changes to existing historical counts can be automatically proposed."""
    r=result["review"];c=r["counts"];hashes=r["archive_hash_matches"]
    if result["provenance"]["mode"]!="official_https":return False,"local inputs are unverified"
    if r["comparison_kind"]!="same_release_revision" or hashes["directory"] is not True:return False,"new release or changed identity archive"
    if c["identity_issues"] or c["missing_canonical_keys"] or c["additional_raw_keys"]:return False,"identity or key set requires review"
    if hashes["completions"] is True:return False,"same archive; no changes"
    changes=r["completion_review"]["changed_canonical_keys"]
    if not changes:return False,"no canonical count changes"
    if len(changes)>min(500,max(1,c["baseline_detailed_completions"]//20)):return False,"change volume requires review"
    for x in changes:
        old,flag=x["previous"];new,newflag=x["incoming"]
        if old is None or new is None or flag!=newflag or min(old,new)<0 or abs(new-old)>max(5,old//4):
            return False,"non-numeric, flag, or large count change requires review"
    return True,"bounded same-release historical count revisions"

def apply_revision(state,result):
    """Apply to an isolated copy; caller validates and only then copies the changed files."""
    from build import compile_data
    import shutil,tempfile
    eligible,reason=eligible_revision(result)
    if not eligible:return {"published":False,"reason":reason}
    # Re-fetch the exact same official archives. Any inconsistency fails closed.
    for url,key in zip(result["provenance"]["urls"],["directory_sha256","completion_sha256"]):
        if hashlib.sha256(download(url)).hexdigest()!=result["hashes"][key]:
            raise ValueError("Second official retrieval disagrees")
    known=read_state(state)
    year=result["release_year"]
    directory=next(s for s in known["registry_snapshots"] if s["id"].startswith("ipeds-hd") and s["source_year"]==year)
    baseline=next(s for s in known["federal_completion_snapshots"] if s["directory_snapshot_id"]==directory["id"])
    observation=next(o for o in known["source_observations"] if o["id"]==baseline["source_observation_id"])
    if observation["content_sha256"]!=baseline["original_sha256"]:raise ValueError("Baseline provenance mismatch")
    new_id=max(o["id"] for o in known["source_observations"])+1
    changes={tuple(x["key"]):x for x in result["review"]["completion_review"]["changed_canonical_keys"]}
    touched=[];updated=set()
    def write(path,obj):
        # Match the canonical compact partition convention instead of reformatting unchanged rows.
        text='{\n  "format_version": 1,\n  "tables": {\n'+',\n'.join(
            '    '+json.dumps(k)+': [\n'+',\n'.join('      '+json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in rows)+'\n    ]'
            for k,rows in obj["tables"].items())+'\n  }\n}\n'
        path.write_text(text,encoding="utf-8")
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)/"Texas";shutil.copytree(state,work)
        paths=[work/"state.json",*sorted((work/"institutions").rglob("*.json")),*sorted((work/"registry").rglob("*.json"))]
        for path in paths:
            obj=json.loads(path.read_text(encoding="utf-8"));tables=obj["tables"];dirty=False
            if path==work/"state.json":
                tables["source_observations"].append({"id":new_id,"source_id":observation["source_id"],"observed_on":datetime.now(timezone.utc).date().isoformat(),"content_sha256":result["hashes"]["completion_sha256"],"observation_kind":"local_snapshot","review_status":"approved","notes":"Automated bounded historical count revision: identical directory archive, same release and keys, matching repeated official retrieval, numeric and relational gates. Git preserves prior revision."})
                dirty=True
            for snap in tables.get("federal_completion_snapshots",[]):
                if snap["id"]==baseline["id"]:
                    snap["original_sha256"]=result["hashes"]["completion_sha256"];snap["source_observation_id"]=new_id;dirty=True
            for row in tables.get("federal_completion_records",[]):
                if row["snapshot_id"]!=baseline["id"]:continue
                key=(row["unitid"],row["cip_code"],row["award_level"],row["major_number"])
                if key not in changes:continue
                change=changes[key]
                if tuple(change["previous"])!=(row["completion_count"],row["reporting_flag"] or "") or key in updated:raise ValueError("Canonical count changed during review")
                row["completion_count"],row["reporting_flag"]=change["incoming"];updated.add(key);dirty=True
            if dirty:write(path,obj);touched.append(path.relative_to(work))
        if updated!=set(changes):raise ValueError("Missing candidate keys")
        compile_data(work)
        # A subsequent Git diff/CI gate must pass before publishing the proposal.
        for path in touched:shutil.copyfile(work/path,state/path)
    return {"published":False,"proposal_ready":True,"changed_counts":len(updated),"files":len(touched),"reason":reason}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    release=p.add_mutually_exclusive_group(required=True)
    release.add_argument("--year",type=int);release.add_argument("--latest",action="store_true")
    p.add_argument("--hd-file",type=Path);p.add_argument("--completions-file",type=Path)
    p.add_argument("--database",type=Path,default=ROOT.parent/"Database"/"Texas");p.add_argument("--promote-safe-revision",action="store_true");args=p.parse_args()
    if args.year is not None and not 2020<=args.year<=datetime.now(timezone.utc).year:raise SystemExit("Invalid release year")
    if bool(args.hd_file)!=bool(args.completions_file):raise SystemExit("Provide both local archives or neither")
    if args.latest and args.hd_file:raise SystemExit("Local archives require an explicit release year")
    if args.latest:
        known=read_state(args.database)
        validate(known,args.database);verify_provenance(known,args.database)
        years=[r["source_year"] for r in known["registry_snapshots"] if r["id"].startswith("ipeds-hd")]
        if not years or not 2020<=max(years)<=datetime.now(timezone.utc).year:raise SystemExit("Invalid comparison baseline")
        args.year,urls,raw=discover_release(max(years),datetime.now(timezone.utc).year)
        origin={"mode":"official_https","urls":urls,"discovery":"newest accessible paired ZIPs; confirm release status separately"}
    elif args.hd_file:
        urls=[ORIGIN+f"HD{args.year}.zip",ORIGIN+f"C{args.year}_A.zip"]
        files=[args.hd_file,args.completions_file]
        if any(x.stat().st_size>MAX_DOWNLOAD for x in files):raise SystemExit("Local archive exceeds size limit")
        raw=[x.read_bytes() for x in files];origin={"mode":"local_unverified_files","expected_urls":urls}
    else:
        urls=[ORIGIN+f"HD{args.year}.zip",ORIGIN+f"C{args.year}_A.zip"]
        raw=[download(url) for url in urls];origin={"mode":"official_https","urls":urls}
    result=stage(*raw,args.database,args.year,origin)
    out=ROOT/".cache"/"review"/str(args.year)
    out.mkdir(parents=True,exist_ok=True)
    stamp=result["hashes"]["directory_sha256"][:12]+"-"+result["hashes"]["completion_sha256"][:12]
    path=out/f"review-{stamp}.json"
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2));tmp.replace(path)
    if args.promote_safe_revision:
        print(json.dumps(apply_revision(args.database,result),indent=2))
    print(json.dumps({"status":result["status"],"counts":result["counts"],"hash_matches":result["review"]["archive_hash_matches"],"review_file":str(path)},indent=2))
if __name__=="__main__":main()
