# Chitranji

**Your education. Your future. Your direction.**

An independent academic planning project, starting with Texas colleges and universities.

## Repository structure

```text
states/
  TX/
    state.json                        # Shared source registry, state policy, and inventory snapshots
    institutions/
      uta/
        institution.json              # Identity, aliases, and explicit coverage status
        program-inventory.json        # Official program listings and award flags, not degree audits
        courses.json                  # Stable course identities
        catalogs/2026-2027/uta-2026-2027/
          catalog.json
          courses.json                # Catalog-specific course versions and prerequisites
          grading.json                # GPA rules and grade values, where researched
          policies.json               # Catalog-specific policies, where researched
        programs/uta-bs-data-science-math/
          program.json                # Stable program identity
          catalogs/2026-2027/uta-2026-2027/
            revision-1.json           # Credits, requirement groups, and source provenance
      tccd/
      ...                             # One folder per institution
tools/catalog_store.py                 # Export and rebuild the partitioned data
data-foundation/                       # Original source snapshots, relational schemas, importer, and legacy tests
```

The editable JSON partitions in [states/TX](./states/TX/) are the maintained data source of truth. SQLite is a **generated read model** for search and other application queries. The earlier gzip database and seed in [data-foundation](./data-foundation/) remain a version 0.2 archival baseline, not the source of truth for future updates. Do not edit them to make routine changes.

Only Texas is populated. Other states can use the same folder convention, but their schema, sources and import rules must be implemented and verified separately.

## Coverage as of December 16, 2026

- 165 institution directory records, including 158 labels with listings in the selected statewide inventory.
- 10,521 statewide program listing rows; 15,098 distinct institution / program / CIP / award combinations.
- Three starter detailed catalog-year programs at UTA and TCC, 42 course identities, six structured prerequisites.
- Zero audit-validated degree plans. The roster is not an exhaustive verified register of every proprietary, career, or authorized-by-certificate institution, and the statewide search does not supply exact curricula or minimum degree credit hours.

The public directory and program inventory are broader than the detailed, verified academic catalog. Missing requirements, courses, grade policies or schedules are unknown, **not** evidence that they do not apply. No data are student-specific.

## Work on the data

Python 3.10+ with no third-party dependencies, from the repository root:

```bash
# Rebuild the website's local working database from current maintained JSON
python tools/catalog_store.py build build/texas.sqlite

# Inspect data coverage, or search the generated database
python tools/catalog_store.py status
python data-foundation/data_tool.py --db build/texas.sqlite search-program "data science" --institution uta

# Run structural and migration regression tests
python -m unittest discover -s tools -p 'test_*.py' -v
```

See [Texas maintenance instructions](./states/TX/README.md) for the review and update process.

## Development status

Data foundation v0.3 — state/institution partitioned data store and reproducible database build. Website, production hosting, verified complete curricula, and automated catalog refresh are not yet implemented.

Never commit student records, transcripts, credentials, API keys, payment data or login information. Store those in a separate protected application backend. Chitranji is not affiliated with listed universities.
