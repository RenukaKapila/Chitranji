# Texas academic data maintenance

## What belongs where

Each directory under `institutions/` has a stable institution ID and an `institution.json` file. Not every directory has a program inventory, catalog, or GPA policy: the coverage rows explicitly distinguish unavailable and starter data. A school listed in the state's inventory is not automatically an audit-verified school.

- `state.json`: official source registry, review observations, statewide guidance, inventory snapshots and footnotes.
- `institutions/<id>/program-inventory.json`: raw program and award rows from the statewide export, including rows that lack award codes, with stable source-listing IDs and snapshot references. These listings are **not** canonical institution-specific degree plans.
- `institutions/<id>/programs/<program-id>/program.json`: credential, title and concentration identity when researched. Every known detailed catalog edition gets a separate `catalogs/<start>-<end>/<catalog-id>/revision-N.json` file containing program credits and requirements.
- `institutions/<id>/catalogs/<start>-<end>/<catalog-id>/`: edition metadata, per-edition courses/prerequisites, GPA grading, and policies when actually collected.
- Stable course identities live in `courses.json`; transfer equivalencies, terms and offerings have separate files when collected. The format supports these domains but they are currently empty.

Each JSON partition has `format_version: 1` and a `tables` object. Arrays contain named relational rows. Retain field names, record IDs, source references and unknown null values. See the schemas in `data-foundation/` for constraints.

## Updating one university or program

1. Check the **official** current or historical institution catalog. Use catalog year and a retained source observation, with review date and URL.
2. Edit only the school's relevant records; add new catalog-year directories or program revision files rather than overwriting historical catalog requirements. Register the source and observation in `state.json` and reference them from the new records. Record a `supersedes_id` on a revision when applicable.
3. Update the institution's coverage only when genuinely warranted. Do not convert a state listing into a verified program based on its title or CIP alone; see the original data foundation's coverage explanation.
4. Run the data rebuild and tests from repository root; inspect the resulting search data.
5. Commit only the reviewed source partitions. SQLite build outputs are disposable; never commit application data or secrets.

## Updating the statewide inventory

The statewide Program Search export is independent from detailed catalog plans. Save the official downloaded export in a temporary review area, checked against the [THECB Program Search](https://apps.highered.texas.gov/index.cfm?page=FA9001240C3EE3C8636CCE14D93F082F2243730B6B900D429067AEC3EA1268BC).

```bash
python tools/catalog_store.py build build/texas-review.sqlite
python data-foundation/import_inventory.py --db build/texas-review.sqlite --date YYYY-MM-DD --source path-to-export --output-dir build/inventory-review
python tools/catalog_store.py --state-dir build/TX-candidate export build/texas-review.sqlite
```

Export refuses to replace a nonempty destination. Compare the candidate's changes with the maintained `states/TX` directory. Investigate newly seen schools and any changed alias or sector mappings. Check counts, source hashes and sample rows, preserve earlier snapshots, and copy only approved JSON changes into the maintained tree. Rebuild and test before publishing. Historical inventory snapshots and catalog revisions must remain traceable.

Source checks and reviews are deliberately manual today; future catalog-specific connectors and scheduled review tools can update only the affected schools. An unreviewed source change must not be advertised as an approved degree plan.


## Expanded statewide evidence (v0.4)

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

### Next collection workflow

1. Reconcile unmatched provider and campus identities against live official Texas authorizations and the TWC licensed directory when available. Include non-IPEDS and non-degree schools only when their Texas operation is supported by evidence.
2. Use each verified school's report selector ID to download its official minimum-credit inventory. Import it into a disposable generated database with `python tools/import_minimum_credits.py --db build/texas-review.sqlite --institution <id> --file official-export.html`. The report header must match the canonical school name; aliases need careful explicit review. Re-export to an empty candidate directory and compare changes.
3. For every school, find the current catalog and relevant archives, program curricula, course descriptions, GPA and repeat policies, graduation residency, and transfer rules. UTA's factual page index provides a first collection queue. Never assume a state minimum is a specific degree-plan credit total.
4. Continue to validate and review per school, catalog year and program revision. Raw national IPEDS ZIPs and the PPI PDF are not copied into this Texas-only repo; exact original source hashes, retrieval date and URLs are recorded, and the selected factual records are retained. State minimum-credit HTML reports and selected federal code dictionary labels are archived in `data-foundation/sources/`.

The imported evidence scripts are pinned to the identified 2025/2026 releases. An unattended, automatically updating catalog pipeline has not been implemented. New releases and new source formats require review and versioned import, not blind replacement.
