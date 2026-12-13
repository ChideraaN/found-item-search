"""Load the synthetic bag reports (fields CSV + description JSON files) into bag_reports.

Usage:
    uv run python scripts/load_bag_reports.py data/synthetic_bag_fields.csv data/bag_descriptions

Connects with the PG* settings in your .env (the same ones the app uses).
Safe to run more than once: rows whose report_id already exists are skipped.
"""

import csv
import json
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql

FIELDS = [
    "report_id",
    "colour",
    "bag_form",
    "shell",
    "brand",
    "weight_kg",
    "bag_description",
]


def blank_to_none(value: str) -> str | None:
    value = value.strip()
    return value or None


def load_descriptions(folder: Path) -> dict[str, str]:
    descriptions: dict[str, str] = {}
    for path in sorted(folder.glob("*.json")):
        for item in json.loads(path.read_text()):
            descriptions[item["report_id"]] = item["description"]
    return descriptions


def build_rows(fields_csv: Path, descriptions: dict[str, str]) -> list[tuple]:
    rows = []
    missing = []
    with fields_csv.open(newline="") as f:
        for row in csv.DictReader(f):
            report_id = row["report_id"]
            description = descriptions.get(report_id)
            if description is None:
                missing.append(report_id)
                continue
            weight = blank_to_none(row["weight_kg"])
            rows.append(
                (
                    report_id,
                    row["colour"].strip(),
                    row["bag_form"].strip(),
                    blank_to_none(row["shell"]),
                    blank_to_none(row["brand"]),
                    float(weight) if weight is not None else None,
                    description.strip(),
                )
            )
    if missing:
        sys.exit(
            f"{len(missing)} rows have no description, e.g. {missing[:5]}. Nothing loaded."
        )
    return rows


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    fields_csv, descriptions_folder = Path(sys.argv[1]), Path(sys.argv[2])

    load_dotenv()
    descriptions = load_descriptions(descriptions_folder)
    rows = build_rows(fields_csv, descriptions)

    insert = sql.SQL(
        "INSERT INTO bag_reports ({fields}) "
        "VALUES ({placeholders}) "
        "ON CONFLICT (report_id) DO NOTHING"
    ).format(
        fields=sql.SQL(", ").join(sql.Identifier(field) for field in FIELDS),
        placeholders=sql.SQL(", ").join(sql.Placeholder() for _ in FIELDS),
    )

    with psycopg.connect() as conn, conn.cursor() as cur:
        cur.executemany(insert, rows)
        cur.execute("SELECT count(*) FROM bag_reports WHERE report_id LIKE 'SYN-%%'")
        synthetic_row = cur.fetchone()
        if synthetic_row is None:
            raise RuntimeError("Failed to count synthetic reports")
        synthetic = synthetic_row[0]
        cur.execute(
            "SELECT count(*) FROM bag_reports "
            "WHERE report_id LIKE 'SYN-%%' AND bag_description IS NULL"
        )
        no_description_row = cur.fetchone()
        if no_description_row is None:
            raise RuntimeError("Failed to count reports without descriptions")
        no_description = no_description_row[0]

    print(
        f"Prepared {len(rows)} rows. Synthetic rows in table: {synthetic}. "
        f"Without description: {no_description}."
    )


if __name__ == "__main__":
    main()
