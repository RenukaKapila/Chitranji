PRAGMA foreign_keys=ON;
PRAGMA user_version=2;
-- A statewide approved-program listing is NOT the same thing as a catalog-year degree plan.
CREATE TABLE IF NOT EXISTS inventory_snapshots (
 id TEXT PRIMARY KEY, source_observation_id INTEGER NOT NULL REFERENCES source_observations(id),
 scope_json TEXT NOT NULL CHECK(json_valid(scope_json)), retrieved_date TEXT NOT NULL,
 sha256 TEXT NOT NULL UNIQUE CHECK(length(sha256)=64), listing_row_count INTEGER NOT NULL CHECK(listing_row_count>=0),
 notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS inventory_institutions (
 id TEXT PRIMARY KEY, source_name TEXT NOT NULL UNIQUE, sector TEXT NOT NULL, institution_id TEXT REFERENCES institutions(id),
 parent_institution_id TEXT REFERENCES institutions(id), match_method TEXT NOT NULL CHECK(match_method IN ('exact','normalized','reviewed_alias','new_source_identity','location_review'))
);
CREATE TABLE IF NOT EXISTS inventory_program_listings (
 id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES inventory_snapshots(id), inventory_institution_id TEXT NOT NULL REFERENCES inventory_institutions(id),
 source_row INTEGER NOT NULL, program_name TEXT NOT NULL, cip_code TEXT NOT NULL,
 award_cells_json TEXT NOT NULL CHECK(json_valid(award_cells_json)),
 -- Statewide search export has no hours; use NULL until a specific source establishes them.
 minimum_credit_hours REAL CHECK(minimum_credit_hours IS NULL OR minimum_credit_hours>=0),
 UNIQUE(snapshot_id,source_row)
);
CREATE TABLE IF NOT EXISTS inventory_awards (
 listing_id TEXT NOT NULL REFERENCES inventory_program_listings(id), award_code TEXT NOT NULL CHECK(award_code IN ('A','B','M','D','P','C','E','O','T')),
 footnote_numbers_json TEXT NOT NULL CHECK(json_valid(footnote_numbers_json)), PRIMARY KEY(listing_id,award_code)
);
CREATE TABLE IF NOT EXISTS inventory_footnotes (
 snapshot_id TEXT NOT NULL REFERENCES inventory_snapshots(id), number INTEGER NOT NULL, note TEXT NOT NULL, PRIMARY KEY(snapshot_id,number)
);
CREATE INDEX IF NOT EXISTS idx_inventory_name ON inventory_program_listings(program_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_inventory_inst ON inventory_program_listings(inventory_institution_id,snapshot_id);
CREATE INDEX IF NOT EXISTS idx_inventory_cip ON inventory_program_listings(cip_code);
CREATE VIEW IF NOT EXISTS inventory_directory AS SELECT i.id,i.source_name,i.sector,i.institution_id,i.parent_institution_id,i.match_method,
 COUNT(p.id) listing_rows,COUNT(DISTINCT p.program_name||'|'||p.cip_code) distinct_program_cip_pairs
 FROM inventory_institutions i LEFT JOIN inventory_program_listings p ON p.inventory_institution_id=i.id GROUP BY i.id;
CREATE VIEW IF NOT EXISTS inventory_search AS SELECT p.id,p.snapshot_id,i.source_name institution_name,i.institution_id,i.sector,p.program_name,p.cip_code,a.award_code,p.minimum_credit_hours,a.footnote_numbers_json
 FROM inventory_program_listings p JOIN inventory_institutions i ON i.id=p.inventory_institution_id LEFT JOIN inventory_awards a ON a.listing_id=p.id;
DROP VIEW IF EXISTS institution_directory;
CREATE VIEW institution_directory AS SELECT i.id,i.name,i.category,i.status,i.roster_report_year,
 (SELECT COUNT(*) FROM programs p WHERE p.institution_id=i.id) AS detailed_program_records,
 (SELECT COUNT(*) FROM inventory_program_listings pl JOIN inventory_institutions ii ON ii.id=pl.inventory_institution_id WHERE ii.institution_id=i.id AND pl.program_name<>'' AND pl.snapshot_id=(SELECT s.id FROM inventory_snapshots s WHERE EXISTS (SELECT 1 FROM inventory_program_listings q JOIN inventory_institutions z ON z.id=q.inventory_institution_id WHERE q.snapshot_id=s.id AND z.sector=ii.sector) ORDER BY s.retrieved_date DESC,s.id DESC LIMIT 1)) AS inventory_listing_rows
 FROM institutions i;
