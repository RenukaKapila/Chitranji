PRAGMA foreign_keys=ON;
PRAGMA user_version=3;

-- Source registries are independent namespaces. Never merge branches on fuzzy names alone.
CREATE TABLE IF NOT EXISTS registry_snapshots (
 id TEXT PRIMARY KEY, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 source_year INTEGER NOT NULL, scope TEXT NOT NULL, original_sha256 TEXT NOT NULL CHECK(length(original_sha256)=64),
 record_count INTEGER NOT NULL CHECK(record_count>=0)
);
CREATE TABLE IF NOT EXISTS registry_records (
 id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES registry_snapshots(id),
 source_key TEXT NOT NULL, source_name TEXT NOT NULL, address TEXT, city TEXT, state TEXT, zip TEXT,
 website TEXT, registry_status TEXT NOT NULL CHECK(registry_status IN
 ('active_school','administrative','inactive','reported_branch','texas_authorized_address','out_of_state','review_required','training_inventory_listed')),
 institution_id TEXT REFERENCES institutions(id),
 match_method TEXT NOT NULL CHECK(match_method IN ('exact_name','exact_name_city','reviewed_alias','prior_unitid','new_registry_identity','none')),
 source_fields_json TEXT NOT NULL CHECK(json_valid(source_fields_json)),
 UNIQUE(snapshot_id,source_key)
);
CREATE INDEX IF NOT EXISTS idx_registry_institution ON registry_records(institution_id);
CREATE INDEX IF NOT EXISTS idx_registry_status ON registry_records(registry_status,snapshot_id);

-- Federal degree/award evidence: historical completion rows do not establish current offerings.
CREATE TABLE IF NOT EXISTS federal_completion_snapshots (
 id TEXT PRIMARY KEY, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 directory_snapshot_id TEXT NOT NULL REFERENCES registry_snapshots(id),
 period_start TEXT NOT NULL, period_end TEXT NOT NULL,
 original_sha256 TEXT NOT NULL CHECK(length(original_sha256)=64),
 selected_source_rows INTEGER NOT NULL, detailed_rows INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS federal_cip_codes (
 code TEXT PRIMARY KEY, title TEXT NOT NULL, dictionary_observation_id INTEGER NOT NULL REFERENCES source_observations(id)
);
CREATE TABLE IF NOT EXISTS federal_award_levels (
 code INTEGER PRIMARY KEY, title TEXT NOT NULL, dictionary_observation_id INTEGER NOT NULL REFERENCES source_observations(id)
);
CREATE TABLE IF NOT EXISTS federal_completion_records (
 snapshot_id TEXT NOT NULL REFERENCES federal_completion_snapshots(id),
 unitid TEXT NOT NULL, institution_id TEXT REFERENCES institutions(id),
 cip_code TEXT NOT NULL REFERENCES federal_cip_codes(code),
 award_level INTEGER NOT NULL REFERENCES federal_award_levels(code),
 major_number INTEGER NOT NULL CHECK(major_number IN (1,2)),
 completion_count INTEGER CHECK(completion_count IS NULL OR completion_count>=0),
 reporting_flag TEXT NOT NULL,
 PRIMARY KEY(snapshot_id,unitid,cip_code,award_level,major_number)
);
CREATE INDEX IF NOT EXISTS idx_completion_school ON federal_completion_records(institution_id);
CREATE INDEX IF NOT EXISTS idx_completion_cip ON federal_completion_records(cip_code);

-- Institution-authored catalog navigation index, not parsed degree plans.
CREATE TABLE IF NOT EXISTS catalog_page_index (
 catalog_id TEXT NOT NULL REFERENCES catalog_editions(id), url TEXT NOT NULL,
 title TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('program_candidate','course_subject','policy','navigation')),
 parents_json TEXT NOT NULL CHECK(json_valid(parents_json)), source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 PRIMARY KEY(catalog_id,url)
);

-- THECB per-institution report: minimum-credit award rows, separate from actual catalog plans.
CREATE TABLE IF NOT EXISTS minimum_credit_snapshots (
 id TEXT PRIMARY KEY, institution_id TEXT NOT NULL REFERENCES institutions(id),
 source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
 source_row_count INTEGER NOT NULL, award_row_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS minimum_credit_records (
 snapshot_id TEXT NOT NULL REFERENCES minimum_credit_snapshots(id),
 source_row INTEGER NOT NULL, level_code TEXT NOT NULL CHECK(level_code IN ('A','B','M','D','P','C','O','E','T')),
 award_ordinal INTEGER NOT NULL, institution_id TEXT NOT NULL REFERENCES institutions(id),
 source_program_name TEXT NOT NULL, cip_code TEXT NOT NULL, credential TEXT NOT NULL,
 minimum_credit_hours REAL CHECK(minimum_credit_hours IS NULL OR minimum_credit_hours>=0),
 reported_start_date_text TEXT, PRIMARY KEY(snapshot_id,source_row,level_code,award_ordinal)
);
CREATE INDEX IF NOT EXISTS idx_minimum_hours_institution ON minimum_credit_records(institution_id);

-- Official report selector identities, including authorized-provider candidates that may be out of state.
CREATE TABLE IF NOT EXISTS report_selector_index (
 source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 sector_code TEXT NOT NULL, school_code TEXT NOT NULL, source_name TEXT NOT NULL,
 institution_id TEXT REFERENCES institutions(id),
 match_status TEXT NOT NULL CHECK(match_status IN ('exact_name_or_alias','location_review')),
 PRIMARY KEY(source_observation_id,sector_code,school_code)
);
