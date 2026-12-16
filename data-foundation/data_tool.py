#!/usr/bin/env python3
"""Local data administration and a JSON interface to the seed database. No external dependencies."""
import argparse, datetime, hashlib, json, sqlite3
from pathlib import Path
BASE=Path(__file__).resolve().parent

def rows(db, sql, params=()): return [dict(r) for r in db.execute(sql,params)]
def connect(path):
    d=sqlite3.connect(path);d.row_factory=sqlite3.Row;d.execute('PRAGMA foreign_keys=ON');return d

def directory(db,query=''):
    pattern='%'+query+'%'
    return rows(db,'''SELECT DISTINCT d.* FROM institution_directory d LEFT JOIN institution_aliases a ON a.institution_id=d.id
     WHERE d.name LIKE ? OR a.alias LIKE ? ORDER BY d.name''',(pattern,pattern))

def institution(db,inst):
    info=rows(db,'SELECT * FROM institutions WHERE id=?',(inst,))
    if not info:raise ValueError('Institution ID not found')
    return {'institution':info[0],'coverage':rows(db,'SELECT domain,state,notes FROM coverage WHERE institution_id=? ORDER BY domain',(inst,)),
    'programs':rows(db,'''SELECT p.id,p.title,p.concentration,p.credential,v.id version_id,c.label catalog_year,v.total_credits,v.coverage,v.notes FROM programs p
    JOIN latest_program_versions v ON v.program_id=p.id JOIN catalog_editions c ON c.id=v.catalog_id WHERE p.institution_id=? ORDER BY p.title,c.start_year DESC''',(inst,)),
    'grading':rows(db,'SELECT * FROM grading_policy_versions WHERE institution_id=?',(inst,)),
    'policies':rows(db,'SELECT * FROM policy_versions WHERE institution_id=?',(inst,)),
    'inventory_award_or_unclassified_count':db.execute('SELECT COUNT(*) FROM inventory_search WHERE institution_id=? AND snapshot_id=(SELECT id FROM inventory_snapshots ORDER BY retrieved_date DESC,id DESC LIMIT 1)',(inst,)).fetchone()[0],
    'inventory_note':'Count includes award-level rows; list does not establish catalog requirements or graduation eligibility.'}

def program(db,v):
    info=rows(db,'''SELECT p.title,p.credential,p.concentration,p.institution_id,c.label catalog_year,v.*,s.url source_url,o.observed_on reviewed_on
     FROM program_versions v JOIN programs p ON p.id=v.program_id JOIN catalog_editions c ON c.id=v.catalog_id JOIN source_observations o ON o.id=v.source_observation_id JOIN sources s ON s.id=o.source_id WHERE v.id=?''',(v,))
    if not info:raise ValueError('Program version ID not found')
    result=info[0];groups=rows(db,'''SELECT g.*,s.url source_url,o.observed_on reviewed_on FROM requirement_groups g JOIN source_observations o ON o.id=g.source_observation_id JOIN sources s ON s.id=o.source_id WHERE program_version_id=? ORDER BY sort_order,id''',(v,))
    for g in groups:
        g['courses']=rows(db,'''SELECT c.code,cv.title,cv.min_credits,cv.max_credits,rc.min_grade,rc.required_credits FROM requirement_courses rc JOIN courses c ON c.id=rc.course_id
          LEFT JOIN course_versions cv ON cv.course_id=c.id AND cv.catalog_id=? AND cv.revision=(SELECT MAX(revision) FROM course_versions WHERE course_id=c.id AND catalog_id=?) WHERE rc.group_id=? ORDER BY c.code''',(result['catalog_id'],result['catalog_id'],g['id']))
        g['constraints']=json.loads(g.pop('constraints_json') or '{}')
    result['requirement_groups']=groups
    result['warning']='Planning outline only. Not an official degree audit. Unloaded prerequisites, residency, availability and other requirements may change graduation eligibility.'
    return result

def stage_snapshot(db,source_id,file,dbpath):
    src=db.execute('SELECT * FROM sources WHERE id=?',(source_id,)).fetchone()
    if not src:raise ValueError('Unknown source ID')
    payload=file.read_bytes(); digest=hashlib.sha256(payload).hexdigest()
    known=db.execute('SELECT id,review_status FROM source_observations WHERE source_id=? AND content_sha256=? ORDER BY id DESC LIMIT 1',(source_id,digest)).fetchone()
    if known:return {'changed':False,'known_observation':dict(known),'sha256':digest}
    archive=dbpath.parent/'snapshots'/source_id;archive.mkdir(parents=True,exist_ok=True); (archive/(digest+'.bin')).write_bytes(payload)
    now=datetime.date.today().isoformat()
    with db:
        oid=db.execute('INSERT INTO source_observations(source_id,observed_on,content_sha256,observation_kind,review_status,notes) VALUES(?,?,?,?,?,?)',(source_id,now,digest,'local_snapshot','pending_review','Local source snapshot; requires manual comparison and approval. No catalog records modified.')).lastrowid
    return {'changed':True,'observation_id':oid,'status':'pending_review','sha256':digest}

def inventory_search(db,query='',institution_id=None,award=None,limit=100):
    if limit<1 or limit>2000:raise ValueError('Limit must be between 1 and 2000')
    q="%"+query+"%"
    return rows(db,"""SELECT DISTINCT institution_name,institution_id,sector,program_name,cip_code,award_code,minimum_credit_hours,footnote_numbers_json
    FROM inventory_search WHERE snapshot_id=(SELECT id FROM inventory_snapshots ORDER BY retrieved_date DESC,id DESC LIMIT 1)
    AND (program_name LIKE ? OR cip_code LIKE ?) AND (? IS NULL OR institution_id=?) AND (? IS NULL OR award_code=?)
    ORDER BY institution_name,program_name,cip_code,award_code LIMIT ?""",(q,q,institution_id,institution_id,award,award,limit))

def status(db):
    return {'institutions':rows(db,'SELECT category,COUNT(*) count FROM institutions GROUP BY category'),
        'counts':{t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('institutions','programs','program_versions','courses','requirement_groups','grading_policy_versions','grade_values','policy_versions','prerequisite_rules','transfer_equivalencies','course_offerings','inventory_snapshots','inventory_institutions','inventory_program_listings','inventory_awards','inventory_footnotes')},
        'sources':rows(db,'SELECT * FROM source_review_queue ORDER BY id')}

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=BASE/'texas_academic.sqlite');sp=p.add_subparsers(dest='command',required=True)
    a=sp.add_parser('search'); a.add_argument('query',nargs='?',default='')
    a=sp.add_parser('search-program'); a.add_argument('query',nargs='?',default=''); a.add_argument('--institution'); a.add_argument('--award',choices=list('ABMDPCEOT')); a.add_argument('--limit',type=int,default=100)
    a=sp.add_parser('institution'); a.add_argument('id')
    a=sp.add_parser('program'); a.add_argument('version_id')
    sp.add_parser('status')
    a=sp.add_parser('stage-source');a.add_argument('source_id');a.add_argument('file',type=Path)
    sp.add_parser('export-json')
    args=p.parse_args()
    if not args.db.exists():p.error('Database not found. Run build.py first.')
    try:
        with connect(args.db) as db:
            if args.command=='search':r=directory(db,args.query)
            elif args.command=='search-program':r=inventory_search(db,args.query,args.institution,args.award,args.limit)
            elif args.command=='institution':r=institution(db,args.id)
            elif args.command=='program':r=program(db,args.version_id)
            elif args.command=='status':r=status(db)
            elif args.command=='stage-source':r=stage_snapshot(db,args.source_id,args.file,args.db)
            else:
                r={'schema_version':2,'directory':directory(db),'inventory_summary':status(db)['counts'],'catalogs':[institution(db,i) for i in ('uta','tccd')],
                'programs':[program(db,x['id']) for x in rows(db,'SELECT id FROM latest_program_versions ORDER BY id')],
                'sources':rows(db,'SELECT * FROM sources ORDER BY id'),'observations':rows(db,'SELECT * FROM source_observations ORDER BY id'),
                'prerequisite_rules':rows(db,'SELECT * FROM prerequisite_rules ORDER BY id'),'grade_values':rows(db,'SELECT * FROM grade_values ORDER BY policy_id,symbol'),
                'state_policies':rows(db,"SELECT * FROM policy_versions WHERE scope='state'")}
            print(json.dumps(r,ensure_ascii=False,indent=2))
    except (ValueError,sqlite3.Error,OSError) as e:p.error(str(e))

if __name__=='__main__':main()
