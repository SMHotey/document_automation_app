from typing import Optional


class Document:
    def __init__(
            self,
            id: Optional[int] = None,
            counterparty_id: Optional[int] = None,
            template_id: Optional[int] = None,
            output_file_path: str = "",
            generated_at: Optional[str] = None
    ):
        self.id = id
        self.counterparty_id = counterparty_id
        self.template_id = template_id
        self.output_file_path = output_file_path
        self.generated_at = generated_at

    @classmethod
    def from_db_row(cls, row: tuple):
        """Создание объекта из строки базы данных"""
        return cls(
            id=row[0],
            counterparty_id=row[1],
            template_id=row[2],
            output_file_path=row[3],
            generated_at=row[4]
        )

    def to_dict(self):
        """Преобразование в словарь"""
        return {
            'id': self.id,
            'counterparty_id': self.counterparty_id,
            'template_id': self.template_id,
            'output_file_path': self.output_file_path,
            'generated_at': self.generated_at
        }