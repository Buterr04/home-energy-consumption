import argparse
import json
from pathlib import Path

from app.database import SessionLocal
from app.scripts.paths import find_default_dataset
from app.services import datasources
from app.services.imports import import_csv_file


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import household electricity readings from CSV."
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=None,
        help="Path to household_electricity_consumption.csv.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the CSV without writing to the database.",
    )
    parser.add_argument(
        "--new-source",
        default=None,
        metavar="NAME",
        help=(
            "Import into a brand new SQLite data source with this name "
            "instead of the default database. The new database only contains "
            "the admin account."
        ),
    )
    args = parser.parse_args()

    path = args.path or find_default_dataset()
    if path is None:
        raise SystemExit(
            "Dataset not found. Pass --path or set DATASET_PATH."
        )

    if args.new_source and not args.dry_run:
        source, result = datasources.create_source_from_csv(
            name=args.new_source,
            filename=path.name,
            raw_content=path.read_bytes(),
            created_by="cli",
        )
        print(
            json.dumps(
                {
                    "data_source": source.id,
                    "data_source_name": source.name,
                    "database": str(source.path),
                    "import": result,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    db = SessionLocal()
    try:
        result = import_csv_file(db, path, dry_run=args.dry_run)
        db.commit()
        print(result)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
