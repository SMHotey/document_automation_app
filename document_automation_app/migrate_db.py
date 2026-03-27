#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sqlite3
import os

def migrate_database():
    db_path = "documents.db"

    if not os.path.exists(db_path):
        print(f"База данных {db_path} не найдена, создаю новую...")
        # База будет создана при первом запуске приложения
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # Получаем список колонок
        cursor.execute("PRAGMA table_info(counterparties)")
        columns = [col[1] for col in cursor.fetchall()]

        print(f"Текущие колонки: {columns}")

        # Добавляем full_name, если её нет
        if 'full_name' not in columns:
            print("➕ Добавление колонки full_name...")
            cursor.execute("ALTER TABLE counterparties ADD COLUMN full_name TEXT")

            # Копируем данные из name в full_name
            if 'name' in columns:
                cursor.execute("UPDATE counterparties SET full_name = name WHERE full_name IS NULL")
                print("✅ Данные скопированы из name в full_name")

        # Добавляем short_name, если её нет
        if 'short_name' not in columns:
            print("➕ Добавление колонки short_name...")
            cursor.execute("ALTER TABLE counterparties ADD COLUMN short_name TEXT")

        # Создаем индексы для ускорения поиска
        print("📊 Создание индексов...")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_inn ON counterparties(inn)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_full_name ON counterparties(full_name)")

        conn.commit()
        print("✅ Миграция базы данных выполнена успешно!")

        # Выводим статистику
        cursor.execute("SELECT COUNT(*) FROM counterparties")
        count = cursor.fetchone()[0]
        print(f"📊 Всего контрагентов в базе: {count}")

    except Exception as e:
        print(f"❌ Ошибка при миграции: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    print("=" * 50)
    print("Миграция базы данных Document Automation")
    print("=" * 50)
    migrate_database()
    print("=" * 50)