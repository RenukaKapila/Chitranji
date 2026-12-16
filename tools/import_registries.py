#!/usr/bin/env python3
"""Load official IPEDS directory/completions and THECB private authorization records.

This operates on a disposable v3 SQLite build, preserves existing IDs and dated evidence,
and exports partitions separately using catalog_store.py. No scraping or network required.
Federal data is filtered to STABBR=TX; private roster entries outside Texas remain evidence
but do not enter the searchable Texas institution directory. Source snapshots are dated.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import unicodedata
import zipfile
from collections import defaultdict
from urllib.parse import urlparse

DATE = "2026-12-16"
HD_URL = "https://nces.ed.gov/ipeds/complete-data-files/HD2025.zip"
C_URL = "https://nces.ed.gov/ipeds/complete-data-files/C2025_A.zip"
DICT_URL = "https://nces.ed.gov/ipeds/complete-data-files/C2025_A_Dict.zip"
PPI_URL = "https://reportcenter.highered.texas.gov/agency-publication/miscellaneous/private-postsecondary-institutions-operating-in-texas/"
UTA_URL = "https://catalog.uta.edu/catalogcontents/"
# Reviewed exact institution/campus name variants; keyed by federal reporting ID. Do not
# auto-merge campuses with the parent university solely because names look similar.
ALIASES = {
 "222992":"austin-community-college","224642":"el-paso-community-college-district",
 "225520":"howard-college-district","225876":"jacksonville-college",
 "226408":"college-of-the-mainland-community-college","227331":"our-lady-of-the-lake-university-of-san-antonio",
 "227845":"st-edward-s-university","227854":"alamo-district-st-philip-s-college",
 "227924":"alamo-district-san-antonio-college","227979":"san-jacinto-college-district",
 "228723":"texas-a-m-university","228866":"texas-chiropractic-college",
 "246354":"alamo-district-palo-alto-college","382911":"state-howard-county-junior-college-districtsouthwest-college-for-the-deaf",
 "388520":"college-of-biblical-studies","420398":"alamo-district-northwest-vista-college",
 "488730":"alamo-district-northeast-lakeview-college","492689":"texas-tech-university-health-sciences-center-el-paso",
}
# Reviewed PPI-name to IPEDS reporting-ID links. Matching names plus street/ZIP evidence
# distinguishes providers operating multiple campuses. Same-name relocations are not merged.
PPI_ALIASES = {
 "American College of Acupuncture and Oriental Medicine - Houston":"429085",
 "Chamberlain University - Houston":"466930",
 "Culinary Institute Lenotre - Houston":"444565",
 "DeVry University - Irving Campus":"482635",
 "Fortis College - Houston South":"392415",
 "Fortis Institute - Houston North":"459958",
 "Galen College of Nursing - Dallas":"499273",
 "Galen College of Nursing - Houston":"498474",
 "Houston Baptist University":"225399",
 "Houston Career Institute":"501576",
 "Interactive College of Technology – Houston Gessner (Southwest)":"367361",
 "Interactive College of Technology - Houston Greenspoint (North)":"443696",
 "North American University - Houston":"461795",
 "Remington College – League City":"451857",
 "Remington College – North Richland Hills Campus":"377111",
 "Seminary of the Southwest":"224712",
 "Southern Career Institute-Brownsville":"459967",
 "Southern Career Institute-Corpus Christi":"405076",
 "Southern Career Institute-Harlingen":"459985",
 "Southern Career Institute-Pharr":"408385",
 "Southern Career Institute-San Antonio North":"482015",
 "Southern Career Institute-San Antonio South":"430245",
 "Southern Career Institute-Waco":"493992",
 "Strayer University - North Dallas":"458973",
 "The Chicago School":"501549",
 "The College of Health Care Professions – Houston Med Center":"379746",
 "The College of Health Care Professions - Houston Northwest":"392257",
 "The College of Health Care Professions - Houston Southwest":"447591",
 "The College of Health Care Professions - McAllen":"489283",
 "The College of Health Care Professions - San Antonio South":"492722",
 "Tulsa Welding School & Technology Center":"486798",
 "Universal Technical Institute - Houston":"229416",
 "Universal Technical Institute of Northern Texas":"460543",
 "West Coast University – Texas":"477039",
 "Western Technical College - El Paso (Diana Campus)":"224660",
 "Western Technical College - El Paso (Main Campus)":"224679",
}
def j(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s):
    s=unicodedata.normalize("NFKD",s.casefold());s=re.sub(r"\bthe\b","",s)
    return re.sub(r"[^a-z0-9]","",s)
def slug(s):return re.sub(r"[^a-z0-9]+","-",unicodedata.normalize("NFKD",s.casefold())).strip("-")[:75]
def rows_from_zip(p):
    with zipfile.ZipFile(p) as z:
        names=[x for x in z.namelist() if x.lower().endswith(".csv")]
        if len(names)!=1:raise ValueError("Unexpected IPEDS CSV contents")
        with io.TextIOWrapper(z.open(names[0]),encoding="utf-8-sig") as f:
            yield from csv.DictReader(f)
def website(raw):
    if not raw or raw in ("-2","-3"):return None
    raw=raw.strip()
    if not raw.startswith(("http://","https://")):raw="https://"+raw
    try:
        u=urlparse(raw)
        if not u.hostname or "." not in u.hostname or any(x.isspace() for x in raw):return None
    except ValueError:return None
    return raw
def add(db,table,**row):
    return db.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' for _ in row)})",tuple(row.values()))
def observe(db,sid,title,publisher,url,path,notes,kind="directory"):
    d=sha(path)
    db.execute("INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?,?)",(sid,publisher,title,url,kind,180))
    prior=db.execute("SELECT id FROM source_observations WHERE source_id=? AND content_sha256=?",(sid,d)).fetchone()
    if prior:return prior[0]
    return add(db,"source_observations",source_id=sid,observed_on=DATE,content_sha256=d,
               observation_kind="local_snapshot",review_status="approved",notes=notes).lastrowid
def identities(db):
    aliases=defaultdict(set)
    for ident,name in db.execute("SELECT id,name FROM institutions UNION ALL SELECT institution_id,alias FROM institution_aliases"):
        aliases[norm(name)].add(ident)
    return aliases
def school(db,ident,name,category,source,year,url=None,unitid=None):
    add(db,"institutions",id=ident,name=name,state="TX",category=category,roster_source_id=source,
        roster_report_year=year,status="directory_only",official_website=url,federal_unitid=unitid)
    for domain in ("directory","programs","courses","grading","transfer","offerings"):
        add(db,"coverage",institution_id=ident,domain=domain,state="directory_verified" if domain=="directory" else "not_loaded",
            notes="Dated registry identity; institution/campus distinctions may need review." if domain=="directory"
            else "Not loaded; no automated academic conclusion.")
def category(r):
    if r["CONTROL"]=="1":return "public_college_other"
    if r["CONTROL"]=="3":return "private_for_profit"
    if r["DEGGRANT"]=="2":return "private_career"
    return "private_nonprofit_other"

def ipeds_load(db,path):
    rows=[r for r in rows_from_zip(path) if r["STABBR"]=="TX"]
    digest=sha(path);sid="ipeds-hd2025-"+digest[:12];source="ipeds_hd2025"
    obs=observe(db,source,"IPEDS 2025–26 directory: HD2025 release 1","NCES / U.S. Department of Education",HD_URL,path,
        "National ZIP original SHA-256. Selected Texas factual institutional fields only; no personal names, taxpayer numbers, enrollment or private student data.")
    if db.execute("SELECT 1 FROM registry_snapshots WHERE id=?",(sid,)).fetchone():return sid
    add(db,"registry_snapshots",id=sid,source_observation_id=obs,source_year=2025,scope="All HD2025 rows whose institutional address state is TX; includes administrative and inactive entities",original_sha256=digest,record_count=len(rows))
    aliases=identities(db)
    for r in rows:
        uid=r["UNITID"];name=r["INSTNM"];inst=None;method="none";url=website(r["WEBADDR"])
        if r["SECTOR"]=="0":status="administrative"
        elif r["ACT"]=="G":status="reported_branch"
        elif r["CYACTIVE"]!="1":status="inactive"
        else:
            status="active_school"
            old=db.execute("SELECT id FROM institutions WHERE federal_unitid=?",(uid,)).fetchone()
            if old:inst=old[0];method="prior_unitid"
            elif uid in ALIASES:
                inst=ALIASES[uid];method="reviewed_alias"
                if not db.execute("SELECT 1 FROM institutions WHERE id=?",(inst,)).fetchone():
                    raise ValueError("Missing reviewed alias: "+inst)
            else:
                ids=aliases.get(norm(name),set())
                if len(ids)==1:
                    inst=next(iter(ids));method="exact_name"
                    prior=db.execute("SELECT federal_unitid FROM institutions WHERE id=?",(inst,)).fetchone()[0]
                    if prior and prior!=uid:inst=None;method="none"
            if inst is None:
                inst="ipeds-"+uid;method="new_registry_identity"
                school(db,inst,name,category(r),source,2025,url,uid)
            else:
                db.execute("UPDATE institutions SET federal_unitid=?,official_website=COALESCE(official_website,?) WHERE id=?",(uid,url,inst))
                if name!=db.execute("SELECT name FROM institutions WHERE id=?",(inst,)).fetchone()[0]:
                    db.execute("INSERT OR IGNORE INTO institution_aliases VALUES(?,?)",(inst,name))
        fields={k:r[k] for k in ("ACT","SECTOR","CONTROL","ICLEVEL","HLOFFER","DEGGRANT","OPENPUBL","CYACTIVE","POSTSEC","PSEFLAG","PSET4FLG","OPEFLAG","INSTCAT","CLOSEDAT","NEWID")}
        add(db,"registry_records",id=sid+"-"+uid,snapshot_id=sid,source_key=uid,source_name=name,
            address=r["ADDR"],city=r["CITY"],state=r["STABBR"],zip=r["ZIP"],website=url,registry_status=status,
            institution_id=inst,match_method=method,source_fields_json=j(fields))
    return sid

def parse_ppi(pdf):
    raw=subprocess.check_output(["pdftotext","-layout",str(pdf),"-"],text=True)
    l=raw.splitlines();result=[]
    for i,a in enumerate(l):
        if not re.search(r"•\s*Address:",a):continue
        k=i-1
        while k>=0 and (not l[k].strip() or "Rev. January" in l[k]):k-=1
        name=l[k].strip()
        if not name or "•" in name:raise ValueError("Unresolved PPI name near address: "+a)
        address=re.sub(r"^.*?•\s*Address:\s*","",a).strip()
        oversight=""
        for k in range(i+1,min(i+16,len(l))):
            s=l[k].strip()
            if not s or "Rev. January" in s:continue
            if re.search(r"•\s*(?:T\s+)?Type of Oversight:",s):
                oversight=re.sub(r"^•\s*(?:T\s+)?Type of Oversight:\s*","",s)
                for m in range(k+1,min(len(l),k+6)):
                    v=l[m].strip()
                    if not v or "Rev. January" in v:continue
                    if v.startswith("•") or "Accreditor:" in v:break
                    oversight+=" "+v
                break
            if "•" in s:break
            address+=" "+s
        # Some PDF bullets have no separate bullet before the accreditor label.
        oversight=oversight.split("THECB-recognized Accreditor:")[0].strip()
        if not oversight:raise ValueError("Missing oversight: "+name)
        if "Out-of-State" in oversight:kind="out_of_state_clinical_or_internship"
        elif "Exempt" in oversight:kind="exempt"
        elif "Provisional" in oversight:kind="provisional_authorization"
        elif "Certificate of Authority" in oversight:kind="certificate_of_authority"
        elif "Certificate of Authorization" in oversight:kind="certificate_of_authorization"
        else:kind="other_review"
        is_tx=bool(re.search(r"\b(?:TX|Texas)\b(?=\s*[, ]*(?:[lL]?\d{4,5}(?:-\d{4})?[A-Za-z]?\s*$|$))",address,re.I))
        zipcode=re.search(r"\b(\d{5})(?:-\d{4})?[A-Za-z]?\s*$",address)
        result.append({"name":name,"address":address,"oversight":kind,"texas":is_tx,"zip":zipcode.group(1) if zipcode else None})
    return result

def ppi_load(db,path,hd):
    records=parse_ppi(path);digest=sha(path);sid="thecb-ppi-2026-01-"+digest[:12];source="thecb_ppi_202601"
    obs=observe(db,source,"Private postsecondary institutions authorized to operate in Texas (January 2026)","THECB",PPI_URL,path,
                "January 2026 state authorization snapshot. Location and oversight categories are dated; not a current accreditation or admissions determination. Original PDF SHA-256.")
    if db.execute("SELECT 1 FROM registry_snapshots WHERE id=?",(sid,)).fetchone():return sid
    add(db,"registry_snapshots",id=sid,source_observation_id=obs,source_year=2026,scope="All address records in January 2026 authorized private-institution PDF; only Texas-address non-clinical records qualify for Texas directory",original_sha256=digest,record_count=len(records))
    # Snapshot identities prior to PPI additions. Match exact aliases plus city where the
    # federal directory provides a reporting city. No fuzzy name consolidation.
    aliases=identities(db)
    federal_by_inst={a:{"city":b,"zip":c} for a,b,c in db.execute("SELECT institution_id,city,zip FROM registry_records WHERE snapshot_id=? AND institution_id IS NOT NULL",(hd,))}
    for i,r in enumerate(records,1):
        name=r["name"];status="out_of_state";inst=None;method="none"
        if r["texas"] and r["oversight"]!="out_of_state_clinical_or_internship":
            status="texas_authorized_address"
            ids=aliases.get(norm(name),set())
            good=[]
            for ident in ids:
                known=federal_by_inst.get(ident)
                if not known or re.search(r"\b"+re.escape(known["city"])+r"\b",r["address"],re.I) or (r["zip"] and r["zip"]==known["zip"][:5]):
                    good.append(ident)
            # Where a state roster includes "- city" in the school label, allow exactly
            # matching the federal name after that suffix only with city or ZIP evidence.
            if not good:
                for ident,known in federal_by_inst.items():
                    city=known["city"]
                    if not re.search(r"\b"+re.escape(city)+r"\b",r["address"],re.I):continue
                    stem=re.sub(r"\s*[-–]\s*"+re.escape(city)+r"(?:\s+Campus)?\s*$","",name,flags=re.I)
                    if stem!=name and ident in aliases.get(norm(stem),set()):good.append(ident)
            if name in PPI_ALIASES:
                manual=db.execute("SELECT institution_id FROM registry_records WHERE snapshot_id=? AND source_key=?",(hd,PPI_ALIASES[name])).fetchone()
                if not manual or not manual[0]:raise ValueError("Missing reviewed PPI crosswalk "+name)
                inst=manual[0];method="reviewed_alias"
            elif len(set(good))==1:inst=good[0];method="exact_name_city"
            else:
                # Preserve the source identity as a distinct provisional campus record;
                # reconcile likely duplicates manually rather than dropping a school's data.
                suffix=hashlib.sha256((name+"|"+r["address"]).encode()).hexdigest()[:10]
                inst="thecb-ppi-"+slug(name)+"-"+suffix;method="new_registry_identity"
                if not db.execute("SELECT 1 FROM institutions WHERE id=?",(inst,)).fetchone():
                    school(db,inst,name,"private_registry_other",source,2026)
        elif r["texas"]:status="review_required"
        if inst and method in ("exact_name_city","reviewed_alias"):
            db.execute("INSERT OR IGNORE INTO institution_aliases VALUES(?,?)",(inst,name))
        add(db,"registry_records",id=sid+"-"+str(i),snapshot_id=sid,source_key=str(i),source_name=name,
            address=r["address"],city=None,state="TX" if r["texas"] else None,zip=r["zip"],website=None,registry_status=status,
            institution_id=inst,match_method=method,source_fields_json=j({"oversight_category":r["oversight"]}))
    return sid

def sti_load(db,path):
    data=json.loads(path.read_text());digest=sha(path);sid="twc-sti-2026-12-"+digest[:12]
    obs=observe(db,"twc_sti_school_list","Texas Workforce Commission State Training Inventory provider names","Texas Workforce Commission",data["source"],path,
                "Dropdown list of all schools and the career-school subset, dated retrieval. Not the separate live TWC licensing registry; names and provider codes do not prove current operation.")
    if db.execute("SELECT 1 FROM registry_snapshots WHERE id=?",(sid,)).fetchone():return sid
    rows=data["allSchools"];career={r["id"] for r in data["careerSchools"]};career_names={r["name"] for r in data["careerSchools"]}
    add(db,"registry_snapshots",id=sid,source_observation_id=obs,source_year=2026,scope="All provider options exposed by the official statewide training inventory; no physical location or active status asserted",original_sha256=digest,record_count=len(rows))
    aliases=identities(db)
    for r in rows:
        ids=aliases.get(norm(r["name"]),set())
        inst=next(iter(ids)) if len(ids)==1 else None
        add(db,"registry_records",id=sid+"-"+r["id"],snapshot_id=sid,source_key=r["id"],source_name=r["name"],
            registry_status="training_inventory_listed" if inst else "review_required",institution_id=inst,
            match_method="exact_name" if inst else "none",source_fields_json=j({"career_school_subset":r["id"] in career or r["name"] in career_names}))
    return sid

def completion_load(db,path,dictionary,hd):
    """Dictionary is a factual JSON mapping extracted from the official XLSX."""
    digest=sha(path);sid="ipeds-c2025a-"+digest[:12]
    obs=observe(db,"ipeds_c2025a","IPEDS 2025 awards/degrees conferred by program","NCES / U.S. Department of Education",C_URL,path,
                "Texas records joined to HD2025 reporting IDs; period 2024-07-01 to 2025-06-30. Only CIP, major, award level, aggregate count and report flag retained. Not current program availability.")
    d=json.loads(dictionary.read_text())
    dob=observe(db,"ipeds_c2025a_dict","IPEDS C2025_A data dictionary (selected CIP and award labels)","NCES / U.S. Department of Education",DICT_URL,dictionary,
                "SHA-256 of extracted factual dictionary labels, with original dictionary ZIP hash recorded in payload.")
    if db.execute("SELECT 1 FROM federal_completion_snapshots WHERE id=?",(sid,)).fetchone():return sid
    mapping={a:b for a,b in db.execute("SELECT source_key,institution_id FROM registry_records WHERE snapshot_id=?",(hd,))}
    rows=[r for r in rows_from_zip(path) if r["UNITID"] in mapping]
    detailed=[r for r in rows if r["CIPCODE"]!="99"]
    add(db,"federal_completion_snapshots",id=sid,source_observation_id=obs,directory_snapshot_id=hd,period_start="2024-07-01",period_end="2025-06-30",
        original_sha256=digest,selected_source_rows=len(rows),detailed_rows=len(detailed))
    for c in sorted({r["CIPCODE"] for r in detailed}):add(db,"federal_cip_codes",code=c,title=d["cip"][c],dictionary_observation_id=dob)
    for c in sorted({r["AWLEVEL"] for r in detailed}):add(db,"federal_award_levels",code=int(c),title=d["award"][c],dictionary_observation_id=dob)
    for r in detailed:
        count=int(r["CTOTALT"]) if r["CTOTALT"].isdigit() else None
        add(db,"federal_completion_records",snapshot_id=sid,unitid=r["UNITID"],institution_id=mapping[r["UNITID"]],
            cip_code=r["CIPCODE"],award_level=int(r["AWLEVEL"]),major_number=int(r["MAJORNUM"]),completion_count=count,reporting_flag=r["XCTOTALT"])
    return sid
def uta_load(db,path):
    d=json.loads(path.read_text())
    obs=observe(db,"uta_catalog_index_2026","UTA 2026–27 catalog contents index","UT Arlington",UTA_URL,path,
                "Visible official catalog navigation, factual titles and URLs only. Not verified program requirements.",kind="catalog")
    for a in d["links"]:
        if a["leaf"] and "Course Descriptions" in a["parents"]:kind="course_subject"
        elif a["leaf"] and "University Requirements & Policies" in a["parents"]:kind="policy"
        elif a["leaf"] and len(a["parents"])>=2 and (a["parents"][1].startswith("College of ") or a["parents"][1] in ("School of Social Work","University Programs")):kind="program_candidate"
        else:kind="navigation"
        db.execute("INSERT OR IGNORE INTO catalog_page_index VALUES(?,?,?,?,?,?)",
                   ("uta-2026-2027",a["url"],a["title"],kind,j(a["parents"]),obs))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path);p.add_argument("--ipeds",required=True,type=Path);p.add_argument("--ppi",required=True,type=Path)
    p.add_argument("--sti",required=True,type=Path);p.add_argument("--completions",required=True,type=Path);p.add_argument("--dictionary",required=True,type=Path);p.add_argument("--uta-index",required=True,type=Path)
    a=p.parse_args()
    with sqlite3.connect(a.db) as db:
        db.execute("PRAGMA foreign_keys=ON")
        hd=ipeds_load(db,a.ipeds)
        ppi_load(db,a.ppi,hd)
        sti_load(db,a.sti)
        completion_load(db,a.completions,a.dictionary,hd)
        uta_load(db,a.uta_index)
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]
        for row in db.execute("SELECT snapshot_id,registry_status,match_method,COUNT(*) FROM registry_records GROUP BY 1,2,3 ORDER BY 1,2,3"):print(*row)
        print("Institution records:",db.execute("SELECT COUNT(*) FROM institutions").fetchone()[0])
        print("Historical completion evidence rows:",db.execute("SELECT COUNT(*) FROM federal_completion_records").fetchone()[0])
        print("UTA index:",db.execute("SELECT kind,COUNT(*) FROM catalog_page_index GROUP BY kind").fetchall())
if __name__=="__main__":main()
