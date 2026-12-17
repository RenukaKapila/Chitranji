# Texas academic data

Snapshot: December 16, 2026. This is Chitranji's public academic data, not an official degree audit or a student-record database.

- `institutions/`: 474 candidate institution/campus folders, each identified by a stable ID. Records include state program listings, historical completions, and available catalog-specific requirements, credits, courses and policies.
- `registry/`: source registry summaries, unresolved identifiers and inactive/out-of-state records.
- `state.json`: statewide sources, dated observations, inventory snapshots and policies.
- `sources/`: original retained official report snapshots and selected federal code dictionary.
- `schema/`: relational schema definitions for the JSON data.

JSON partitions have `format_version: 1` and a `tables` object. Keep record IDs, source references, null values and historical catalog versions intact. Update only the relevant school, verify changes against official sources, and record the date and source. Do not confuse state inventory listings, historical completions or minimum-hour records with verified program curricula. Only three starter detailed/credit-only program records are present; complete statewide degree plans remain to be researched. Never store student records or secrets here.

## Source coverage
| Official source | Dated coverage | Meaning |
| --- | --- | --- |
| [IPEDS HD2025](https://nces.ed.gov/ipeds/complete-data-files/HD2025.zip) | 405 Texas-address records; 391 active, 6 administrative, 5 inactive, 3 reported branches | Federal reporting entities, not a complete register of open schools. |
| [THECB private authorization PDF](https://reportcenter.highered.texas.gov/agency-publication/miscellaneous/private-postsecondary-institutions-operating-in-texas/) | 227 address records, 188 Texas-address authorization records, 39 outside Texas | January 2026 list; no current accreditation or admission assurance. |
| [TWC State Training Inventory](https://lmi.twc.texas.gov/apps/STI/By_School) | 268 providers; 99 in the career-school subset; 74 unmatched | Names from public provider selector. The separate TWC live licensing directory was unavailable due to maintenance on retrieval date. |
| [IPEDS C2025_A](https://nces.ed.gov/ipeds/complete-data-files/C2025_A.zip) | 17,142 selected Texas-source rows; 15,922 detailed non-total rows, 386 reporting institutions | Historical completions, July 2024–June 2025, not current degree availability. |
| [THECB per-school degree inventory](https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F867D42D499F2FFB86E2321E7A4AF2AD8AD92F671EEA28FA27DEB32DFB4609513) | 375 report selector options; UTA 192 and TCC 156 credential rows | Official minimum credits, 18 missing hours retained as null; concentrations and degree audit not inferred. |
| [UTA 2026–27 catalog index](https://catalog.uta.edu/catalogcontents/) | 961 links, 608 program candidates, 157 subject course pages | Research work queue, not completed catalog extraction. |

Each school's `registry.json` preserves source identity, status and match method. Federal reporting IDs remain separate. Approved identity links are exact names, reviewed aliases, or exact names with city/address evidence; provisional campus identities may overlap and should be reviewed. The count of 474 is **institution/campus records**, not verified unique active schools. Out-of-state, inactive/admin, and unmatched provider evidence resides in `registry/unmatched-or-inactive.json`; do not show these as active Texas schools. The authorized-provider report selector includes out-of-state options; unmatched IDs are research candidates only. No private person data was pulled.

`federal-completions.json` stores dated public CIP/award/major counts and flags. `minimum-credit-inventory.json` stores state minimum-credit observations. Do not combine complete degree plans, current inventory and historical completions without their evidence types. `report-selector.json` and the UTA `page-index.json` support incremental catalog research.

Previous development tools, duplicate snapshots and build instructions remain available in Git history at commit `489180be4f2e378495cada5ac46bc9d03566fc4a`. The current database is the per-school JSON in this folder.

## Additional authorized program inventory

On December 16, 2026, the two remaining THECB Program Search sectors yielded **1,131 rows** across 186 source labels: 583 proprietary and 548 other authorized-by-certificate listings. 905 rows across 133 provider labels match existing Texas institution/campus records; 226 rows across 53 labels remain in registry/program-inventory-unmatched.json because location or identity is unresolved or outside Texas. These are raw listings, not new verified institutions. The six earlier sectors plus these two sectors contain 11,652 raw rows, including one blank program row. Two additional source CIP values are malformed. These source values are retained, not repaired or treated as validated program codes. The new snapshot is separate from the six-sector export and both remain traceable. No minimum credit-hours appear in this export.

The [Texas Common Course Numbering System](https://tccns.org/download) publishes year-specific transfer matrices, but the 2026–27 download was not completed. The [THECB University Course Inventory](https://apps.highered.texas.gov/index.cfm?page=F0B8429E3C7589BA974E6B5A5C609D06) was located but the UTA Excel export did not return a download. These sources are collection priorities, not imported records.

## Grading policy expansion

The database now includes undergraduate GPA scales for UTA and ten additional institutions with current public guidance: TCC, UT Austin, Texas A&M College Station, UT Dallas, UT San Antonio, Texas Woman’s, Rice, UNT, Texas State and Texas Tech. Baylor is retained separately as historical 2025–26 evidence only. UNT and Texas State are explicitly dated registrar snapshots, not verified catalog editions. Scale precision, excluded symbols and known repeat rules are institution-specific; unknown cases remain unknown. These are starter academic policies, not independently certified GPA audits or program-level graduation rules. A passing grade does not necessarily satisfy a program requirement.

## Official refresh review

The existing IPEDS releases are the approved comparison baseline. The app's quarantine importer checks canonical data integrity before comparing an explicit new download with that baseline. It reports source archive fingerprints, new/changed/missing federal identities, retained state identity leads, and completion-key differences. No quarantined record is copied into this database automatically. State authorization evidence and institution catalogs still require independent, current review. Historical completions never establish current offerings or degree requirements.

## Planning pilot — December 17, 2026

The UTA mathematics catalog adds fifteen selected mathematics prerequisite rules and three capstone prerequisite/corequisite rules, and the TCC MATH 2413/2414 course pages plus UTA common course numbers support two conditional TCC-to-UTA calculus candidates. Registrar approval, student eligibility, catalog applicability and actual award remain distinct. No inferred transfer credit or course availability is published. The monthly pipeline may prepare a bounded historical-count-only proposal after repeated official retrieval and relational verification; other changed records remain quarantined.
