import os
import re
import logging
from typing import Dict, Any, List, Optional

# Импорты для извлечения текста
import pdfplumber
from PIL import Image
import pytesseract
import pandas as pd
from docx import Document as DocxDocument

from services.extractor_engine import (
    RegexStrategy, NatashaStrategy, DaDataStrategy,
    MultiStrategyExtractor, ExtractionResult
)

logger = logging.getLogger(__name__)


class RequisitesExtractor:
    """Главный класс для извлечения реквизитов с поддержкой нескольких стратегий"""

    def __init__(self, dadata_api_key: str = ""):
        self.dadata_api_key = dadata_api_key
        self.last_conflicts = []
        self._init_strategies()

    def _init_strategies(self):
        """Инициализирует стратегии извлечения"""
        strategies = []

        # Регулярные выражения (всегда доступны)
        strategies.append(RegexStrategy())

        # Natasha (если установлена)
        try:
            strategies.append(NatashaStrategy())
        except Exception as e:
            logger.warning(f"Natasha не доступна: {e}")

        # DaData (если есть ключ)
        if self.dadata_api_key:
            strategies.append(DaDataStrategy(self.dadata_api_key))

        self.extractor = MultiStrategyExtractor(strategies)
        logger.info(f"Инициализировано {len(strategies)} стратегий извлечения")

    def extract_from_file(self, file_path: str) -> Dict[str, Any]:
        """
        Извлечение реквизитов из файла

        Args:
            file_path: путь к файлу

        Returns:
            словарь с извлечёнными реквизитами
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Файл не найден: {file_path}")

        # Извлекаем текст
        text = self._extract_text(file_path)
        if not text:
            raise ValueError("Не удалось извлечь текст из файла")

        logger.info(f"Извлечен текст из {file_path}, длина: {len(text)} символов")

        # Извлекаем реквизиты
        data, conflicts = self.extractor.extract(text)
        self.last_conflicts = conflicts

        if conflicts:
            logger.warning(f"Обнаружены конфликты при извлечении: {len(conflicts)} полей")
            for conflict in conflicts:
                logger.debug(f"Конфликт в поле {conflict['field']}: {conflict['values']}")

        # Очищаем данные
        data = self._clean_data(data)

        return data

    def get_conflicts(self) -> List[Dict[str, Any]]:
        """Возвращает список конфликтов после последнего извлечения"""
        return self.last_conflicts

    def get_strategy_results(self) -> List[ExtractionResult]:
        """Возвращает результаты всех стратегий"""
        return self.extractor.get_strategy_results()

    def _extract_text(self, file_path: str) -> str:
        """Извлечение текста из файла в зависимости от формата"""
        ext = file_path.lower().split('.')[-1]
        text = ""

        try:
            if ext in ['jpg', 'jpeg', 'png', 'bmp', 'tiff']:
                text = self._extract_from_image(file_path)

            elif ext == 'pdf':
                text = self._extract_from_pdf(file_path)

            elif ext in ['xlsx', 'xls']:
                text = self._extract_from_excel(file_path)

            elif ext == 'docx':
                text = self._extract_from_docx(file_path)

            elif ext == 'txt':
                text = self._extract_from_txt(file_path)

            else:
                raise ValueError(f"Неподдерживаемый формат: {ext}")

        except Exception as e:
            logger.error(f"Ошибка извлечения текста из {file_path}: {e}", exc_info=True)
            raise

        return text

    def _extract_from_image(self, file_path: str) -> str:
        """Извлечение из изображения через OCR"""
        try:
            image = Image.open(file_path)
            # Увеличиваем размер для лучшего распознавания
            if image.width < 1000:
                new_size = (image.width * 2, image.height * 2)
                image = image.resize(new_size, Image.Resampling.LANCZOS)
            text = pytesseract.image_to_string(image, lang='rus')
            return text
        except Exception as e:
            logger.error(f"Ошибка OCR: {e}")
            return ""

    def _extract_from_pdf(self, file_path: str) -> str:
        """Извлечение из PDF (с поддержкой OCR для сканов)"""
        text = ""
        try:
            with pdfplumber.open(file_path) as pdf:
                for i, page in enumerate(pdf.pages):
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
                    else:
                        # Пробуем OCR для сканированных страниц
                        try:
                            from pdf2image import convert_from_path
                            images = convert_from_path(
                                file_path,
                                first_page=i + 1,
                                last_page=i + 1,
                                dpi=300
                            )
                            for img in images:
                                text += pytesseract.image_to_string(img, lang='rus') + "\n"
                        except ImportError:
                            logger.warning("pdf2image не установлен, OCR для сканов недоступен")
                        except Exception as e:
                            logger.error(f"Ошибка OCR для страницы {i + 1}: {e}")
            return text
        except Exception as e:
            logger.error(f"Ошибка при извлечении из PDF: {e}")
            return ""

    def _extract_from_excel(self, file_path: str) -> str:
        """Извлечение из Excel"""
        try:
            df = pd.read_excel(file_path, dtype=str)
            text = " ".join(df.astype(str).values.flatten())
            return text
        except Exception as e:
            logger.error(f"Ошибка при извлечении из Excel: {e}")
            return ""

    def _extract_from_docx(self, file_path: str) -> str:
        """Извлечение из DOCX"""
        try:
            doc = DocxDocument(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                if paragraph.text:
                    text += paragraph.text + "\n"
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text:
                            text += cell.text + " "
            return text
        except Exception as e:
            logger.error(f"Ошибка при извлечении из DOCX: {e}")
            return ""

    def _extract_from_txt(self, file_path: str) -> str:
        """Извлечение из TXT"""
        encodings = ['utf-8', 'cp1251', 'latin-1']
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError(f"Не удалось прочитать файл в кодировках {encodings}")

    def _clean_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Очистка и нормализация данных"""
        cleaned = {}

        for key, value in data.items():
            if not value:
                cleaned[key] = ""
                continue

            # Удаляем лишние пробелы
            value = ' '.join(value.split())

            # Удаляем двоеточия, запятые в конце
            value = re.sub(r'[,:;]+$', '', value)

            # Нормализация ИНН/ОГРН/КПП (только цифры)
            if key in ['inn', 'ogrn', 'kpp', 'bik']:
                value = re.sub(r'\D', '', value)

            # Нормализация счетов (только цифры)
            if key in ['correspondent_account', 'settlement_account']:
                value = re.sub(r'\D', '', value)

            cleaned[key] = value

        return cleaned


# Пример использования
if __name__ == "__main__":
    import sys

    # Настройка логирования
    logging.basicConfig(level=logging.INFO)

    # Создаём экстрактор
    extractor = RequisitesExtractor()

    # Если передан аргумент командной строки - обрабатываем файл
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        try:
            data = extractor.extract_from_file(file_path)
            print("\n=== ИЗВЛЕЧЁННЫЕ РЕКВИЗИТЫ ===\n")
            for key, value in data.items():
                print(f"{key}: {value}")

            conflicts = extractor.get_conflicts()
            if conflicts:
                print("\n=== КОНФЛИКТЫ ===\n")
                for conflict in conflicts:
                    print(f"Поле '{conflict['field']}':")
                    for strategy, value in conflict['values'].items():
                        print(f"  {strategy}: {value}")
        except Exception as e:
            print(f"Ошибка: {e}")