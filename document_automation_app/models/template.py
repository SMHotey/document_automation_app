from typing import Optional


class Template:
    def __init__(
            self,
            id: Optional[int] = None,
            name: str = "",
            description: str = "",
            file_path: str = ""
    ):
        self.id = id
        self.name = name
        self.description = description
        self.file_path = file_path

    @classmethod
    def from_db_row(cls, row: tuple):
        """Создание объекта из строки базы данных"""
        return cls(
            id=row[0],
            name=row[1],
            description=row[2],
            file_path=row[3]
        )

    def to_dict(self):
        """Преобразование в словарь"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'file_path': self.file_path
        }

    def validate(self) -> bool:
        """Валидация данных шаблона"""
        return len(self.name.strip()) > 0 and len(self.file_path.strip()) > 0