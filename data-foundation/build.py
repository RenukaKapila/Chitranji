#!/usr/bin/env python3
"""Rebuild reproducible seed database; refuses to overwrite an existing DB unless --force."""
import argparse, csv, json, re, sqlite3, unicodedata
from pathlib import Path
BASE=Path(__file__).resolve().parent
STAMP='2026-12-16'
REPORT='https://reportcenter.highered.texas.gov/reports/legislative/report-on-student-financial-aid-in-texas-higher-education-fiscal-year-2025/'
SOURCES = [
 ('thecb_fy25_roster','Texas Higher Education Coordinating Board','FY2025 financial aid report, Appendix B (PDF pages 52–53)',REPORT,'directory',180),
 ('thecb_core','Texas Higher Education Coordinating Board','Texas Core Curriculum','https://www.highered.texas.gov/new-program-development/texas-core-curriculum/','state_guidance',90),
 ('thecb_transfer','Texas Higher Education Coordinating Board','Transfer disputes and core / Field of Study transfer','https://www.highered.texas.gov/transfer-dispute/','state_guidance',90),
 ('thecb_tccns','Texas Higher Education Coordinating Board','Biennial transfer report, December 2026','https://reportcenter.highered.texas.gov/reports/legislative/transfer-reportbiennial-report-on-student-transfer-trends-and-policies-in-texas-dec-2026/','state_guidance',180),
 ('uta_ds_math','UT Arlington','2026–2027 BS Data Science (Mathematics)','https://catalog.uta.edu/science/data/undergraduate/ds-math-bs/','catalog',90),
 ('uta_math_ds','UT Arlington','BS Mathematics (Data Science), current catalog','https://catalog.uta.edu/science/math/undergraduate/math-data-science-bs/','catalog',90),
 ('uta_grades','UT Arlington','Grades and grading policies','https://catalog.uta.edu/academicregulations/grades/','policy',90),
 ('uta_transfer','UT Arlington','Undergraduate transfer credit','https://www.uta.edu/administration/registrar/students/transfer/undergraduate','transfer',90),
 ('uta_data_courses','UT Arlington','Data Science course descriptions, current catalog','https://catalog.uta.edu/science/data/','course_catalog',90),
 ('tccd_aa','Tarrant County College','Associate of Arts, 2026–2027','https://www.tccd.edu/academics/courses-and-programs/programs-a-z/credit/aa-arts-and-humanities/','catalog',90),
 ('tccd_core','Tarrant County College','Core curriculum','https://catalog.tccd.edu/pages/So3F9np3e1e7tZiaBf50','catalog',90),
]

def slug(x):
    return re.sub(r'[^a-z0-9]+','-',unicodedata.normalize('NFKD',x).encode('ascii','ignore').decode().lower()).strip('-')
def j(x): return json.dumps(x, ensure_ascii=False, sort_keys=True)

def build(out):
    db=sqlite3.connect(out); db.execute('PRAGMA foreign_keys=ON'); db.executescript((BASE/'schema.sql').read_text())
    def add(table, **kw):
        return db.execute(f"INSERT INTO {table} ({','.join(kw)}) VALUES ({','.join('?' for _ in kw)})",tuple(kw.values()))
    obs={}
    for sid,pub,title,url,typ,days in SOURCES:
        add('sources',id=sid,publisher=pub,title=title,url=url,source_type=typ,review_interval_days=days)
        obs[sid]=add('source_observations',source_id=sid,observed_on=STAMP,observation_kind='retrieved_excerpt',review_status='reviewed_excerpt',notes='Official source content retrieved through web research; full raw page not archived.').lastrowid
    uta='uta'; tcc='tccd'
    ids={'The University of Texas at Arlington':uta,'Tarrant County College District':tcc}
    category=None
    for ln in (BASE/'roster.txt').read_text().splitlines():
        if not ln.strip():continue
        if ln.startswith('['):category=ln[1:-1]; continue
        ident=ids.get(ln,slug(ln))
        add('institutions',id=ident,name=ln,category=category,roster_source_id='thecb_fy25_roster',roster_report_year=2025,status='starter_catalog' if ident in (uta,tcc) else 'directory_only',official_website={'uta':'https://www.uta.edu','tccd':'https://www.tccd.edu'}.get(ident))
        for domain in ['directory','programs','courses','grading','transfer','offerings']:
            state='directory_verified' if domain=='directory' else 'starter' if (ident==uta and domain in ['programs','courses','grading','transfer']) or (ident==tcc and domain=='programs') else 'not_loaded'
            notes='Identity from FY2025 report; not a live registry.' if domain=='directory' else 'Partial, source-backed starter data; not a complete audit.' if state=='starter' else 'No automated conclusions; manually verify.'
            add('coverage',institution_id=ident,domain=domain,state=state,notes=notes)
    for inst,aliases in {uta:['UTA','UT Arlington','University of Texas at Arlington'],tcc:['TCC','Tarrant County College'], 'east-texas-a-m-university':['Texas A&M University-Commerce','TAMUC'],'texas-a-m-university-victoria':['University of Houston-Victoria'], 'houston-city-college':['Houston Community College','HCC'],'southwest-texas-college':['Southwest Texas Junior College'],'the-university-of-texas-at-austin':['UT Austin'], 'the-university-of-texas-at-dallas':['UTD','UT Dallas'],'university-of-north-texas':['UNT'],'southern-methodist-university':['SMU'],'texas-christian-university':['TCU']}.items():
        for alias in aliases:add('institution_aliases',institution_id=inst,alias=alias)
    cat='uta-2026-2027'; tcat='tccd-2026-2027'
    for cid,inst,source in [(cat,uta,'uta_ds_math'),(tcat,tcc,'tccd_aa')]:
        add('catalog_editions',id=cid,institution_id=inst,label='2026–2027',start_year=2026,end_year=2027,source_id=source)
    def program(pid, inst,title,credential,concentration,credits,cid,sid,coverage,notes):
        add('programs',id=pid,institution_id=inst,credential=credential,title=title,concentration=concentration)
        vid=pid+'-2026-r1'; add('program_versions',id=vid,program_id=pid,catalog_id=cid,total_credits=credits,coverage=coverage,source_observation_id=obs[sid],notes=notes)
        return vid
    ds=program('uta-bs-data-science-math',uta,'Data Science','BS','Mathematics',120,cat,'uta_ds_math','curriculum_outline','Catalog degree outline; institution-wide graduation/residency rules, full core alternatives, minimum course grades, and offerings have not been validated.')
    md=program('uta-bs-math-data-science',uta,'Mathematics','BS','Data Science',120,cat,'uta_math_ds','curriculum_outline','Current catalog curriculum; separate from the Data Science BS. Full degree audit, residency, historical editions and scheduling not validated.')
    aa=program('tccd-aa',tcc,'Associate of Arts','AA','',60,tcat,'tccd_aa','credit_total_only','Official total credit hours verified. Individual course lists and degree-specific rules still need review.')
    # Course identities and titles: factual metadata from program tables, with explicitly known hours only.
    math = {'1426':('Calculus I',4),'2425':('Calculus II',4),'2326':('Calculus III',3),'3300':('Introduction to Proofs',3),'3302':('Multivariate Statistical Methods',3),'3313':('Introduction to Probability',3),'3314':('Discrete Mathematics',3),'3316':('Statistical Inference',3),'3318':('Differential Equations',3),'3321':('Abstract Algebra I',3),'3330':('Introduction to Linear Algebra and Vector Spaces',3),'3335':('Analysis I',3),'3345':('Numerical Analysis and Computer Applications',3),'4311':('Stochastic Models and Simulation',3),'4313':('Mathematical Statistics',3),'4314':('Advanced Discrete Mathematics',3),'4381':('Mathematics Research',3),'4321':('Abstract Algebra II',3),'4330':('Advanced Linear Algebra',3),'4334':('Advanced Multivariable Calculus',3),'4335':('Analysis II',3)}
    data = {'3401':('Python for Data Science 1',4),'3402':('Python for Data Science 2',4),'3421':('Data Mining, Management, and Curation',4),'3441':('Statistical Methods for Data Science 1',4),'3442':('Statistical Methods for Data Science 2',4),'3461':('Machine Learning',4),'4380':('Data Problems',3),'4381':('Data Capstone Project 1',3),'4382':('Data Capstone Project 2',3)}
    other={'ENGL 1301':('Rhetoric and Composition I',3),'UNIV 1131':('Student Success',1),'UNIV-SC 1101':('Career Preparation and Student Success',1),'UNIV 1101':('Career Preparation and Student Success',1),'BIOL 1441':('Biology I for Science Majors: Cell and Molecular Biology',None),'BIOL 1442':('Biology II for Science Majors: Ecology and Evolution',None),'CHEM 1441':('General Chemistry I',None),'CHEM 1442':('General Chemistry II',None),'PHYS 1443':('General Technical Physics I',None),'PHYS 1444':('General Technical Physics II',None),'GEOL 1301':('Earth Systems',None),'GEOL 1302':('Earth History',None)}
    def course(code,title,hours,source):
        ident='uta-'+slug(code);add('courses',id=ident,institution_id=uta,code=code)
        add('course_versions',id=ident+'-2026-r1',course_id=ident,catalog_id=cat,title=title,min_credits=hours,max_credits=hours,source_observation_id=obs[source]);return ident
    common=['1426','2425','2326','3300','3302','3313','3318','3321','3330','3335','3345']
    for num,(title,hours) in math.items():course('MATH '+num,title,hours,'uta_ds_math' if num in common else 'uta_math_ds')
    for num,(title,hours) in data.items():course('DATA '+num,title,hours,'uta_ds_math')
    for code,(title,hours) in other.items():course(code,title,hours,'uta_math_ds' if code=='UNIV 1101' else 'uta_ds_math')
    def grp(vid,key,label,kind,hours,source,parent=None,count=None,opts=None,notes='',order=0,codes=()):
        ident=vid+'-'+key
        add('requirement_groups',id=ident,program_version_id=vid,parent_group_id=parent,label=label,kind=kind,required_credits=hours,required_count=count,additive=int(parent is None),sort_order=order,constraints_json=j(opts) if opts else None,source_observation_id=obs[source],notes=notes)
        for code in codes:add('requirement_courses',group_id=ident,course_id='uta-'+slug(code))
        return ident
    def core(vid,source,extra_calculus):
        root=grp(vid,'core','Texas general education core','core',42,source,order=1,notes='Specific required courses below constrain these 42 hours. Remaining core categories and approved options must be confirmed.')
        grp(vid,'core-comm','Required composition','course',None,source,root,codes=['ENGL 1301'])
        if vid==ds:grp(vid,'core-comm-other','Additional approved communication course','manual',None,source,root)
        grp(vid,'core-math','Required mathematics','course',None,source,root,codes=['MATH 1426'])
        if extra_calculus:grp(vid,'core-fcao','Required core component option','course',None,source,root,codes=['MATH 2425'])
        seq=grp(vid,'core-science','Required science sequence: choose one','choose_count',None,source,root,count=1,notes='Choose one complete pair; do not mix pairs.')
        for subj,nums in [('BIOL',['1441','1442']),('CHEM',['1441','1442']),('PHYS',['1443','1444']),('GEOL',['1301','1302'])]:grp(vid,'seq-'+subj.lower(),subj+' sequence','sequence',None,source,seq,codes=[subj+' '+n for n in nums])
    def reqcourses(vid,key,label,hours,source,codes,order):
        return grp(vid,key,label,'all',hours,source,codes=codes,order=order)
    src='uta_ds_math';core(ds,src,False)
    grp(ds,'success','Student success course','choose_count',1,src,count=1,codes=['UNIV 1131','UNIV-SC 1101'],order=2)
    grp(ds,'core-extra','Additional hours required in core','manual',1,src,order=3)
    reqcourses(ds,'calc2','Calculus II',4,src,['MATH 2425'],4)
    reqcourses(ds,'data','Data science specialization',33,src,['DATA '+n for n in data],5)
    reqcourses(ds,'mathematics','Mathematics specialization',27,src,['MATH '+n for n in common[2:]],6)
    grp(ds,'electives','Additional MATH or DATA electives','elective',12,src,opts={'department':['MATH','DATA'],'min_course_number_as_printed':2000,'needs_advisor_verification':True},notes='Catalog describes additional upper-level MATH or DATA 2000-level or above to reach 120 hours. Confirm eligible courses.',order=7)
    src='uta_math_ds';core(md,src,True)
    grp(md,'core-extra','Extra calculus core hours','manual',2,src,order=2)
    grp(md,'success','Student success course','choose_count',1,src,count=1,codes=['UNIV 1131','UNIV 1101'],order=3)
    grp(md,'more-science','Two additional approved science courses','choose_count',6,src,count=2,opts={'exclude_previously_taken':True},notes='Approved core life and physical science options; verify credit allocation.',order=4)
    reqcourses(md,'math','Required mathematics',36,src,['MATH '+n for n in ['2326','3300','3302','3313','3314','3316','3318','3321','3330','3335','3345','4311']],5)
    grp(md,'select-math-1','Choose one mathematics course','choose_count',3,src,count=1,codes=['MATH 4313','MATH 4314','MATH 4381'],order=6)
    grp(md,'math-elective','Additional mathematics elective','elective',3,src,opts={'department':['MATH'],'minimum_course_number':3301,'exclude_teacher_capstone':True},order=7)
    grp(md,'select-math-2','Choose one advanced mathematics course','choose_count',3,src,count=1,codes=['MATH 4321','MATH 4330','MATH 4334','MATH 4335'],order=8)
    reqcourses(md,'data','Data science specialization',24,src,['DATA '+n for n in list(data)[:6]],9)
    grp(aa,'total','Total degree hours; specific requirement checklist not loaded','manual',60,'tccd_aa',notes='Credit total only; do not treat as a complete degree audit.')
    # Current catalog course prerequisites verified where available; others deliberately missing.
    def C(code,concurrent=False):return {'course':code,'allow_concurrent':concurrent}
    consent={'manual_condition':'instructor consent'}
    for code,expr in {
        'DATA 3401':C('MATH 1426',True),
        'DATA 3402':{'any':[C('DATA 3401'),consent]},
        'DATA 3421':{'any':[C('DATA 3402',True),consent]},
        'DATA 3441':{'any':[C('DATA 3401'),consent]},
        'DATA 3442':C('DATA 3441'),
        'DATA 3461':{'any':[{'all':[C('DATA 3401'),C('DATA 3402')]},consent]},
    }.items():
        add('prerequisite_rules',id='pre-'+slug(code),course_version_id='uta-'+slug(code)+'-2026-r1',relation='prerequisite',expression_json=j(expr),source_observation_id=obs['uta_data_courses'],interpretation_status='structured')
    # Grade points and special symbols are independent from degree credit requirements.
    pid='uta-ug-grade-2026-r1'
    add('grading_policy_versions',id=pid,institution_id=uta,catalog_id=cat,academic_level='undergraduate',scale_max=4,policy_json=j({'transfer_grades_in_institutional_gpa':False,'developmental_fail_excluded':True,'pass_fail_F_in_credit_bearing_courses_counts':True,'repeat_attempts_require_policy_review':True,'R_requires_manual_review':True}),source_observation_id=obs['uta_grades'])
    for symbol,points in [('A',4),('B',3),('C',2),('D',1),('F',0)]:add('grade_values',policy_id=pid,symbol=symbol,points=points,counts_in_gpa=1,earns_credit='conditional' if symbol=='D' else 'no' if symbol=='F' else 'yes')
    for symbol in ['I','P','Q','W','Z','R']:add('grade_values',policy_id=pid,symbol=symbol,points=None,counts_in_gpa=None if symbol=='R' else 0,earns_credit='conditional' if symbol=='P' else 'unknown' if symbol=='R' else 'no')
    def policy(id,scope,typ,summary,details,src,inst=None,catalog=None):
        add('policy_versions',id=id,scope=scope,institution_id=inst,catalog_id=catalog,policy_type=typ,summary=summary,details_json=j(details),source_observation_id=obs[src],verification_status='reviewed_excerpt')
    policy('uta-grade-forgiveness','institution','grade_forgiveness','An eligible UTA D/F in an introductory course may qualify for substitution or, in a limited change-of-major case, omission. Advisor petition and institutional approval are required.',{'entry_from_term':'Fall 2013','eligible_original_grades':['D','F'],'eligible_course_levels':[1000,2000],'original_course_must_be_at_uta':True,'retake_must_be_at_uta_for_substitution':True,'first_attempt_only':True,'max_total_opportunities':2,'max_omission_opportunities':1,'omission_requires_major_change_and_course_not_required_for_new_major':True,'not_for_second_baccalaureate_or_grad':True,'no_transfer_course_forgiveness':True,'no_pass_fail':True,'disciplinary_grades_excluded':True,'department_limits_possible':True,'advisor_petition':True,'census_day_enrollment':True,'filing_deadline':'Last Drop Day; apply before the final semester prior to graduation; consult advisor for exact timing.','approved_original_grade_excluded_from_institutional_gpa':True,'original_grade_stays_on_transcript':True,'honors_gpa_includes_forgiven_grade':True,'excess_hours_include_forgiven_course':True,'original_credit_not_applied_to_degree':True,'irreversible':True},'uta_grades',uta,cat)
    policy('uta-transfer','institution','transfer_gpa','Transfer hours accepted by UTA are not included in UTA institutional GPA. Degree applicability requires official review.',{'transfer_grades_in_gpa':False,'accepted_credit_not_necessarily_applicable':True,'advisor_confirmation':True},'uta_transfer',uta,cat)
    policy('tx-public-core','state','core_transfer','A completed approved 42-credit Texas Core Curriculum from a Texas public institution substitutes for the receiving Texas public institution’s core. Major prerequisites may still require particular courses.',{'core_hours':42,'scope':'Texas public institutions','requires_successful_completion':True,'do_not_assume_major_applicability':True},'thecb_transfer')
    policy('tx-field-of-study','state','field_of_study_transfer','An approved completed Field of Study transfers as a block to applicable lower-division requirements for the corresponding degree; verify field and institution.',{'scope':'Texas public institutions','requires_matching_field':True,'verify_official_approved_curriculum':True},'thecb_transfer')
    policy('tx-common-numbering','state','tccns','Texas common course numbering supports identification of equivalent lower-division courses; require source-backed crosswalks and official applicability decisions.',{'scope':'Texas public higher education','auto_equivalence_from_number_only':False},'thecb_tccns')
    policy('tccd-core','institution','core_curriculum','TCC core categories total 42 credits. Completion is identified on an official transcript.',{'categories':{'010':6,'020':3,'030':6,'040':3,'050':3,'060':6,'070':6,'080':3,'090':6},'core_total':42},'tccd_core',tcc,tcat)
    db.commit(); counts=db.execute('SELECT category,count(*) FROM institutions GROUP BY category ORDER BY category').fetchall()
    assert dict(counts)=={'public_university':36,'private_independent':41,'public_community':54,'private_junior':1,'public_health':9,'private_health':3,'public_state':3,'public_technical':1},counts
    for row in db.execute('SELECT p.title,v.total_credits,SUM(g.required_credits) FROM programs p JOIN program_versions v ON v.program_id=p.id JOIN requirement_groups g ON g.program_version_id=v.id AND g.additive=1 GROUP BY v.id'):
        assert row[1]==row[2],row
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert not db.execute('PRAGMA foreign_key_check').fetchall()
    with (BASE/'texas_college_directory.csv').open('w',newline='',encoding='utf-8') as f:
        cur=db.execute('SELECT * FROM institution_directory ORDER BY name'); w=csv.writer(f);w.writerow([x[0] for x in cur.description]);w.writerows(cur)
    print(dict(counts)); print('Total institutions:',sum(x[1] for x in counts)); print('Programs, courses, requirements, policies, prerequisite rules:',*[db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ['programs','courses','requirement_groups','policy_versions','prerequisite_rules']]); db.close()

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=BASE/'texas_academic.sqlite');ap.add_argument('--force',action='store_true');args=ap.parse_args()
    if args.output.exists():
        if not args.force:ap.error('Output exists; use --force only on a disposable seed copy.')
        args.output.unlink()
    build(args.output)
