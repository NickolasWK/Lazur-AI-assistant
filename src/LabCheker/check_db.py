import sqlite3

from app.database.session import DB_PATH


def main():
    if not DB_PATH.exists():
        print(f"База данных не найдена: {DB_PATH}")
        return

    with sqlite3.connect(DB_PATH) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()

        print(f"БАЗА: {DB_PATH}")
        print("ТАБЛИЦЫ БАЗЫ:")
        for table in tables:
            print("-", table[0])

        print("\nВНЕШНИЕ КЛЮЧИ:")
        for table in ["criteria", "student_works", "evaluations", "evaluation_results"]:
            if any(t[0] == table for t in tables):
                keys = connection.execute(
                    f"PRAGMA foreign_key_list({table})"
                ).fetchall()
                print(f"\n{table}:")
                for key in keys:
                    print(key)


if __name__ == "__main__":
    main()