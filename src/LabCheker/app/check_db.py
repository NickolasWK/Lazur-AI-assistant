import sqlite3
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

databases = [
    PROJECT_DIR / "labchecker.db",
    PROJECT_DIR / "skeleton" / "data" / "demo.db"
]

for db_path in databases:
    print(f"\n{'=' * 50}")
    print(f"БАЗА: {db_path}")

    if not db_path.exists():
        print("Файл не найден")
        continue

    connection = sqlite3.connect(db_path)

    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()

    print("ТАБЛИЦЫ:")
    for table in tables:
        print(" -", table[0])

    for table in ["criteria", "student_works", "evaluations", "evaluation_results"]:
        if any(t[0] == table for t in tables):
            keys = connection.execute(
                f"PRAGMA foreign_key_list({table})"
            ).fetchall()
            print(f"\nВнешние ключи {table}:")
            for key in keys:
                print(" ", key)

    connection.close()