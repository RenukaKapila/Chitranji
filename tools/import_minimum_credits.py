#!/usr/bin/env python3
"""Import a THECB per-school Excel export (HTML) with exact degree abbreviations and minimum SCH."""
import argparse
import hashlib
from html.parser import HTMLParser
import re
import sqlite3
from pathlib import Path
from import_registries import add, observe

URL="https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F867D42D499F2FFB86E2321E7A4AF2AD8AD92F671EEA28FA27DEB32DFB4609513"

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="tr":self.row=[]
        elif tag=="td" and self.row is not None:self.cell=[]
        elif tag=="br" and self.cell is not None:self.cell.append(" ")
    def handle_data(self,s):
        if self.cell is not None:self.cell.append(s)
    def handle_endtag(self,tag):
        if tag=="td" and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()));self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row);self.row=None;self.cell=None

def parse(p):
    parser=Parser();parser.feed(p.read_text(encoding="utf-8-sig"))
    headers=[r[0] for r in parser.rows if len(r)==1 and "THECB Degree Program Inventory" in r[0]]
    if len(headers)!=1:raise ValueError("Not an identifiable THECB per-school degree report")
    cip_regex=r"\d{2}\.\d{4}\.\d{2}"
    report=[r for r in parser.rows if (len(r)==7 and re.fullmatch(cip_regex,r[1])) or (len(r)==9 and re.fullmatch(cip_regex,r[0]))]
    if not report:raise ValueError("No recognized degree rows")
    results=[]
    for i,row in enumerate(report,1):
        if len(row)==7: title,cip=row[:2];levels,cells,base_date="ABMDP",row[2:],None
        else: cip,title,base_date=row[:3];levels,cells="AC OETB".replace(" ",""),row[3:]
        for level,cell in zip(levels,cells):
            if not cell:continue
            date_parts=re.findall(r"Start date:\s*([0-9/]+)",cell)
            if base_date:date_parts.insert(0,base_date)
            award_text=re.split(r"Start date:",cell,maxsplit=1)[0].strip()
            for j,piece in enumerate(award_text.split(","),1):
                m=re.fullmatch(r"\s*([A-Z][A-Z0-9.\- ]*?)(?:\s*\(\s*([0-9]+(?:\.[0-9]+)?)\s+SCH\s*\))?\s*",piece)
                if not m:raise ValueError(f"Unrecognized award cell: {title}, {cell}")
                cred,hours=m.groups()
                # Unknown hours stay NULL. Dates in a cell are not inferred per award.
                results.append((i,level,j,title,cip,cred.strip(),float(hours) if hours else None,"; ".join(date_parts) or None))
    return headers[0],len(report),results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path);p.add_argument("--institution",required=True);p.add_argument("--file",required=True,type=Path)
    a=p.parse_args();header,count,records=parse(a.file)
    with sqlite3.connect(a.db) as db:
        db.execute("PRAGMA foreign_keys=ON");name=db.execute("SELECT name FROM institutions WHERE id=?",(a.institution,)).fetchone()
        if not name or name[0].casefold() not in header.casefold():raise ValueError("Institution identity does not match report heading")
        digest=hashlib.sha256(a.file.read_bytes()).hexdigest();sid="thecb-min-"+a.institution+"-"+digest[:12]
        if db.execute("SELECT 1 FROM minimum_credit_snapshots WHERE id=?",(sid,)).fetchone():
            print("Already loaded",sid);return
        # Each school has a distinct report; the shared form source URL is registered once.
        existing=db.execute("SELECT id FROM sources WHERE id='thecb_min_credit_reports'").fetchone()
        obs=observe(db,"thecb_min_credit_reports","THECB institution-specific degree program inventory","THECB",URL,a.file,
                    "Official report heading: "+header+". Report lists minimum SCH, not student-specific degree or concentration requirements.")
        add(db,"minimum_credit_snapshots",id=sid,institution_id=a.institution,source_observation_id=obs,source_sha256=digest,source_row_count=count,award_row_count=len(records))
        for i,level,num,name,cip,cred,hours,dates in records:
            add(db,"minimum_credit_records",snapshot_id=sid,source_row=i,level_code=level,award_ordinal=num,institution_id=a.institution,
                source_program_name=name,cip_code=cip,credential=cred,minimum_credit_hours=hours,reported_start_date_text=dates)
    print(header,"rows",count,"degree awards",len(records))
if __name__=="__main__":main()
