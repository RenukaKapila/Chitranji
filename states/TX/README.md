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
