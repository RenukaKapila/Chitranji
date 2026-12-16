#!/usr/bin/env python3
"""Import the official THECB report-selector queue, without treating out-of-state labels as campuses."""
import argparse,json,sqlite3
from pathlib import Path
from import_registries import observe,identities,norm,add
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,required=True);p.add_argument('--index',type=Path,required=True)
a=p.parse_args();payload=json.loads(a.index.read_text())
with sqlite3.connect(a.db) as db:
    db.execute("PRAGMA foreign_keys=ON")
    obs=observe(db,"thecb_min_credit_reports","THECB institution-specific degree program inventory","THECB",payload["source"],a.index,
                "Visible report form sector and institution options. Authorized provider options include out-of-state institutions and require location review.")
    aliases=identities(db)
    for ident,name in db.execute("SELECT institution_id,source_name FROM inventory_institutions WHERE institution_id IS NOT NULL"):
        aliases[norm(name)].add(ident)
    for item in payload["sectors"]:
        sector=item["sector"]
        for row in item["schools"]:
            ids=aliases.get(norm(row["name"]),set())
            ident=next(iter(ids)) if len(ids)==1 else None
            db.execute("INSERT OR IGNORE INTO report_selector_index VALUES(?,?,?,?,?,?)",(obs,sector,row["id"],row["name"],ident,"exact_name_or_alias" if ident else "location_review"))
    print("Report options:",db.execute("SELECT COUNT(*) FROM report_selector_index").fetchone()[0])
