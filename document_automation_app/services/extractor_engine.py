import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from abc import ABC, abstractmethod
from collections import defaultdict

try:
    from natasha import (
        Segmenter, MorphVocab, NewsEmbedding,
        NewsMorphTagger, NewsSyntaxParser, NewsNERTagger,
        Doc
    )
    NATASHA_AVAILABLE = True
except ImportError as e:
    NATASHA_AVAILABLE = False
    print(f"Natasha не доступна: {e}")

logger = logging.getLogger(__name__)


class ExtractionStrategy(ABC):
    """Базовый класс для стратегии извлечения реквизитов"""

    def __init__(self, name: str):
        self.name = name
        self.confidence = 0.5  # Уверенность в результатах (0-1)

    @abstractmethod
    def extract(self, text: str) -> Dict[str, Any]:
        """Извлекает реквизиты из текста и возвращает словарь"""
        pass


class RegexStrategy(ExtractionStrategy):
    """Стратегия на основе регулярных выражений"""

    def __init__(self):
        super().__init__("Регулярные выражения")
        self.confidence = 0.7
        self.patterns = self._build_patterns()

    def _build_patterns(self) -> Dict[str, List[str]]:
        """Возвращает шаблоны для каждого поля"""
        return {
            'full_name': [
                r'(?:Полное наименование|Полное название)[\s:]+([А-ЯЁ][А-ЯЁа-яё\s\-\.\,"«»]+)',
                r'([А-ЯЁ][А-ЯЁа-яё\s\-\.]+(?:ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ|АКЦИОНЕРНОЕ ОБЩЕСТВО|ОТКРЫТОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО|ЗАКРЫТОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО|ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО))',
                r'(ООО|АО|ЗАО|ПАО|ОАО|ИП)\s+["«]?([А-ЯЁ][А-ЯЁа-яё\s\-\.]+)["»]?'
            ],
            'short_name': [
                r'(?:Сокращённое наименование|Сокращенное название)[\s:]+([А-ЯЁ][А-ЯЁа-яё\s\-\.\,"«»]+)',
                r'(ООО|АО|ЗАО|ПАО|ОАО|ИП)\s+["«]?([А-ЯЁ][А-ЯЁа-яё\s\-\.]+)["»]?'
            ],
            'inn': [
                r'(?:ИНН|ИНН/КПП|ИНН\s+)[\s:]*(\d{10}|\d{12})',
                r'\b(\d{10}|\d{12})\b'
            ],
            'ogrn': [
                r'(?:ОГРН|ОГРНИП)[\s:]*(\d{13}|\d{15})',
                r'\b(\d{13}|\d{15})\b'
            ],
            'kpp': [
                r'(?:КПП)[\s:]*(\d{9})',
                r'\b(\d{9})\b'
            ],
            'legal_address': [
                r'(?:Юридический адрес|Юр\. адрес|Место нахождения)[\s:]+([А-ЯЁа-яё0-9\s\-\.\,\(\)]+?)(?:\n|$)',
                r'(?:Адрес|Location)[\s:]+([А-ЯЁа-яё0-9\s\-\.\,\(\)]+)'
            ],
            'postal_address': [
                r'(?:Почтовый адрес|Почт\. адрес)[\s:]+([А-ЯЁа-яё0-9\s\-\.\,\(\)]+?)(?:\n|$)',
            ],
            'director_position': [
                r'(?:Должность|Должность руководителя)[\s:]+([А-ЯЁа-яё\s\-]+?)(?:\n|$)',
                r'(?:Генеральный директор|Директор|Президент|Исполнительный директор)'
            ],
            'director_name': [
                r'(?:Руководитель|Генеральный директор|Директор)[\s:]+([А-ЯЁ][А-ЯЁа-яё\s\-\.]+?)(?:\n|$)',
                r'(?:ФИО)[\s:]+([А-ЯЁ][А-ЯЁа-яё\s\-\.]+)',
                r'([А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.)',  # Иванов И.И.
                r'([А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+)'  # Иванов Иван Иванович
            ],
            'bank_name': [
                r'(?:Банк|Наименование банка)[\s:]+([А-ЯЁа-яё\s\-\.]+?)(?:\n|$)',
                r'([А-ЯЁа-яё\s\-]+БАНК[А-ЯЁа-яё\s\-]+)'
            ],
            'bik': [
                r'(?:БИК)[\s:]*(\d{9})',
                r'\b(\d{9})\b'
            ],
            'correspondent_account': [
                r'(?:Корр\. счет|Корреспондентский счет)[\s:]*(\d{20})',
                r'\b(301\d{17})\b'
            ],
            'settlement_account': [
                r'(?:Р/с|Расчетный счет|р/сч)[\s:]*(\d{20})',
                r'\b(40[01]\d{17})\b'
            ]
        }

    def extract(self, text: str) -> Dict[str, Any]:
        result = {}
        for field, patterns in self.patterns.items():
            value = None
            for pattern in patterns:
                matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
                if matches:
                    match = matches[-1]
                    if isinstance(match, tuple):
                        # Для полей с несколькими группами захвата
                        if field in ['full_name', 'short_name'] and len(match) == 2:
                            value = f"{match[0]} {match[1]}".strip()
                        else:
                            value = match[0] if match else None
                    else:
                        value = match
                    if value:
                        break
            if value:
                result[field] = self._clean(value)
        return result

    def _clean(self, value: str) -> str:
        """Очистка значения"""
        value = ' '.join(value.split())
        value = re.sub(r'[,:;]+$', '', value)
        return value


class NatashaStrategy(ExtractionStrategy):
    """Стратегия на основе библиотеки Natasha"""

    def __init__(self):
        super().__init__("Natasha")
        self.confidence = 0.85
        self._init_natasha()

    def _init_natasha(self):
        """Инициализация компонентов Natasha"""
        try:
            from natasha import (
                Segmenter, MorphVocab, NewsEmbedding,
                NewsMorphTagger, NewsSyntaxParser, NewsNERTagger,
                Doc
            )
            self.segmenter = Segmenter()
            self.morph_vocab = MorphVocab()
            emb = NewsEmbedding()
            self.morph_tagger = NewsMorphTagger(emb)
            self.syntax_parser = NewsSyntaxParser(emb)
            self.ner_tagger = NewsNERTagger(emb)
            self.Doc = Doc
            logger.info("Natasha инициализирована")
        except Exception as e:
            logger.error(f"Ошибка инициализации Natasha: {e}")
            self.segmenter = None
            raise

    def extract(self, text: str) -> Dict[str, Any]:
        if not self.segmenter:
            return {}

        doc = self.Doc(text)
        doc.segment(self.segmenter)
        doc.tag_morph(self.morph_tagger)
        doc.parse_syntax(self.syntax_parser)
        doc.tag_ner(self.ner_tagger)

        result = {}

        # Извлечение организаций
        orgs = []
        for span in doc.spans:
            if span.type == 'ORG':
                orgs.append(span.text)

        if orgs:
            # Берем самую длинную организацию как полное наименование
            longest = max(orgs, key=len)
            result['full_name'] = longest

            # Попробуем выделить сокращенное название
            short_match = re.search(r'(ООО|АО|ЗАО|ПАО|ОАО|ИП)\s+["«]?([^"»]+)', longest)
            if short_match:
                result['short_name'] = f"{short_match.group(1)} {short_match.group(2)}".strip()
            else:
                result['short_name'] = longest

        # Извлечение имен (руководитель)
        persons = []
        for span in doc.spans:
            if span.type == 'PER':
                persons.append(span.text)

        if persons:
            result['director_name'] = persons[0]

        # Для остальных полей используем регулярные выражения
        regex = RegexStrategy()
        regex_results = regex.extract(text)

        # Копируем поля, которые не были найдены Natasha
        for key in ['inn', 'ogrn', 'kpp', 'legal_address', 'postal_address',
                    'director_position', 'bank_name', 'bik',
                    'correspondent_account', 'settlement_account']:
            if key in regex_results and key not in result:
                result[key] = regex_results[key]

        return result


class DaDataStrategy(ExtractionStrategy):
    """Стратегия на основе API DaData (требуется ключ)"""

    def __init__(self, api_key: str = ""):
        super().__init__("DaData")
        self.api_key = api_key
        self.confidence = 0.95
        self._check_api()

    def _check_api(self):
        if not self.api_key:
            self.confidence = 0.0
            logger.warning("DaData API ключ не указан")

    def extract(self, text: str) -> Dict[str, Any]:
        if not self.api_key:
            return {}

        try:
            import requests
        except ImportError:
            logger.error("requests не установлен")
            return {}

        # Ищем в тексте ИНН для точного поиска
        inn_match = re.search(r'\b(\d{10}|\d{12})\b', text)
        if not inn_match:
            return {}

        inn = inn_match.group(1)

        # Запрос к DaData по ИНН
        url = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {"query": inn}

        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                suggestions = data.get("suggestions", [])
                if suggestions:
                    party = suggestions[0].get("data", {})
                    result = {}

                    # Названия
                    result['full_name'] = party.get("name", {}).get("full_with_opf", "")
                    result['short_name'] = party.get("name", {}).get("short_with_opf", "")

                    # Коды
                    result['inn'] = party.get("inn", "")
                    result['ogrn'] = party.get("ogrn", "")
                    result['kpp'] = party.get("kpp", "")

                    # Адрес
                    address = party.get("address", {})
                    result['legal_address'] = address.get("value", "")
                    result['postal_address'] = address.get("value", "")

                    # Руководитель
                    management = party.get("management", {})
                    if management:
                        result['director_name'] = management.get("name", "")
                        result['director_position'] = management.get("post", "")

                    return result
        except Exception as e:
            logger.error(f"Ошибка DaData API: {e}")

        return {}


class ExtractionResult:
    """Результат извлечения одной стратегией"""

    def __init__(self, data: Dict[str, Any], strategy: ExtractionStrategy):
        self.data = data
        self.strategy = strategy


class MultiStrategyExtractor:
    """Управляет несколькими стратегиями и сравнивает результаты"""

    def __init__(self, strategies: List[ExtractionStrategy]):
        self.strategies = strategies
        self.results: List[ExtractionResult] = []

    def extract(self, text: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Запускает все стратегии и возвращает:
        - объединённый словарь с лучшими значениями
        - список конфликтов (какие поля различаются)
        """
        self.results = []
        for strategy in self.strategies:
            data = strategy.extract(text)
            self.results.append(ExtractionResult(data, strategy))

        # Собираем все ключи
        all_keys = set()
        for r in self.results:
            all_keys.update(r.data.keys())

        final_data = {}
        conflicts = []

        for key in all_keys:
            values = []
            for r in self.results:
                if key in r.data:
                    values.append({
                        'value': r.data[key],
                        'strategy': r.strategy.name,
                        'confidence': r.strategy.confidence
                    })

            if not values:
                continue

            # Если есть DaData, отдаём приоритет ей
            dadata_value = next((v for v in values if v['strategy'] == "DaData"), None)
            if dadata_value and dadata_value['value']:
                final_data[key] = dadata_value['value']
            else:
                # Иначе берём значение с наивысшей уверенностью
                best = max(values, key=lambda x: x['confidence'])
                final_data[key] = best['value']

            # Проверяем конфликты: если значения различаются
            unique_vals = set(v['value'] for v in values if v['value'])
            if len(unique_vals) > 1:
                conflicts.append({
                    "field": key,
                    "values": {v['strategy']: v['value'] for v in values if v['value']}
                })

        return final_data, conflicts

    def get_strategy_results(self) -> List[ExtractionResult]:
        return self.results