import sqlite3

connection = sqlite3.connect("data/demo.db")

tables = connection.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall()

print("ТАБЛИЦЫ БАЗЫ:")
for table in tables:
    print("-", table[0])

print("\nВНЕШНИЕ КЛЮЧИ:")
for table in ["criteria", "student_works", "evaluations", "evaluation_results"]:
    keys = connection.execute(
        f"PRAGMA foreign_key_list({table})"
    ).fetchall()

    print(f"\n{table}:")
    for key in keys:
        print(key)

connection.close()