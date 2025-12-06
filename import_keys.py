import os
import sqlite3

DB_NAME = "database.db"

# Папка где лежат файлы
FOLDER = "Tovari"


def import_keys():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    files = os.listdir(FOLDER)
    added_total = 0

    for file in files:
        if not file.lower().endswith(".txt"):
            continue

        product_code = file.replace(".txt", "").upper()  # например GRET20K
        path = os.path.join(FOLDER, file)

        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()

        added = 0
        for key in lines:
            key = key.strip()
            if key == "":
                continue

            cursor.execute(
                "INSERT INTO keys(product_code, key, sold) VALUES (?, ?, 0)",
                (product_code, key)
            )
            added += 1

        added_total += added
        print(f"Импортировано {added} ключей из {file} как {product_code}")

    conn.commit()
    conn.close()

    print(f"\nГотово! Всего добавлено: {added_total} ключей.")


if __name__ == "__main__":
    import_keys()