# Texas Academic Planner — statewide catalog foundation v0.2

**Snapshot: December 16, 2026** · Internal production-oriented prototype, not an official degree audit.

## What's now in the database

This database combines a prior state institution roster with the actual Texas Higher Education Coordinating Board (THECB) statewide **Program Search** export. The state search used all institutions, all degree levels, all CIP codes, and all program names for six sectors: public community, state and technical colleges; public universities; health-related institutions; and Independent Colleges and Universities of Texas (ICUT). The two authorized-by-certificate categories were excluded because they also list out-of-state providers; Texas-campus identification there needs a separate review before promising statewide coverage of career and proprietary schools.

| Inventory scope | Count |
|---|---:|
| Source institution labels | 158 |
| Institution directory records after reconciliation | 165 |
| Raw program listing rows | 10,521 |
| Distinct institution + program name + CIP combinations | 10,468 |
| Program/award-code rows | 15,132 |
| Distinct institution + program + CIP + award combinations | 15,098 |
| Source footnotes | 68 |
| Rows with no award code shown | 189 |
| Detailed starter curriculum/credit-only records | 3 |

These counts describe the downloaded rows, not a count of independently verified active academic degrees. A program may have multiple award types, footnotes, repeated rows, or no award code. The original source values are preserved. Do not infer unique academic degree titles, track names, exact level-specific credentials (e.g. BS vs BA), minimum hours, or current active status solely from a state inventory row. **No minimum credit-hour values appear in the statewide Program Search output.** Detailed institutional inventory reports and current/historical catalogs are required for degree-specific credits and exact curricula.

### Coverage separation

- **State inventory:** all returned program names, CIP codes, award level flags, footnote references, institution names, sector, snapshot date and SHA-256, including 126 raw UTA program listings and 104 at TCC. The website can expose these as searchable *listed* programs.
- **Detailed curriculum:** UTA BS Data Science (Mathematics) and BS Mathematics (Data Science) 120-credit curriculum outlines (2026–27); TCC Associate of Arts 60-credit total (2026–27). These are the same starter records, not official audits.
- **Courses/policies:** 42 UTA course identities, six structured data-science prerequisite rules, UTA undergraduate grade-point and grade forgiveness policies, Texas public transfer/core guidance, and TCC core summary.
- **Not yet loaded:** complete required courses for every listed degree, concentrations, historic catalogs, official course-by-course transfer equivalencies, tuition, live course schedules, course availability, major-specific minimum grades, residency, and other graduation rules. No program is marked audit-validated.

Missing data must be shown as unknown, not treated as evidence of no prerequisite, no requirement, or graduation eligibility.

## Repository layout

- `schema.sql`: version 1 relational catalog schema; `inventory_schema.sql`: version 2 statewide inventory migration.
- `build.py` and `roster.txt`: reproducible seed loader.
- `import_inventory.py`: standard-library HTML parser and versioned statewide export importer (the downloaded Excel output is HTML, not XLSX). No network scraping is needed to rebuild the snapshot.
- `sources/thecb_program_inventory_2026-12-16.html.gz`: compressed source export; its decompressed SHA-256 is registered in SQLite.
- `data/program_inventory.csv.gz`: compressed normalized raw-row CSV carrying award flags and footnote numbers.
- `data/inventory_summary.json`: exact snapshot counts and source checksum.
- `texas_academic.sqlite.gz`: compressed ready-to-use SQLite file; built from the seed and the official export. The database is public academic data only, not a student-record store.
- `texas_college_directory.csv`, `texas_academic_seed.json`: directory and detailed starter program export for the eventual application.
- `data_tool.py`: JSON interface for college search, program listings, detailed program versions, status and source-change staging.
- `test_data.py`, `test_inventory.py`: 12 automated test cases.

## Run locally

Python 3.10+; no third-party dependencies. In this directory:

```sh
# Restore a working database from the Git-tracked gzip (no need to rebuild):
python -c "import gzip,shutil; f=gzip.open('texas_academic.sqlite.gz','rb'); o=open('texas_academic.sqlite','wb'); shutil.copyfileobj(f,o); f.close(); o.close()"
python data_tool.py status
python data_tool.py search 'UTA'
python data_tool.py search-program 'data science' --institution uta --award B
python data_tool.py search-program 'nursing' --award A
python data_tool.py institution uta
python data_tool.py program uta-bs-data-science-math-2026-r1
python -m unittest -v test_data test_inventory
```

Or regenerate a disposable local database:

```sh
python build.py --output texas_academic.sqlite --force
python import_inventory.py
```

Do not run `--force` against a working database with reviewed additions. Only use a disposable seed copy. `import_inventory.py` is idempotent by raw-export hash. A future approved snapshot should be imported with `--date YYYY-MM-DD --source path-to-official-export`; review the source and mappings before importing. The seeded importer has explicit aliases for district-vs-campus punctuation and names; newly seen university-sector labels that cannot be classified require human review. This is intentionally not an automatic publishing pipeline.

## Data model

`institutions` → `catalog_editions` → `programs` → `program_versions` → `requirement_groups` and `requirement_courses`. Root requirement groups sum to program hours; nested groups constrain the same credits, not another set of credits. `courses`/`course_versions` have separate prerequisite logic. `grading_policy_versions` and `grade_values` distinguish GPA hours from completed degree credits. The `transfer_equivalencies` table represents directional and source-based mappings; `terms` and `course_offerings` represent observed or estimated class availability.

The independent `inventory_snapshots` → `inventory_institutions` → `inventory_program_listings` → `inventory_awards` structure preserves the state's broader approved-program inventory without falsely claiming that every listing maps to a complete catalog-year program version. `inventory_footnotes` stores the state's footnote notes. A single inventory entry can correspond to multiple institution-specific majors or degree concentrations; mapping to a specific detailed program requires review.

Internal IDs and source labels are retained, with aliases and parent relationships for campus/college variants. Directory records include the original roster or state program search provenance. `source_observations` retains the retrieval date and hash for the official export; older detailed catalogs were researched through excerpts and not archived in full. For future catalog revisions, preserve prior edition/revision records and stage changed source observations for human review.

## Next technical milestone

1. Acquire institution-level inventory exports and link their exact degree abbreviations and minimum hours to the state rows; validate mappings and degree levels.
2. Add adapters for approved institutional catalogs, starting with the largest Texas institutions and 2026–27. Parse prerequisite and requirement groups, including electives and alternative sequences. Expand historical editions rather than overwriting them.
3. Validate each program against official requirements and program-level policies before making any graduation assurances. Flag unknown future course availability.
4. Publish a read-only search API against a managed relational database (e.g. PostgreSQL). SQLite is selected as a portable development backend, and its SQL must be ported/tested before production.
5. Keep student identity, transcripts, payments and login data outside this repository and in a separately protected, access-controlled production store. No user/student information is included here. Never commit secrets.

## Source links

- [THECB Program Search](https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F2243730B6B900D429067AEC3EA1268BC) — statewide listing snapshot.
- [THECB program inventory overview](https://www.highered.texas.gov/new-program-development/course-and-program-inventory/) — program and course datasets.
- [THECB institution-specific inventory](https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F867D42D499F2FFB86E2321E7A4AF2AD8AD92F671EEA28FA27DEB32DFB4609513) — minimum degree hours, not a student's actual degree plan.
- [THECB FY2025 financial aid report Appendix B](https://reportcenter.highered.texas.gov/reports/legislative/report-on-student-financial-aid-in-texas-higher-education-fiscal-year-2025/) — prior institutional roster.

Other sources are recorded inside the SQLite source registry; grade forgiveness, transfer credit, curriculum and prerequisites are cited there. The source is continually changing: the inventory is a dated snapshot, not a live feed.
