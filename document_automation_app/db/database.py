import sqlite3
from datetime import datetime
from typing import List, Optional

class DatabaseManager:
    def __init__(self, db_path: str = "documents.db"):
        self.db_path = db_path
        self.init_database()

    def init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS counterparties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                short_name TEXT,
                inn TEXT,
                ogrn TEXT,
                kpp TEXT,
                legal_address TEXT,
                postal_address TEXT,
                director_position TEXT,
                director_name TEXT,
                bank_name TEXT,
                bik TEXT,
                correspondent_account TEXT,
                settlement_account TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                file_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                counterparty_id INTEGER,
                template_id INTEGER,
                output_file_path TEXT NOT NULL,
                generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (counterparty_id) REFERENCES counterparties(id),
                FOREIGN KEY (template_id) REFERENCES templates(id)
            )
        ''')

        conn.commit()
        conn.close()

    def execute_query(self, query: str, params: tuple = ()):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, params)
        result = cursor.fetchall()
        conn.commit()
        conn.close()
        return result

    def get_counterparties(self, search_term: str = "") -> List[tuple]:
        """Получение списка контрагентов с поддержкой разных версий БД"""
        try:
            if search_term:
                query = """
                    SELECT id, full_name, short_name, inn, ogrn, kpp, legal_address, postal_address,
                           director_position, director_name, bank_name, bik,
                           correspondent_account, settlement_account
                    FROM counterparties 
                    WHERE full_name LIKE ? OR short_name LIKE ? OR inn LIKE ? OR ogrn LIKE ?
                    ORDER BY created_at DESC
                """
                term = f"%{search_term}%"
                return self.execute_query(query, (term, term, term, term))
            else:
                query = """
                    SELECT id, full_name, short_name, inn, ogrn, kpp, legal_address, postal_address,
                           director_position, director_name, bank_name, bik,
                           correspondent_account, settlement_account
                    FROM counterparties ORDER BY created_at DESC
                """
                return self.execute_query(query)
        except sqlite3.OperationalError:
            # Если колонок нет, используем старую схему
            if search_term:
                query = """
                    SELECT id, name, inn, ogrn, kpp, legal_address, postal_address,
                           director_position, director_name, bank_name, bik,
                           correspondent_account, settlement_account
                    FROM counterparties 
                    WHERE name LIKE ? OR inn LIKE ? OR ogrn LIKE ?
                    ORDER BY created_at DESC
                """
                term = f"%{search_term}%"
                return self.execute_query(query, (term, term, term))
            else:
                query = """
                    SELECT id, name, inn, ogrn, kpp, legal_address, postal_address,
                           director_position, director_name, bank_name, bik,
                           correspondent_account, settlement_account
                    FROM counterparties ORDER BY created_at DESC
                """
                return self.execute_query(query)

    def get_counterparty_by_id(self, counterparty_id: int) -> Optional[tuple]:
        query = "SELECT * FROM counterparties WHERE id = ?"
        results = self.execute_query(query, (counterparty_id,))
        return results[0] if results else None

    def find_counterparty_by_inn(self, inn: str) -> Optional[tuple]:
        query = "SELECT id FROM counterparties WHERE inn = ?"
        results = self.execute_query(query, (inn,))
        return results[0] if results else None

    def add_counterparty(self, data: dict) -> int:
        query = """
            INSERT INTO counterparties (
                name, full_name, short_name, inn, ogrn, kpp, legal_address, postal_address,
                director_position, director_name, bank_name, bik,
                correspondent_account, settlement_account
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        full_name = data.get('full_name', '')
        short_name = data.get('short_name', '')
        # Для обратной совместимости name = full_name
        name_val = full_name if full_name else short_name

        params = (
            name_val,
            full_name,
            short_name,
            data.get('inn', ''),
            data.get('ogrn', ''),
            data.get('kpp', ''),
            data.get('legal_address', ''),
            data.get('postal_address', ''),
            data.get('director_position', ''),
            data.get('director_name', ''),
            data.get('bank_name', ''),
            data.get('bik', ''),
            data.get('correspondent_account', ''),
            data.get('settlement_account', '')
        )
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, params)
        counterparty_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return counterparty_id

    def update_counterparty(self, counterparty_id: int, data: dict):
        query = """
            UPDATE counterparties SET
                name = ?, full_name = ?, short_name = ?, inn = ?, ogrn = ?, kpp = ?, legal_address = ?,
                postal_address = ?, director_position = ?, director_name = ?,
                bank_name = ?, bik = ?, correspondent_account = ?,
                settlement_account = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """
        full_name = data.get('full_name', '')
        short_name = data.get('short_name', '')
        name_val = full_name if full_name else short_name

        params = (
            name_val,
            full_name,
            short_name,
            data.get('inn', ''),
            data.get('ogrn', ''),
            data.get('kpp', ''),
            data.get('legal_address', ''),
            data.get('postal_address', ''),
            data.get('director_position', ''),
            data.get('director_name', ''),
            data.get('bank_name', ''),
            data.get('bik', ''),
            data.get('correspondent_account', ''),
            data.get('settlement_account', ''),
            counterparty_id
        )
        self.execute_query(query, params)


    def delete_counterparty(self, counterparty_id: int):
        query = "DELETE FROM counterparties WHERE id = ?"
        self.execute_query(query, (counterparty_id,))

    def get_templates(self, search_term: str = "") -> List[tuple]:
        if search_term:
            query = """
                SELECT id, name, description, file_path
                FROM templates 
                WHERE name LIKE ? OR description LIKE ?
                ORDER BY created_at DESC
            """
            term = f"%{search_term}%"
            return self.execute_query(query, (term, term))
        else:
            query = "SELECT id, name, description, file_path FROM templates ORDER BY created_at DESC"
            return self.execute_query(query)

    def get_template_by_id(self, template_id: int) -> Optional[tuple]:
        query = "SELECT id, name, description, file_path FROM templates WHERE id = ?"
        results = self.execute_query(query, (template_id,))
        return results[0] if results else None

    def add_template(self, name: str, description: str, file_path: str) -> int:
        query = """
            INSERT INTO templates (name, description, file_path)
            VALUES (?, ?, ?)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, (name, description, file_path))
        template_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return template_id

    def update_template(self, template_id: int, name: str, description: str, file_path: str):
        query = """
            UPDATE templates SET
                name = ?, description = ?, file_path = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """
        self.execute_query(query, (name, description, file_path, template_id))

    def delete_template(self, template_id: int):
        query = "DELETE FROM templates WHERE id = ?"
        self.execute_query(query, (template_id,))

    def get_documents(self, counterparty_id: int = None, template_id: int = None) -> List[tuple]:
        query = """
            SELECT d.id, d.counterparty_id, d.template_id, d.output_file_path, d.generated_at,
                   c.full_name, t.name
            FROM documents d
            LEFT JOIN counterparties c ON d.counterparty_id = c.id
            LEFT JOIN templates t ON d.template_id = t.id
        """
        conditions = []
        params = []
        if counterparty_id:
            conditions.append("d.counterparty_id = ?")
            params.append(counterparty_id)
        if template_id:
            conditions.append("d.template_id = ?")
            params.append(template_id)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY d.generated_at DESC"

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, params)
        results = cursor.fetchall()
        conn.close()
        return results

    def add_document(self, counterparty_id: int, template_id: int, output_file_path: str) -> int:
        query = """
            INSERT INTO documents (counterparty_id, template_id, output_file_path)
            VALUES (?, ?, ?)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, (counterparty_id, template_id, output_file_path))
        document_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return document_id