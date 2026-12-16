#!/usr/bin/env python3
"""Parse the actual THECB Program Search HTML/Excel report and append a versioned inventory snapshot.
This does not generate curriculum requirements, course mappings, minimum hours or eligibility claims.
"""
import argparse, collections, csv, gzip, hashlib, json, re, sqlite3
from pathlib import Path
from html import unescape
from html.parser import HTMLParser
from build import slug, j
BASE=Path(__file__).resolve().parent
SRC='thecb_program_search'; URL='https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F2243730B6B900D429067AEC3EA1268BC'
DATE='2026-12-16'; DEFAULT=BASE/'sources/thecb_program_inventory_2026-12-16.html.gz'
SCOPE=['Community Colleges','State Colleges','Technical Colleges','Public Universities','Health Related Institutions','Independent Colleges and Universities of Texas (ICUT)']
AWARDS={'A':'Associate','B':'Bachelor','M':'Master','D':'Doctorate','P':'Professional','C':'Certificate','E':'Enhanced Skills Certificate','O':'Occupational Skills Achievement','T':'Advanced Technical Certificate'}

class ReportParser(HTMLParser):
    """Collect rows from the five actual program tables and numbered footnote table."""
    def __init__(self):super().__init__(convert_charrefs=True);self.stack=[];self.tables=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='table': self.stack.append({'kind':'program' if 'w3-table-all' in attrs.get('class','').split() else 'other','rows':[],'row':None,'cell':None,'footnote':False})
        if not self.stack:return
        t=self.stack[-1]
        if tag=='tr':t['row']=[]
        elif tag in ('td','th') and t['row'] is not None:t['cell']=[]
        elif tag=='a' and str(attrs.get('id','')).startswith('Ft'):t['footnote']=True
        elif tag=='br' and t['cell'] is not None:t['cell'].append(' ')
    def handle_endtag(self,tag):
        if not self.stack:return
        t=self.stack[-1]
        if tag in ('td','th') and t['cell'] is not None:t['row'].append(' '.join(''.join(t['cell']).split()));t['cell']=None
        elif tag=='tr' and t['row'] is not None:t['rows'].append(t['row']);t['row']=None
        elif tag=='table':self.tables.append(self.stack.pop())
    def handle_data(self,data):
        if self.stack and self.stack[-1]['cell'] is not None:self.stack[-1]['cell'].append(data)

def parse(content):
    parser=ReportParser();parser.feed(content.decode('utf-8-sig'));rows=[];footnotes={}
    for t in parser.tables:
        rr=t['rows']
        if t['kind']=='program':
            assert len(rr)>2 and rr[1][:3]==['Institution','Program Name','CIP Code'],rr[:2]
            sector=rr[0][0]
            for r in rr[2:]:
                if len(r)<4:raise ValueError(f'Unexpected row: {r}')
                name,title,cip,*cells=r
                if not re.fullmatch(r'\d{2}\.\d{4}\.\d{2}',cip):raise ValueError(f'Unexpected CIP {cip}')
                aw={}
                for cell in cells:
                    if not cell:continue
                    codes=re.findall(r'\b[A-Z]\b',cell)
                    if not codes or any(x not in AWARDS for x in codes):raise ValueError(f'Unexpected award {cell}')
                    nums=[int(x) for x in re.findall(r'\d+',cell)]
                    for a in codes:aw.setdefault(a,set()).update(nums)
                rows.append((sector,name,title,cip,cells,{k:sorted(v) for k,v in aw.items()}))
        elif t['footnote']:
            for r in rr:
                if len(r)>=2 and r[0].isdigit():footnotes[int(r[0])]=r[1]
    if not rows:raise ValueError('No program rows found')
    return rows,footnotes

# Exact aliases reconcile common source labels, not fuzzy course/program matches.
ALIASES={
 'Alamo Community College - Northeast Lakeview College':'Alamo District-Northeast Lakeview College',
 'Alamo Community College - Northwest Vista College':'Alamo District-Northwest Vista College',
 'Alamo Community College - Palo Alto College':'Alamo District-Palo Alto College',
 'Alamo Community College - San Antonio College':'Alamo District-San Antonio College',
 "Alamo Community College - St. Philip's College":"Alamo District-St. Philip's College",
 'College of the Mainland Community College District':'College of the Mainland Community College',
 'Howard College':'Howard College District','Lamar State College-Orange':'Lamar State College Orange','Lamar State College-Port Arthur':'Lamar State College Port Arthur',
 'Lone Star College System District':'Lone Star College System','San Jacinto Community College':'San Jacinto College District',
 'Texas A&M Health Science Center':'Texas A&M University Health Science Center','Texas Tech University Health Sciences Center - El Paso':'Texas Tech University Health Sciences Center El Paso',
 'Baylor College of Medicine':'Baylor College of Medicine-Medical School'}
SPECIAL_CATEGORIES={'Amberton University':'private_independent','Sul Ross State University Rio Grande College':'public_university'}
SECTOR_CATEGORY={'Community Colleges':'public_community','State Colleges':'public_state','Technical Colleges':'public_technical','Health-Related Institutions':'public_health'}
PARENTS={'Howard County Junior College District–SouthWest College for the Deaf':'Howard College District','SHSU Polytechnic College':'Sam Houston State University','Sul Ross State University Rio Grande College':'Sul Ross State University','Sam Houston State University College of Osteopathic Medicine':'Sam Houston State University','The University of Texas Rio Grande Valley - Medical School':'The University of Texas Rio Grande Valley','The University of Texas at Austin Dell Medical School':'The University of Texas at Austin','University of Houston College of Medicine':'University of Houston'}

def load(dbpath,source=DEFAULT,date=DATE,output_dir=BASE/"data"):
    raw=gzip.decompress(source.read_bytes()) if source.suffix=='.gz' else source.read_bytes(); digest=hashlib.sha256(raw).hexdigest(); snap='thecb-programs-'+date+'-'+digest[:12];rows,notes=parse(raw)
    db=sqlite3.connect(dbpath);db.execute('PRAGMA foreign_keys=ON');db.executescript((BASE/'inventory_schema.sql').read_text())
    if db.execute('SELECT 1 FROM inventory_snapshots WHERE sha256=?',(digest,)).fetchone():print('Snapshot already loaded',snap);db.close();return
    def add(table,**vals):return db.execute(f'INSERT INTO {table} ({",".join(vals)}) VALUES ({",".join("?" for _ in vals)})',tuple(vals.values()))
    with db:
        db.execute('INSERT OR IGNORE INTO sources(id,publisher,title,url,source_type,review_interval_days) VALUES(?,?,?,?,?,?)',(SRC,'Texas Higher Education Coordinating Board','Program Search statewide export',URL,'directory',60))
        obs=add('source_observations',source_id=SRC,observed_on=date,content_sha256=digest,observation_kind='local_snapshot',review_status='approved',notes='Direct export from official Program Search; all degree levels and all institutions within six selected public and ICUT sectors. Validated rows, not curriculum plans or program active-status certification.').lastrowid
        add('inventory_snapshots',id=snap,source_observation_id=obs,scope_json=j({'categories':SCOPE,'degree_level':'ANY','institution':'ALL','CIP':'ANY','program_name':'ANY','excluded':['For Profit Colleges & Universities Authorized by Certificate','Other Institutions Authorized by Certificate']}),retrieved_date=date,sha256=digest,listing_row_count=len(rows),notes='Source group headings combine public and independent universities. Duplicate rows, footnotes and blank award cells retained. No hours in statewide search export.')
        byname={name:i for i,name in db.execute('SELECT id,name FROM institutions')}
        # Resolve an official source identity once per label; retain exact source label separately.
        imap={}
        for sector,name,*_ in rows:
            if name in imap:continue
            prior=db.execute('SELECT id FROM inventory_institutions WHERE source_name=?',(name,)).fetchone()
            if prior: imap[name]=prior[0]; continue
            norm=re.sub(r'\s*\((?:ACCD|DCCCD|HCC|HCJCD|TSUS|LSCS|SJCC|TCCD|TSTC)\)$','',name)
            if name in byname:canonical=name; method='exact'
            elif norm in byname:canonical=norm;method='normalized'
            elif norm in ALIASES and ALIASES[norm] in byname:canonical=ALIASES[norm];method='reviewed_alias'
            else:
                canonical=norm;method='new_source_identity';cat=SPECIAL_CATEGORIES.get(norm,SECTOR_CATEGORY.get(sector))
                if not cat:raise ValueError(f'Unclassified sector institution: {sector}, {norm}')
                ident='state-'+slug(norm)
                add('institutions',id=ident,name=canonical,category=cat,roster_source_id=SRC,roster_report_year=int(date[:4]),status='directory_only')
                byname[canonical]=ident
                for domain in ['directory','programs','courses','grading','transfer','offerings']:
                    add('coverage',institution_id=ident,domain=domain,state='directory_verified' if domain=='directory' else 'starter' if domain=='programs' else 'not_loaded',notes='Official program-search source identity; course-level degree requirements not verified.')
            ident=byname[canonical]; parent=PARENTS.get(norm) or ('Lone Star College System' if norm.startswith('Lone Star College - ') else None)
            inv_id='thecb-'+slug(name); imap[name]=inv_id
            add('inventory_institutions',id=inv_id,source_name=name,sector=sector,institution_id=ident,parent_institution_id=byname.get(parent),match_method=method)
            if name!=canonical:db.execute('INSERT OR IGNORE INTO institution_aliases(institution_id,alias) VALUES(?,?)',(ident,name))
            db.execute("UPDATE coverage SET state='starter',notes='THECB statewide program listing imported; complete catalog plans not loaded.' WHERE institution_id=? AND domain='programs' AND state='not_loaded'",(ident,))
        for num, (sector,name,title,cip,cells,aw) in enumerate(rows,1):
            listing=snap+'-'+str(num);add('inventory_program_listings',id=listing,snapshot_id=snap,inventory_institution_id=imap[name],source_row=num,program_name=title,cip_code=cip,award_cells_json=j(cells))
            for a,nums in aw.items():add('inventory_awards',listing_id=listing,award_code=a,footnote_numbers_json=j(nums))
        for n,v in notes.items():add('inventory_footnotes',snapshot_id=snap,number=n,note=v)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert db.execute('SELECT count(*) FROM inventory_program_listings WHERE snapshot_id=?',(snap,)).fetchone()[0]==len(rows)
    counts=collections.Counter(x[0] for x in rows); awards=collections.Counter(a for x in rows for a in x[-1]);unique={(x[1],x[2],x[3],a) for x in rows for a in x[-1]}
    info={'snapshot_id':snap,'source_sha256':digest,'listing_rows':len(rows),'unique_institution_name_cip_pairs':len({(r[1],r[2],r[3]) for r in rows}),'program_award_rows':sum(awards.values()),'distinct_institution_program_cip_award_combinations':len(unique),'institution_labels':len({r[1] for r in rows}),'database_institutions':db.execute('SELECT COUNT(*) FROM institutions').fetchone()[0],'footnotes':len(notes),'no_award_rows':sum(not r[-1] for r in rows),'by_sector':dict(counts),'by_award':dict(awards),'minimum_hours_available_in_export':False}
    output_dir.mkdir(parents=True,exist_ok=True)
    (output_dir/'inventory_summary.json').write_text(json.dumps(info,indent=2)+'\n')
    # Plain factual inventory dataset, compressed for repository storage, retaining raw footnotes & flags separately.
    with (output_dir/'program_inventory.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['snapshot_id','source_row','sector','institution_label','program_name','cip_code','award_codes','award_cells','footnote_numbers_by_award'])
        for idx,(sector,name,title,cip,cells,aw) in enumerate(rows,1):w.writerow([snap,idx,sector,name,title,cip,','.join(sorted(aw)),j(cells),j(aw)])
    print(json.dumps(info,indent=2));db.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=BASE/'texas_academic.sqlite');p.add_argument('--source',type=Path,default=DEFAULT);p.add_argument('--date',default=DATE);p.add_argument('--output-dir',type=Path,default=BASE/'data');a=p.parse_args();load(a.db,a.source,a.date,a.output_dir)
