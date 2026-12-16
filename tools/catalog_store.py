#!/usr/bin/env python3
"""Partition Texas public academic data into reviewable JSON; rebuild SQLite from it.

Each state's SQLite schema is state-specific. This command supports Texas now.
Never include a student transcript, identity, credential or other private data.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sqlite3
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "data-foundation"
TABLES = (
    "sources", "source_observations", "institutions", "institution_aliases",
    "coverage", "catalog_editions", "programs", "program_versions",
    "courses", "course_versions", "requirement_groups", "requirement_courses",
    "prerequisite_rules", "grading_policy_versions", "grade_values", "policy_versions",
    "terms", "course_offerings", "transfer_equivalencies", "inventory_snapshots",
    "inventory_institutions", "inventory_program_listings", "inventory_awards",
    "inventory_footnotes", "registry_snapshots", "registry_records",
    "federal_completion_snapshots", "federal_cip_codes", "federal_award_levels",
    "federal_completion_records", "catalog_page_index", "minimum_credit_snapshots", "minimum_credit_records", "report_selector_index",
)

def safe(value):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", value):
        raise ValueError(f"Unsafe path identifier: {value}")
    return value

def read_rows(db, table):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return []
    return [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]

def write_partition(path, tables):
    """One row per line keeps diffs manageable, even for large program inventories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pieces = ['{', '  "format_version": 1,', '  "tables": {']
    present = [(t, rows) for t, rows in tables.items() if rows]
    for i, (table, rows) in enumerate(present):
        pieces.append(f"    {json.dumps(table)}: [")
        for j, row in enumerate(rows):
            pieces.append("      " + json.dumps(row, ensure_ascii=False, separators=(",", ":")) + ("," if j < len(rows)-1 else ""))
        pieces.append("    ]" + ("," if i < len(present)-1 else ""))
    pieces.extend(["  }", "}", ""])
    path.write_text("\n".join(pieces), encoding="utf-8")

def export_state(db_path, state_dir):
    """One-time migration or explicit export into an EMPTY destination."""
    if not db_path.is_file():
        raise ValueError("Input database not found")
    if state_dir.exists() and any(state_dir.iterdir()):
        raise ValueError("Refusing to overwrite existing state data; export to an empty review directory")
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    try:
        data = {t: read_rows(db, t) for t in TABLES}
    finally:
        db.close()
    def index(table, key="id"):
        return {r[key]: r for r in data[table]}
    institutions = index("institutions")
    catalogs = index("catalog_editions")
    programs = index("programs")
    versions = index("program_versions")
    courses = index("courses")
    course_versions = index("course_versions")
    req_groups = index("requirement_groups")
    grades = index("grading_policy_versions")
    inv_inst = index("inventory_institutions")
    inv_list = index("inventory_program_listings")
    parts = defaultdict(lambda: defaultdict(list))
    def inst(i):
        if i not in institutions:
            raise ValueError("Unknown institution: " + str(i))
        return Path("institutions") / safe(i)
    def cat(c):
        a = catalogs[c]
        return inst(a["institution_id"]) / "catalogs" / f'{a["start_year"]}-{a["end_year"]}' / safe(c)
    def program(p):
        a = programs[p]
        return inst(a["institution_id"]) / "programs" / safe(p)
    def version(v):
        a = versions[v]
        c = catalogs[a["catalog_id"]]
        return program(a["program_id"]) / "catalogs" / f'{c["start_year"]}-{c["end_year"]}' / safe(a["catalog_id"]) / f'revision-{a["revision"]}.json'
    def partition(t, r):
        if t in ("sources", "source_observations", "inventory_snapshots", "inventory_footnotes"):
            return Path("state.json")
        if t in ("registry_snapshots", "federal_completion_snapshots", "federal_cip_codes", "federal_award_levels"):
            return Path("registry") / "metadata.json"
        if t == "registry_records":
            return (inst(r["institution_id"]) / "registry.json" if r["institution_id"] else Path("registry") / "unmatched-or-inactive.json")
        if t == "federal_completion_records":
            return (inst(r["institution_id"]) / "federal-completions.json" if r["institution_id"] else Path("registry") / "unmatched-completions.json")
        if t == "report_selector_index":
            return inst(r["institution_id"]) / "report-selector.json" if r["institution_id"] else Path("registry") / "report-selector-unmatched.json"
        if t in ("minimum_credit_snapshots", "minimum_credit_records"):
            return inst(r["institution_id"]) / "minimum-credit-inventory.json"
        if t == "catalog_page_index":
            return cat(r["catalog_id"]) / "page-index.json"
        if t == "institutions":
            if r["state"] != "TX":
                raise ValueError("Only Texas schema is supported")
            return inst(r["id"]) / "institution.json"
        if t in ("institution_aliases", "coverage"):
            return inst(r["institution_id"]) / "institution.json"
        if t == "inventory_institutions":
            return inst(r["institution_id"]) / "program-inventory.json"
        if t == "inventory_program_listings":
            a = inv_inst[r["inventory_institution_id"]]
            return inst(a["institution_id"]) / "program-inventory.json"
        if t == "inventory_awards":
            a = inv_list[r["listing_id"]]
            return inst(inv_inst[a["inventory_institution_id"]]["institution_id"]) / "program-inventory.json"
        if t == "catalog_editions":
            return cat(r["id"]) / "catalog.json"
        if t == "programs":
            return program(r["id"]) / "program.json"
        if t == "program_versions":
            return version(r["id"])
        if t == "requirement_groups":
            return version(r["program_version_id"])
        if t == "requirement_courses":
            return version(req_groups[r["group_id"]]["program_version_id"])
        if t == "courses":
            return inst(r["institution_id"]) / "courses.json"
        if t == "course_versions":
            return cat(r["catalog_id"]) / "courses.json"
        if t == "prerequisite_rules":
            return cat(course_versions[r["course_version_id"]]["catalog_id"]) / "courses.json"
        if t == "grading_policy_versions":
            return cat(r["catalog_id"]) / "grading.json"
        if t == "grade_values":
            return cat(grades[r["policy_id"]]["catalog_id"]) / "grading.json"
        if t == "policy_versions":
            if r["scope"] == "state":
                return Path("state.json")
            return (cat(r["catalog_id"]) if r["catalog_id"] else inst(r["institution_id"])) / "policies.json"
        if t == "transfer_equivalencies":
            return inst(r["receiving_institution_id"]) / "transfer.json"
        if t == "terms":
            return inst(r["institution_id"]) / "terms.json"
        if t == "course_offerings":
            return inst(courses[course_versions[r["course_version_id"]]["course_id"]]["institution_id"]) / "offerings.json"
        raise ValueError("Unsupported table " + t)
    for t, rows in data.items():
        for row in rows:
            parts[partition(t, row)][t].append(row)
    for rel, tables in parts.items():
        write_partition(state_dir / rel, tables)
    return len(parts)

def collect(state_dir):
    if not (state_dir / "state.json").is_file():
        raise ValueError("State metadata missing")
    partitions = sorted(state_dir.rglob("*.json"))
    data = {t: [] for t in TABLES}
    for p in partitions:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if obj.get("format_version") != 1 or not isinstance(obj.get("tables"), dict):
            raise ValueError("Invalid partition: " + str(p))
        for t, rows in obj["tables"].items():
            if t not in data or not isinstance(rows, list):
                raise ValueError(f"Invalid table {t} in {p}")
            data[t].extend(rows)
    return data

def build_state(state_dir, out, schema_dir=SCHEMA, force=False):
    """Atomic rebuild, preserving foreign keys and every original relational row."""
    if out.exists() and not force:
        raise ValueError("Output exists; pass --force only for a disposable generated database")
    data = collect(state_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        tmp = Path(temp) / "catalog.sqlite"
        db = sqlite3.connect(tmp)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript((schema_dir / "schema.sql").read_text())
            db.executescript((schema_dir / "inventory_schema.sql").read_text())
            db.executescript((schema_dir / "registry_schema.sql").read_text())
            db.execute("BEGIN")
            db.execute("PRAGMA defer_foreign_keys=ON")
            for t in TABLES:
                columns = [a[1] for a in db.execute(f"PRAGMA table_info({t})")]
                rows = data[t]
                # Self-referencing groups must be inserted parents first for schema triggers.
                if t == "requirement_groups":
                    by_id = {r["id"]: r for r in rows}
                    def depth(r, seen=frozenset()):
                        if r["id"] in seen:
                            raise ValueError("Requirement group cycle")
                        parent = r["parent_group_id"]
                        return 0 if parent is None else 1 + depth(by_id[parent], seen | {r["id"]})
                    rows = sorted(rows, key=depth)
                for row in rows:
                    if set(row) != set(columns):
                        raise ValueError(f"Unexpected columns for {t}: {set(row) ^ set(columns)}")
                db.executemany(f'INSERT INTO {t} ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})',
                               ([row[c] for c in columns] for row in rows))
            if db.execute("PRAGMA foreign_key_check").fetchall():
                raise ValueError("Foreign-key violations")
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("SQLite integrity error")
            db.commit()
        finally:
            db.close()
        tmp.replace(out)
    return {t: len(rows) for t, rows in data.items()}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir", type=Path, default=ROOT/"states"/"TX")
    p.add_argument("--schema-dir", type=Path, default=SCHEMA)
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export"); e.add_argument("db", type=Path)
    b = sub.add_parser("build"); b.add_argument("db", type=Path); b.add_argument("--force", action="store_true")
    sub.add_parser("status")
    args = p.parse_args()
    if args.command == "export":
        result = {"partitions": export_state(args.db, args.state_dir)}
    elif args.command == "build":
        result = build_state(args.state_dir, args.db, args.schema_dir, args.force)
    else:
        result = {t: len(rows) for t, rows in collect(args.state_dir).items()}
    print(json.dumps(result, indent=2))
if __name__ == "__main__":
    main()
