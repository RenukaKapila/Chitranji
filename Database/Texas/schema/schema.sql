PRAGMA foreign_keys=ON;
PRAGMA user_version=1;
CREATE TABLE sources (
 id TEXT PRIMARY KEY, publisher TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
 source_type TEXT NOT NULL CHECK(source_type IN ('directory','catalog','policy','course_catalog','state_guidance','transfer','schedule')),
 review_interval_days INTEGER NOT NULL CHECK(review_interval_days>0)
);
CREATE TABLE source_observations (
 id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id), observed_on TEXT NOT NULL,
 content_sha256 TEXT, observation_kind TEXT NOT NULL CHECK(observation_kind IN ('retrieved_excerpt','local_snapshot')),
 review_status TEXT NOT NULL CHECK(review_status IN ('reviewed_excerpt','pending_review','approved','rejected')),
 notes TEXT NOT NULL DEFAULT '', UNIQUE(source_id,observed_on,content_sha256),
 CHECK(content_sha256 IS NULL OR length(content_sha256)=64)
);
CREATE TABLE institutions (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'TX' CHECK(state='TX'),
 category TEXT NOT NULL CHECK(category IN ('public_university','private_independent','public_community','private_junior','public_health','private_health','public_state','public_technical','public_college_other','private_for_profit','private_nonprofit_other','private_career','private_registry_other')),
 roster_source_id TEXT NOT NULL REFERENCES sources(id), roster_report_year INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('directory_only','starter_catalog')),
 official_website TEXT, federal_unitid TEXT UNIQUE
);
CREATE TABLE institution_aliases (institution_id TEXT NOT NULL REFERENCES institutions(id), alias TEXT NOT NULL, PRIMARY KEY(institution_id,alias));
CREATE TABLE catalog_editions (
 id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), label TEXT NOT NULL,
 start_year INTEGER NOT NULL, end_year INTEGER NOT NULL CHECK(end_year>=start_year),
 source_id TEXT NOT NULL REFERENCES sources(id), UNIQUE(institution_id,label)
);
CREATE TABLE programs (
 id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), credential TEXT NOT NULL,
 title TEXT NOT NULL, concentration TEXT NOT NULL DEFAULT '', UNIQUE(institution_id,credential,title,concentration)
);
CREATE TABLE program_versions (
 id TEXT PRIMARY KEY, program_id TEXT NOT NULL REFERENCES programs(id), catalog_id TEXT NOT NULL REFERENCES catalog_editions(id),
 revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0), total_credits REAL NOT NULL CHECK(total_credits>0),
 coverage TEXT NOT NULL CHECK(coverage IN ('credit_total_only','curriculum_outline','audit_validated')),
 source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 effective_from TEXT, effective_to TEXT, supersedes_id TEXT REFERENCES program_versions(id), notes TEXT NOT NULL DEFAULT '',
 UNIQUE(program_id,catalog_id,revision)
);
CREATE TABLE courses (
 id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), code TEXT NOT NULL,
 UNIQUE(institution_id,code)
);
CREATE TABLE course_versions (
 id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id), catalog_id TEXT NOT NULL REFERENCES catalog_editions(id),
 revision INTEGER NOT NULL DEFAULT 1, title TEXT NOT NULL, min_credits REAL CHECK(min_credits>=0), max_credits REAL CHECK(max_credits>=min_credits),
 tccns_code TEXT, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 UNIQUE(course_id,catalog_id,revision)
);
-- A root group adds credits to the program. Children constrain those same credits; they are NOT added twice.
CREATE TABLE requirement_groups (
 id TEXT PRIMARY KEY, program_version_id TEXT NOT NULL REFERENCES program_versions(id), parent_group_id TEXT REFERENCES requirement_groups(id),
 label TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('all','choose_count','choose_credits','sequence','course','manual','core','elective')),
 required_credits REAL CHECK(required_credits>=0), required_count INTEGER CHECK(required_count>=0),
 additive INTEGER NOT NULL CHECK(additive IN (0,1)), sort_order INTEGER NOT NULL DEFAULT 0,
 constraints_json TEXT CHECK(constraints_json IS NULL OR json_valid(constraints_json)),
 source_observation_id INTEGER NOT NULL REFERENCES source_observations(id), notes TEXT NOT NULL DEFAULT '',
 CHECK((parent_group_id IS NULL AND additive=1) OR (parent_group_id IS NOT NULL AND additive=0))
);
CREATE TABLE requirement_courses (
 group_id TEXT NOT NULL REFERENCES requirement_groups(id), course_id TEXT NOT NULL REFERENCES courses(id),
 min_grade TEXT, required_credits REAL CHECK(required_credits>=0), PRIMARY KEY(group_id,course_id)
);
-- A recursive expression retains AND/OR/concurrent enrollment and consent conditions.
CREATE TABLE prerequisite_rules (
 id TEXT PRIMARY KEY, course_version_id TEXT NOT NULL REFERENCES course_versions(id), relation TEXT NOT NULL CHECK(relation IN ('prerequisite','corequisite')),
 expression_json TEXT NOT NULL CHECK(json_valid(expression_json)), source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 interpretation_status TEXT NOT NULL CHECK(interpretation_status IN ('structured','manual_review')), UNIQUE(course_version_id,relation)
);
CREATE TABLE grading_policy_versions (
 id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), catalog_id TEXT NOT NULL REFERENCES catalog_editions(id),
 revision INTEGER NOT NULL DEFAULT 1, academic_level TEXT NOT NULL, scale_max REAL NOT NULL CHECK(scale_max>0),
 policy_json TEXT NOT NULL CHECK(json_valid(policy_json)), source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 UNIQUE(institution_id,catalog_id,academic_level,revision)
);
CREATE TABLE grade_values (
 policy_id TEXT NOT NULL REFERENCES grading_policy_versions(id), symbol TEXT NOT NULL,
 points REAL, counts_in_gpa INTEGER CHECK(counts_in_gpa IN (0,1)), earns_credit TEXT NOT NULL CHECK(earns_credit IN ('yes','no','conditional','unknown')),
 PRIMARY KEY(policy_id,symbol), CHECK(counts_in_gpa IS NULL OR counts_in_gpa=0 OR points IS NOT NULL)
);
CREATE TABLE policy_versions (
 id TEXT PRIMARY KEY, scope TEXT NOT NULL CHECK(scope IN ('state','institution')),
 institution_id TEXT REFERENCES institutions(id), catalog_id TEXT REFERENCES catalog_editions(id), revision INTEGER NOT NULL DEFAULT 1,
 policy_type TEXT NOT NULL, summary TEXT NOT NULL, details_json TEXT NOT NULL CHECK(json_valid(details_json)),
 effective_from TEXT, effective_to TEXT, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 verification_status TEXT NOT NULL CHECK(verification_status IN ('reviewed_excerpt','pending_review','approved')),
 CHECK((scope='state' AND institution_id IS NULL) OR (scope='institution' AND institution_id IS NOT NULL))
);
-- No transfer is presumed merely from a matching code. A source-backed equivalency is needed.
CREATE TABLE transfer_equivalencies (
 id TEXT PRIMARY KEY, sending_course_id TEXT NOT NULL REFERENCES courses(id), receiving_course_id TEXT REFERENCES courses(id),
 receiving_institution_id TEXT NOT NULL REFERENCES institutions(id), catalog_id TEXT REFERENCES catalog_editions(id),
 status TEXT NOT NULL CHECK(status IN ('equivalent','elective_only','conditional','not_accepted','unknown')),
 min_grade TEXT, applicable_program_version_id TEXT REFERENCES program_versions(id),
 valid_from TEXT, valid_to TEXT, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id), notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE terms (id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id), label TEXT NOT NULL,
 start_date TEXT, end_date TEXT, UNIQUE(institution_id,label));
CREATE TABLE course_offerings (id TEXT PRIMARY KEY, course_version_id TEXT NOT NULL REFERENCES course_versions(id), term_id TEXT NOT NULL REFERENCES terms(id),
 section_code TEXT, status TEXT NOT NULL CHECK(status IN ('scheduled','cancelled','historical','estimated')),
 meeting_json TEXT CHECK(meeting_json IS NULL OR json_valid(meeting_json)), source_observation_id INTEGER NOT NULL REFERENCES source_observations(id));
CREATE TABLE coverage (
 institution_id TEXT NOT NULL REFERENCES institutions(id), domain TEXT NOT NULL CHECK(domain IN ('directory','programs','courses','grading','transfer','offerings')),
 state TEXT NOT NULL CHECK(state IN ('directory_verified','starter','not_loaded','audit_validated')),
 notes TEXT NOT NULL DEFAULT '', PRIMARY KEY(institution_id,domain)
);
CREATE INDEX idx_institutions_name ON institutions(name COLLATE NOCASE);
CREATE INDEX idx_programs_institution ON programs(institution_id);
CREATE INDEX idx_groups_program ON requirement_groups(program_version_id,parent_group_id,sort_order);
CREATE INDEX idx_courses_inst ON courses(institution_id,code);
CREATE INDEX idx_observations_source ON source_observations(source_id,observed_on);
CREATE VIEW latest_program_versions AS SELECT pv.* FROM program_versions pv WHERE NOT EXISTS (
 SELECT 1 FROM program_versions newer WHERE newer.program_id=pv.program_id AND newer.catalog_id=pv.catalog_id AND newer.revision>pv.revision);
CREATE VIEW institution_directory AS SELECT i.id,i.name,i.category,i.status,i.roster_report_year,
 (SELECT COUNT(*) FROM programs p WHERE p.institution_id=i.id) AS programs_loaded FROM institutions i;
CREATE VIEW source_review_queue AS SELECT s.id,s.title,s.url,s.review_interval_days,
 MAX(CASE WHEN o.review_status IN ('reviewed_excerpt','approved') THEN o.observed_on END) AS last_reviewed,
 SUM(CASE WHEN o.review_status='pending_review' THEN 1 ELSE 0 END) AS pending_observations
 FROM sources s LEFT JOIN source_observations o ON o.source_id=s.id GROUP BY s.id;
-- Guard against accidental cross-institution or cross-version links in future imports.
CREATE TRIGGER program_catalog_match_insert BEFORE INSERT ON program_versions WHEN
 (SELECT institution_id FROM programs WHERE id=NEW.program_id) != (SELECT institution_id FROM catalog_editions WHERE id=NEW.catalog_id)
 BEGIN SELECT RAISE(ABORT,'program and catalog belong to different institutions'); END;
CREATE TRIGGER program_catalog_match_update BEFORE UPDATE ON program_versions WHEN
 (SELECT institution_id FROM programs WHERE id=NEW.program_id) != (SELECT institution_id FROM catalog_editions WHERE id=NEW.catalog_id)
 BEGIN SELECT RAISE(ABORT,'program and catalog belong to different institutions'); END;
CREATE TRIGGER course_catalog_match_insert BEFORE INSERT ON course_versions WHEN
 (SELECT institution_id FROM courses WHERE id=NEW.course_id) != (SELECT institution_id FROM catalog_editions WHERE id=NEW.catalog_id)
 BEGIN SELECT RAISE(ABORT,'course and catalog belong to different institutions'); END;
CREATE TRIGGER course_catalog_match_update BEFORE UPDATE ON course_versions WHEN
 (SELECT institution_id FROM courses WHERE id=NEW.course_id) != (SELECT institution_id FROM catalog_editions WHERE id=NEW.catalog_id)
 BEGIN SELECT RAISE(ABORT,'course and catalog belong to different institutions'); END;
CREATE TRIGGER group_parent_match_insert BEFORE INSERT ON requirement_groups WHEN NEW.parent_group_id IS NOT NULL AND
 (SELECT program_version_id FROM requirement_groups WHERE id=NEW.parent_group_id) != NEW.program_version_id
 BEGIN SELECT RAISE(ABORT,'requirement group belongs to another version'); END;
CREATE TRIGGER group_parent_match_update BEFORE UPDATE ON requirement_groups WHEN NEW.parent_group_id IS NOT NULL AND
 (SELECT program_version_id FROM requirement_groups WHERE id=NEW.parent_group_id) != NEW.program_version_id
 BEGIN SELECT RAISE(ABORT,'requirement group belongs to another version'); END;
CREATE TRIGGER req_course_match_insert BEFORE INSERT ON requirement_courses WHEN
 (SELECT c.institution_id FROM courses c WHERE c.id=NEW.course_id) !=
 (SELECT p.institution_id FROM requirement_groups g JOIN program_versions v ON v.id=g.program_version_id JOIN programs p ON p.id=v.program_id WHERE g.id=NEW.group_id)
 BEGIN SELECT RAISE(ABORT,'requirement course belongs to another institution'); END;
CREATE TRIGGER req_course_match_update BEFORE UPDATE ON requirement_courses WHEN
 (SELECT c.institution_id FROM courses c WHERE c.id=NEW.course_id) !=
 (SELECT p.institution_id FROM requirement_groups g JOIN program_versions v ON v.id=g.program_version_id JOIN programs p ON p.id=v.program_id WHERE g.id=NEW.group_id)
 BEGIN SELECT RAISE(ABORT,'requirement course belongs to another institution'); END;
