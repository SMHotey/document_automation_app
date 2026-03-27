from typing import Optional

class Counterparty:
    def __init__(
            self,
            id: Optional[int] = None,
            full_name: str = "",
            short_name: str = "",
            name: str = "",  # Для обратной совместимости
            inn: str = "",
            ogrn: str = "",
            kpp: str = "",
            legal_address: str = "",
            postal_address: str = "",
            director_position: str = "",
            director_name: str = "",
            bank_name: str = "",
            bik: str = "",
            correspondent_account: str = "",
            settlement_account: str = ""
    ):
        self.id = id
        # Приоритет: full_name, затем name
        self.full_name = full_name if full_name else name
        self.short_name = short_name
        self.inn = inn
        self.ogrn = ogrn
        self.kpp = kpp
        self.legal_address = legal_address
        self.postal_address = postal_address
        self.director_position = director_position
        self.director_name = director_name
        self.bank_name = bank_name
        self.bik = bik
        self.correspondent_account = correspondent_account
        self.settlement_account = settlement_account

    @classmethod
    def from_db_row(cls, row: tuple):
        """Создание объекта из строки базы данных с поддержкой разных версий"""
        if len(row) >= 14:  # Новая версия с full_name и short_name
            return cls(
                id=row[0],
                full_name=row[1],
                short_name=row[2],
                inn=row[3],
                ogrn=row[4],
                kpp=row[5],
                legal_address=row[6],
                postal_address=row[7],
                director_position=row[8],
                director_name=row[9],
                bank_name=row[10],
                bik=row[11],
                correspondent_account=row[12],
                settlement_account=row[13]
            )
        else:  # Старая версия с name
            return cls(
                id=row[0],
                name=row[1] if len(row) > 1 else "",
                inn=row[2] if len(row) > 2 else "",
                ogrn=row[3] if len(row) > 3 else "",
                kpp=row[4] if len(row) > 4 else "",
                legal_address=row[5] if len(row) > 5 else "",
                postal_address=row[6] if len(row) > 6 else "",
                director_position=row[7] if len(row) > 7 else "",
                director_name=row[8] if len(row) > 8 else "",
                bank_name=row[9] if len(row) > 9 else "",
                bik=row[10] if len(row) > 10 else "",
                correspondent_account=row[11] if len(row) > 11 else "",
                settlement_account=row[12] if len(row) > 12 else ""
            )

    def to_dict(self):
        return {
            'id': self.id,
            'full_name': self.full_name,
            'short_name': self.short_name,
            'inn': self.inn,
            'ogrn': self.ogrn,
            'kpp': self.kpp,
            'legal_address': self.legal_address,
            'postal_address': self.postal_address,
            'director_position': self.director_position,
            'director_name': self.director_name,
            'bank_name': self.bank_name,
            'bik': self.bik,
            'correspondent_account': self.correspondent_account,
            'settlement_account': self.settlement_account
        }

    def update_from_dict(self, data: dict):
        for key, value in data.items():
            if hasattr(self, key):
                setattr(self, key, value)

    def validate(self) -> bool:
        return len(self.full_name.strip()) > 0 or len(self.inn.strip()) > 0