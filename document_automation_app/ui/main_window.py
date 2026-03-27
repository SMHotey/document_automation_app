import os
import sys
from typing import Dict, Any, List, Optional
from datetime import datetime
from functools import partial

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QPushButton, QLineEdit, QTextEdit, QLabel, QListWidget,
    QListWidgetItem, QFileDialog, QMessageBox, QProgressBar,
    QGroupBox, QFormLayout, QComboBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QSplitter, QFrame,
    QDialog, QDialogButtonBox, QInputDialog, QApplication
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QIcon, QFont

from models.counterparty import Counterparty
from models.template import Template
from models.document import Document
from models.fields import FIELDS, FIELDS_DICT
from services.extractor import RequisitesExtractor
from services.docx_generator import DocumentGenerator
from ui.theme_manager import ThemeManager
from ui.template_editor import TemplateEditor

import logging

logger = logging.getLogger(__name__)


class ProcessingThread(QThread):
    """Поток для обработки файла без блокировки UI"""
    progress_signal = pyqtSignal(int, str)  # (value, status_message)
    result_signal = pyqtSignal(object, str)  # (data, error_message)

    def __init__(self, file_path: str, extractor: RequisitesExtractor):
        super().__init__()
        self.file_path = file_path
        self.extractor = extractor

    def run(self):
        try:
            self.progress_signal.emit(10, "Анализ файла...")
            self.progress_signal.emit(30, "Извлечение текста...")
            data = self.extractor.extract_from_file(self.file_path)
            self.progress_signal.emit(80, "Обработка реквизитов...")
            self.progress_signal.emit(100, "Готово!")
            self.result_signal.emit(data, "")
        except Exception as e:
            logger.error(f"Ошибка в потоке обработки: {e}", exc_info=True)
            self.result_signal.emit(None, str(e))


class ConflictResolutionDialog(QDialog):
    def __init__(self, conflicts: List[Dict[str, Any]], parent=None):
        super().__init__(parent)
        self.conflicts = conflicts
        self.resolved_data = {}
        self.setWindowTitle("Разрешение конфликтов")
        self.setGeometry(300, 200, 600, 400)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        info_label = QLabel(
            "При извлечении реквизитов обнаружены расхождения между разными методами.\n"
            "Пожалуйста, выберите правильные значения для каждого поля:"
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        self.tabs = QTabWidget()

        for conflict in self.conflicts:
            field_key = conflict['field']
            field = FIELDS_DICT.get(field_key, None)
            field_name = field.display_name if field else field_key

            tab = QWidget()
            tab_layout = QVBoxLayout(tab)
            tab_layout.addWidget(QLabel(f"Выберите значение для поля '{field_name}':"))

            options_group = QGroupBox("Доступные варианты")
            options_layout = QVBoxLayout(options_group)

            for strategy, value in conflict['values'].items():
                option_widget = QWidget()
                option_layout = QHBoxLayout(option_widget)
                option_layout.setContentsMargins(5, 5, 5, 5)

                btn = QPushButton(f"Выбрать от {strategy}")
                btn.clicked.connect(partial(self.select_value, field_key, value))
                btn.setStyleSheet("QPushButton { background-color: #4caf50; }")

                value_label = QLabel(value)
                value_label.setWordWrap(True)
                value_label.setStyleSheet("padding: 5px; background-color: #f0f0f0; border-radius: 3px;")

                option_layout.addWidget(btn)
                option_layout.addWidget(value_label, 1)
                options_layout.addWidget(option_widget)

            tab_layout.addWidget(options_group)

            manual_group = QGroupBox("Или введите вручную")
            manual_layout = QVBoxLayout(manual_group)
            manual_edit = QLineEdit()
            manual_edit.setPlaceholderText("Введите значение вручную...")
            manual_edit.textChanged.connect(lambda text, k=field_key: self.select_value(k, text))
            manual_layout.addWidget(manual_edit)
            tab_layout.addWidget(manual_group)

            self.tabs.addTab(tab, field_name)

        layout.addWidget(self.tabs)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def select_value(self, field_key: str, value: str):
        self.resolved_data[field_key] = value

    def get_resolved_data(self) -> Dict[str, Any]:
        return self.resolved_data


class DropAreaWidget(QTextEdit):
    """Виджет для Drag & Drop файлов"""
    file_dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setPlaceholderText(
            "Перетащите сюда файл с реквизитами...\n\n"
            "Поддерживаемые форматы:\n"
            "• PDF (включая сканы)\n"
            "• Изображения (JPG, PNG, BMP, TIFF)\n"
            "• Документы Word (DOCX)\n"
            "• Таблицы Excel (XLSX, XLS)\n"
            "• Текстовые файлы (TXT)"
        )
        self.setMinimumHeight(150)
        self.setStyleSheet("""
            QTextEdit {
                border: 2px dashed #888;
                border-radius: 8px;
                padding: 20px;
                font-size: 12px;
            }
            QTextEdit:disabled {
                background-color: #3a3a3a;
                color: #777;
            }
        """)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        if not self.isEnabled():
            return
        for url in event.mimeData().urls():
            file_path = url.toLocalFile()
            if file_path:
                self.file_dropped.emit(file_path)
                break


class MainWindow(QMainWindow):
    """Главное окно приложения"""

    def __init__(self, db_manager, app: QApplication):
        super().__init__()
        self.db_manager = db_manager
        self.app = app
        self.theme_manager = ThemeManager(app)
        self.extractor = None  # Будет инициализирован после получения ключа
        self.generator = DocumentGenerator()
        self.current_counterparty = None
        self.current_template = None
        self.processing_thread = None
        self.temp_counterparty_data = None
        self.last_conflicts = []

        self.setup_ui()
        self.setup_menu()
        self.init_extractor()
        self.load_data()

    def init_extractor(self):
        """Инициализация экстрактора с ключом DaData из настроек"""
        api_key = self.theme_manager.get_dadata_api_key()
        self.extractor = RequisitesExtractor(api_key)
        logger.info("Экстрактор инициализирован")

    def setup_ui(self):
        """Настройка пользовательского интерфейса"""
        self.setWindowTitle("Автоматизация документов - Профессиональная версия")
        self.setGeometry(100, 100, 1400, 900)

        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # Вкладки
        self.tab_widget = QTabWidget()

        self.counterparties_tab = self.create_counterparties_tab()
        self.tab_widget.addTab(self.counterparties_tab, "📋 Контрагенты")

        self.templates_tab = self.create_templates_tab()
        self.tab_widget.addTab(self.templates_tab, "📄 Шаблоны")

        self.generation_tab = self.create_generation_tab()
        self.tab_widget.addTab(self.generation_tab, "⚡ Генерация документов")

        self.history_tab = self.create_history_tab()
        self.tab_widget.addTab(self.history_tab, "📜 История")

        main_layout.addWidget(self.tab_widget)

        # Статус бар
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Готов к работе")

    def setup_menu(self):
        """Настройка меню приложения"""
        menubar = self.menuBar()

        # Меню Файл
        file_menu = menubar.addMenu("📁 Файл")

        import_action = file_menu.addAction("Импорт реквизитов...")
        import_action.triggered.connect(self.import_requisites)

        file_menu.addSeparator()

        exit_action = file_menu.addAction("Выход")
        exit_action.triggered.connect(self.close)

        # Меню Настройки
        settings_menu = menubar.addMenu("⚙️ Настройки")

        # Подменю темы
        theme_menu = settings_menu.addMenu("🎨 Тема")
        dark_action = theme_menu.addAction("Тёмная")
        dark_action.triggered.connect(lambda: self.theme_manager.apply_theme("dark"))
        light_action = theme_menu.addAction("Светлая")
        light_action.triggered.connect(lambda: self.theme_manager.apply_theme("light"))

        settings_menu.addSeparator()

        # Настройки DaData
        dadata_action = settings_menu.addAction("🔑 Настройки DaData API")
        dadata_action.triggered.connect(self.show_dadata_settings)

        # Меню Справка
        help_menu = menubar.addMenu("❓ Справка")

        about_action = help_menu.addAction("О программе")
        about_action.triggered.connect(self.show_about)

        fields_action = help_menu.addAction("Список полей")
        fields_action.triggered.connect(self.show_fields_help)

    def create_counterparties_tab(self):
        """Создание вкладки Контрагенты"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Поиск и добавление
        search_layout = QHBoxLayout()
        self.counterparty_search_input = QLineEdit()
        self.counterparty_search_input.setPlaceholderText("Поиск контрагентов по названию, ИНН, ОГРН...")
        self.counterparty_search_input.textChanged.connect(self.search_counterparties)
        search_layout.addWidget(QLabel("🔍 Поиск:"))
        search_layout.addWidget(self.counterparty_search_input)
        search_layout.addStretch()

        add_button = QPushButton("➕ Добавить контрагента")
        add_button.clicked.connect(self.add_counterparty)
        search_layout.addWidget(add_button)

        layout.addLayout(search_layout)

        # Горизонтальный сплиттер: список слева, форма справа
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Список контрагентов
        list_widget = QWidget()
        list_layout = QVBoxLayout(list_widget)
        list_layout.setContentsMargins(0, 0, 0, 0)

        list_layout.addWidget(QLabel("Список контрагентов:"))
        self.counterparty_list = QListWidget()
        self.counterparty_list.itemClicked.connect(self.on_counterparty_selected)
        list_layout.addWidget(self.counterparty_list)
        splitter.addWidget(list_widget)

        # Форма редактирования
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)

        form_group = QGroupBox("Данные контрагента")
        form_group_layout = QFormLayout(form_group)

        self.full_name_input = QLineEdit()
        self.short_name_input = QLineEdit()
        self.inn_input = QLineEdit()
        self.ogrn_input = QLineEdit()
        self.kpp_input = QLineEdit()
        self.legal_address_input = QLineEdit()
        self.postal_address_input = QLineEdit()
        self.director_position_input = QLineEdit()
        self.director_name_input = QLineEdit()
        self.bank_name_input = QLineEdit()
        self.bik_input = QLineEdit()
        self.correspondent_account_input = QLineEdit()
        self.settlement_account_input = QLineEdit()

        form_group_layout.addRow("Полное наименование:", self.full_name_input)
        form_group_layout.addRow("Сокращённое наименование:", self.short_name_input)
        form_group_layout.addRow("ИНН:", self.inn_input)
        form_group_layout.addRow("ОГРН:", self.ogrn_input)
        form_group_layout.addRow("КПП:", self.kpp_input)
        form_group_layout.addRow("Юридический адрес:", self.legal_address_input)
        form_group_layout.addRow("Почтовый адрес:", self.postal_address_input)
        form_group_layout.addRow("Должность руководителя:", self.director_position_input)
        form_group_layout.addRow("ФИО руководителя:", self.director_name_input)
        form_group_layout.addRow("Название банка:", self.bank_name_input)
        form_group_layout.addRow("БИК:", self.bik_input)
        form_group_layout.addRow("Корр. счёт:", self.correspondent_account_input)
        form_group_layout.addRow("Расч. счёт:", self.settlement_account_input)

        button_layout = QHBoxLayout()
        save_button = QPushButton("💾 Сохранить")
        save_button.clicked.connect(self.save_counterparty)
        delete_button = QPushButton("🗑 Удалить")
        delete_button.clicked.connect(self.delete_counterparty)
        clear_button = QPushButton("🧹 Очистить форму")
        clear_button.clicked.connect(self.clear_counterparty_form)

        button_layout.addWidget(save_button)
        button_layout.addWidget(delete_button)
        button_layout.addWidget(clear_button)
        button_layout.addStretch()

        form_group_layout.addRow(button_layout)

        form_layout.addWidget(form_group)
        splitter.addWidget(form_widget)

        splitter.setSizes([350, 1050])
        layout.addWidget(splitter)

        return widget

    def create_templates_tab(self):
        """Создание вкладки Шаблоны"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Поиск и добавление
        search_layout = QHBoxLayout()
        self.template_search_input = QLineEdit()
        self.template_search_input.setPlaceholderText("Поиск шаблонов...")
        self.template_search_input.textChanged.connect(self.search_templates)
        search_layout.addWidget(QLabel("🔍 Поиск:"))
        search_layout.addWidget(self.template_search_input)
        search_layout.addStretch()

        add_button = QPushButton("➕ Создать шаблон")
        add_button.clicked.connect(self.add_template)
        search_layout.addWidget(add_button)

        layout.addLayout(search_layout)

        # Список и форма
        splitter = QSplitter(Qt.Orientation.Horizontal)

        list_widget = QWidget()
        list_layout = QVBoxLayout(list_widget)
        list_layout.addWidget(QLabel("Список шаблонов:"))
        self.template_list = QListWidget()
        self.template_list.itemClicked.connect(self.on_template_selected)
        list_layout.addWidget(self.template_list)
        splitter.addWidget(list_widget)

        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)

        form_group = QGroupBox("Данные шаблона")
        form_group_layout = QFormLayout(form_group)

        self.template_name_input = QLineEdit()
        self.template_description_input = QTextEdit()
        self.template_description_input.setMaximumHeight(80)
        self.template_file_path_input = QLineEdit()
        self.template_file_path_input.setReadOnly(True)

        browse_button = QPushButton("📂 Выбрать файл")
        browse_button.clicked.connect(self.browse_template_file)

        file_layout = QHBoxLayout()
        file_layout.addWidget(self.template_file_path_input)
        file_layout.addWidget(browse_button)

        form_group_layout.addRow("Название:", self.template_name_input)
        form_group_layout.addRow("Описание:", self.template_description_input)
        form_group_layout.addRow("Файл шаблона:", file_layout)

        button_layout = QHBoxLayout()
        save_button = QPushButton("💾 Сохранить")
        save_button.clicked.connect(self.save_template)
        delete_button = QPushButton("🗑 Удалить")
        delete_button.clicked.connect(self.delete_template)
        edit_button = QPushButton("✏️ Редактировать в редакторе")
        edit_button.clicked.connect(self.edit_template_in_editor)

        button_layout.addWidget(save_button)
        button_layout.addWidget(delete_button)
        button_layout.addWidget(edit_button)
        button_layout.addStretch()

        form_group_layout.addRow(button_layout)

        form_layout.addWidget(form_group)
        splitter.addWidget(form_widget)

        splitter.setSizes([350, 1050])
        layout.addWidget(splitter)

        return widget

    def create_generation_tab(self):
        """Создание вкладки Генерация документов"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Область Drag & Drop
        self.drop_area = DropAreaWidget()
        self.drop_area.file_dropped.connect(self.process_uploaded_file)
        layout.addWidget(QLabel("📂 Перетащите файл с реквизитами:"))
        layout.addWidget(self.drop_area)

        # Прогресс-бар
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_label = QLabel()
        self.progress_label.setVisible(False)
        progress_layout = QVBoxLayout()
        progress_layout.addWidget(self.progress_bar)
        progress_layout.addWidget(self.progress_label)
        layout.addLayout(progress_layout)

        # Результаты извлечения
        self.extraction_results = QTextEdit()
        self.extraction_results.setReadOnly(True)
        self.extraction_results.setMaximumHeight(200)
        layout.addWidget(QLabel("📊 Извлеченные реквизиты:"))
        layout.addWidget(self.extraction_results)

        # Кнопки действий
        actions_layout = QHBoxLayout()

        self.fill_button = QPushButton("📋 Заполнить форму контрагента")
        self.fill_button.clicked.connect(self.fill_counterparty_form_from_extracted)
        self.fill_button.setEnabled(False)

        self.resolve_conflicts_button = QPushButton("⚠️ Разрешить конфликты")
        self.resolve_conflicts_button.clicked.connect(self.resolve_conflicts)
        self.resolve_conflicts_button.setEnabled(False)
        self.resolve_conflicts_button.setVisible(False)

        actions_layout.addWidget(self.fill_button)
        actions_layout.addWidget(self.resolve_conflicts_button)
        actions_layout.addStretch()

        layout.addLayout(actions_layout)

        # Выбор шаблона
        template_layout = QHBoxLayout()
        template_layout.addWidget(QLabel("📄 Шаблон документа:"))
        self.template_combo = QComboBox()
        self.template_combo.setMinimumWidth(300)
        self.refresh_template_combo()
        template_layout.addWidget(self.template_combo)
        template_layout.addStretch()
        layout.addLayout(template_layout)

        # Кнопка генерации
        self.generate_button = QPushButton("🚀 Сгенерировать документ")
        self.generate_button.clicked.connect(self.generate_document)
        self.generate_button.setEnabled(False)
        layout.addWidget(self.generate_button)

        return widget

    def create_history_tab(self):
        """Создание вкладки История"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Таблица истории
        self.history_table = QTableWidget()
        self.history_table.setColumnCount(5)
        self.history_table.setHorizontalHeaderLabels([
            "ID", "Контрагент", "Шаблон", "Дата создания", "Файл"
        ])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.itemDoubleClicked.connect(self.open_history_file)
        layout.addWidget(self.history_table)

        # Кнопки
        button_layout = QHBoxLayout()

        refresh_button = QPushButton("🔄 Обновить")
        refresh_button.clicked.connect(self.load_history)

        clear_button = QPushButton("🗑 Очистить историю")
        clear_button.clicked.connect(self.clear_history)

        button_layout.addWidget(refresh_button)
        button_layout.addWidget(clear_button)
        button_layout.addStretch()

        layout.addLayout(button_layout)

        return widget

    def load_data(self):
        """Загрузка всех данных"""
        self.load_counterparties()
        self.load_templates()
        self.load_history()

    def load_counterparties(self, search_term=""):
        """Загрузка списка контрагентов"""
        self.counterparty_list.clear()
        counterparties = self.db_manager.get_counterparties(search_term)

        for cp_data in counterparties:
            counterparty = Counterparty.from_db_row(cp_data)
            display_text = f"{counterparty.full_name}"
            if counterparty.short_name and counterparty.short_name != counterparty.full_name:
                display_text += f" ({counterparty.short_name})"
            if counterparty.inn:
                display_text += f" | ИНН: {counterparty.inn}"
            item = QListWidgetItem(display_text)
            item.setData(Qt.ItemDataRole.UserRole, counterparty)
            self.counterparty_list.addItem(item)

    def load_templates(self, search_term=""):
        """Загрузка списка шаблонов"""
        self.template_list.clear()
        templates = self.db_manager.get_templates(search_term)

        for tmpl_data in templates:
            template = Template.from_db_row(tmpl_data)
            item = QListWidgetItem(f"{template.name}")
            if template.description:
                item.setToolTip(template.description)
            item.setData(Qt.ItemDataRole.UserRole, template)
            self.template_list.addItem(item)

    def load_history(self):
        """Загрузка истории документов"""
        documents = self.db_manager.get_documents()
        self.history_table.setRowCount(len(documents))

        for i, doc_data in enumerate(documents):
            # doc_data: id, counterparty_id, template_id, output_file_path, generated_at, counterparty_name, template_name
            self.history_table.setItem(i, 0, QTableWidgetItem(str(doc_data[0])))
            self.history_table.setItem(i, 1, QTableWidgetItem(doc_data[5] if doc_data[5] else "Не указан"))
            self.history_table.setItem(i, 2, QTableWidgetItem(doc_data[6] if doc_data[6] else "Не указан"))
            self.history_table.setItem(i, 3, QTableWidgetItem(str(doc_data[4])))
            self.history_table.setItem(i, 4, QTableWidgetItem(os.path.basename(doc_data[3])))
            self.history_table.item(i, 4).setData(Qt.ItemDataRole.UserRole, doc_data[3])

    def search_counterparties(self, text):
        """Поиск контрагентов"""
        self.load_counterparties(text)

    def search_templates(self, text):
        """Поиск шаблонов"""
        self.load_templates(text)

    def on_counterparty_selected(self, item):
        """Обработка выбора контрагента из списка"""
        counterparty = item.data(Qt.ItemDataRole.UserRole)
        self.current_counterparty = counterparty
        self.update_counterparty_form(counterparty)

    def update_counterparty_form(self, counterparty):
        """Обновление формы контрагента"""
        self.full_name_input.setText(counterparty.full_name or "")
        self.short_name_input.setText(counterparty.short_name or "")
        self.inn_input.setText(counterparty.inn or "")
        self.ogrn_input.setText(counterparty.ogrn or "")
        self.kpp_input.setText(counterparty.kpp or "")
        self.legal_address_input.setText(counterparty.legal_address or "")
        self.postal_address_input.setText(counterparty.postal_address or "")
        self.director_position_input.setText(counterparty.director_position or "")
        self.director_name_input.setText(counterparty.director_name or "")
        self.bank_name_input.setText(counterparty.bank_name or "")
        self.bik_input.setText(counterparty.bik or "")
        self.correspondent_account_input.setText(counterparty.correspondent_account or "")
        self.settlement_account_input.setText(counterparty.settlement_account or "")

    def on_template_selected(self, item):
        """Обработка выбора шаблона из списка"""
        template = item.data(Qt.ItemDataRole.UserRole)
        self.current_template = template
        self.template_name_input.setText(template.name or "")
        self.template_description_input.setPlainText(template.description or "")
        self.template_file_path_input.setText(template.file_path or "")

    def add_counterparty(self):
        """Добавление нового контрагента"""
        self.current_counterparty = Counterparty()
        self.clear_counterparty_form()
        self.tab_widget.setCurrentWidget(self.counterparties_tab)

    def save_counterparty(self):
        """Сохранение контрагента"""
        if not self.current_counterparty:
            self.current_counterparty = Counterparty()

        self.current_counterparty.full_name = self.full_name_input.text()
        self.current_counterparty.short_name = self.short_name_input.text()
        self.current_counterparty.inn = self.inn_input.text()
        self.current_counterparty.ogrn = self.ogrn_input.text()
        self.current_counterparty.kpp = self.kpp_input.text()
        self.current_counterparty.legal_address = self.legal_address_input.text()
        self.current_counterparty.postal_address = self.postal_address_input.text()
        self.current_counterparty.director_position = self.director_position_input.text()
        self.current_counterparty.director_name = self.director_name_input.text()
        self.current_counterparty.bank_name = self.bank_name_input.text()
        self.current_counterparty.bik = self.bik_input.text()
        self.current_counterparty.correspondent_account = self.correspondent_account_input.text()
        self.current_counterparty.settlement_account = self.settlement_account_input.text()

        if not self.current_counterparty.full_name and not self.current_counterparty.inn:
            QMessageBox.warning(self, "Ошибка", "Полное наименование или ИНН обязательны для заполнения!")
            return

        try:
            if self.current_counterparty.id is None:
                data = self.current_counterparty.to_dict()
                data.pop('id', None)
                counterparty_id = self.db_manager.add_counterparty(data)
                self.current_counterparty.id = counterparty_id
            else:
                data = self.current_counterparty.to_dict()
                self.db_manager.update_counterparty(self.current_counterparty.id, data)

            self.load_counterparties()
            QMessageBox.information(self, "Успех", "Контрагент сохранён!")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при сохранении: {str(e)}")

    def delete_counterparty(self):
        """Удаление контрагента"""
        if not self.current_counterparty or self.current_counterparty.id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите контрагента для удаления!")
            return

        reply = QMessageBox.question(
            self, "Подтверждение",
            f"Удалить контрагента '{self.current_counterparty.full_name}'?\n"
            f"Все связанные документы останутся в истории.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_manager.delete_counterparty(self.current_counterparty.id)
                self.load_counterparties()
                self.clear_counterparty_form()
                self.current_counterparty = None
                QMessageBox.information(self, "Успех", "Контрагент удалён!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Ошибка при удалении: {str(e)}")

    def clear_counterparty_form(self):
        """Очистка формы контрагента"""
        self.full_name_input.clear()
        self.short_name_input.clear()
        self.inn_input.clear()
        self.ogrn_input.clear()
        self.kpp_input.clear()
        self.legal_address_input.clear()
        self.postal_address_input.clear()
        self.director_position_input.clear()
        self.director_name_input.clear()
        self.bank_name_input.clear()
        self.bik_input.clear()
        self.correspondent_account_input.clear()
        self.settlement_account_input.clear()

    def add_template(self):
        """Добавление нового шаблона через редактор"""
        editor = TemplateEditor(self.db_manager, None, self)
        if editor.exec():
            self.load_templates()
            self.refresh_template_combo()
            QMessageBox.information(self, "Успех", "Шаблон создан!")

    def edit_template_in_editor(self):
        """Редактирование шаблона в редакторе"""
        if not self.current_template or self.current_template.id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите шаблон для редактирования!")
            return

        editor = TemplateEditor(self.db_manager, self.current_template, self)
        if editor.exec():
            self.load_templates()
            self.refresh_template_combo()
            QMessageBox.information(self, "Успех", "Шаблон обновлён!")

    def save_template(self):
        """Сохранение шаблона (быстрое сохранение без редактора)"""
        if not self.current_template:
            self.current_template = Template()

        self.current_template.name = self.template_name_input.text()
        self.current_template.description = self.template_description_input.toPlainText()
        self.current_template.file_path = self.template_file_path_input.text()

        if not self.current_template.name or not self.current_template.file_path:
            QMessageBox.warning(self, "Ошибка", "Название и путь к файлу обязательны!")
            return

        if not os.path.exists(self.current_template.file_path):
            QMessageBox.warning(self, "Ошибка", "Файл шаблона не существует!")
            return

        try:
            if self.current_template.id is None:
                template_id = self.db_manager.add_template(
                    self.current_template.name,
                    self.current_template.description,
                    self.current_template.file_path
                )
                self.current_template.id = template_id
            else:
                self.db_manager.update_template(
                    self.current_template.id,
                    self.current_template.name,
                    self.current_template.description,
                    self.current_template.file_path
                )

            self.load_templates()
            self.refresh_template_combo()
            QMessageBox.information(self, "Успех", "Шаблон сохранён!")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при сохранении: {str(e)}")

    def delete_template(self):
        """Удаление шаблона"""
        if not self.current_template or self.current_template.id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите шаблон для удаления!")
            return

        reply = QMessageBox.question(
            self, "Подтверждение",
            f"Удалить шаблон '{self.current_template.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_manager.delete_template(self.current_template.id)
                self.load_templates()
                self.refresh_template_combo()
                self.clear_template_form()
                self.current_template = None
                QMessageBox.information(self, "Успех", "Шаблон удалён!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Ошибка при удалении: {str(e)}")

    def clear_template_form(self):
        """Очистка формы шаблона"""
        self.template_name_input.clear()
        self.template_description_input.clear()
        self.template_file_path_input.clear()

    def browse_template_file(self):
        """Выбор файла шаблона"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите шаблон документа", "", "DOCX files (*.docx)"
        )
        if file_path:
            self.template_file_path_input.setText(file_path)

    def refresh_template_combo(self):
        """Обновление выпадающего списка шаблонов"""
        self.template_combo.clear()
        templates = self.db_manager.get_templates()
        for tmpl_data in templates:
            template = Template.from_db_row(tmpl_data)
            self.template_combo.addItem(template.name, template.id)

    def process_uploaded_file(self, file_path):
        """Обработка загруженного файла"""
        if self.processing_thread and self.processing_thread.isRunning():
            QMessageBox.warning(self, "Внимание", "Обработка файла уже выполняется. Подождите.")
            return

        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Начинаем обработку...")
        self.generate_button.setEnabled(False)
        self.fill_button.setEnabled(False)
        self.resolve_conflicts_button.setVisible(False)
        self.drop_area.setEnabled(False)

        self.processing_thread = ProcessingThread(file_path, self.extractor)
        self.processing_thread.progress_signal.connect(self.update_progress)
        self.processing_thread.result_signal.connect(self.on_extraction_complete)
        self.processing_thread.finished.connect(self.on_thread_finished)
        self.processing_thread.start()

    def update_progress(self, value, message):
        """Обновление прогресса обработки"""
        self.progress_bar.setValue(value)
        self.progress_label.setText(message)

    def on_thread_finished(self):
        """Завершение потока обработки"""
        self.generate_button.setEnabled(True)
        self.fill_button.setEnabled(True)
        self.drop_area.setEnabled(True)
        self.processing_thread = None

    def on_extraction_complete(self, data, error):
        """Завершение извлечения реквизитов"""
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)

        if error:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при обработке файла:\n{error}")
            return

        self.temp_counterparty_data = data
        self.last_conflicts = self.extractor.get_conflicts()

        # Отображаем извлечённые данные
        result_text = ""
        for field in FIELDS:
            value = data.get(field.key, '')
            if value:
                result_text += f"✅ {field.display_name}: {value}\n"
            else:
                result_text += f"❌ {field.display_name}: (не найдено)\n"

        self.extraction_results.setPlainText(result_text)

        # Если есть конфликты, показываем кнопку разрешения
        if self.last_conflicts:
            self.resolve_conflicts_button.setVisible(True)
            self.resolve_conflicts_button.setEnabled(True)
            QMessageBox.warning(
                self, "Обнаружены конфликты",
                f"При извлечении обнаружены расхождения в {len(self.last_conflicts)} полях.\n"
                f"Нажмите кнопку 'Разрешить конфликты' для выбора правильных значений."
            )
        else:
            self.resolve_conflicts_button.setVisible(False)
            self.fill_button.setEnabled(True)
            QMessageBox.information(self, "Успех", "Реквизиты успешно извлечены!")

    def resolve_conflicts(self):
        """Разрешение конфликтов"""
        if not self.last_conflicts:
            return

        dialog = ConflictResolutionDialog(self.last_conflicts, self)
        if dialog.exec():
            resolved = dialog.get_resolved_data()
            # Обновляем данные с учётом выбранных значений
            for key, value in resolved.items():
                self.temp_counterparty_data[key] = value

            # Обновляем отображение
            result_text = ""
            for field in FIELDS:
                value = self.temp_counterparty_data.get(field.key, '')
                if value:
                    result_text += f"✅ {field.display_name}: {value}\n"
                else:
                    result_text += f"❌ {field.display_name}: (не найдено)\n"
            self.extraction_results.setPlainText(result_text)

            self.resolve_conflicts_button.setVisible(False)
            self.fill_button.setEnabled(True)
            QMessageBox.information(self, "Успех", "Конфликты разрешены!")

    def fill_counterparty_form_from_extracted(self):
        """Заполнение формы контрагента извлечёнными данными"""
        if not self.temp_counterparty_data:
            QMessageBox.warning(self, "Нет данных", "Сначала извлеките реквизиты из файла.")
            return

        # Переключаемся на вкладку контрагентов
        self.tab_widget.setCurrentWidget(self.counterparties_tab)

        # Если нет выбранного контрагента, создаём новый
        if self.current_counterparty is None:
            self.add_counterparty()

        # Заполняем поля
        self.full_name_input.setText(self.temp_counterparty_data.get('full_name', ''))
        self.short_name_input.setText(self.temp_counterparty_data.get('short_name', ''))
        self.inn_input.setText(self.temp_counterparty_data.get('inn', ''))
        self.ogrn_input.setText(self.temp_counterparty_data.get('ogrn', ''))
        self.kpp_input.setText(self.temp_counterparty_data.get('kpp', ''))
        self.legal_address_input.setText(self.temp_counterparty_data.get('legal_address', ''))
        self.postal_address_input.setText(self.temp_counterparty_data.get('postal_address', ''))
        self.director_position_input.setText(self.temp_counterparty_data.get('director_position', ''))
        self.director_name_input.setText(self.temp_counterparty_data.get('director_name', ''))
        self.bank_name_input.setText(self.temp_counterparty_data.get('bank_name', ''))
        self.bik_input.setText(self.temp_counterparty_data.get('bik', ''))
        self.correspondent_account_input.setText(self.temp_counterparty_data.get('correspondent_account', ''))
        self.settlement_account_input.setText(self.temp_counterparty_data.get('settlement_account', ''))

        # Обновляем текущий объект контрагента
        if self.current_counterparty:
            self.current_counterparty.update_from_dict(self.temp_counterparty_data)

        QMessageBox.information(
            self, "Готово",
            "Данные заполнены в форму контрагента.\n"
            "Проверьте и нажмите 'Сохранить' для добавления в базу."
        )

    def generate_document(self):
        """Генерация документа"""
        if not self.temp_counterparty_data:
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите файл с реквизитами!")
            return

        if self.template_combo.currentIndex() < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите шаблон!")
            return

        template_id = self.template_combo.currentData()
        if not template_id:
            QMessageBox.warning(self, "Ошибка", "Выбранный шаблон недействителен!")
            return

        template_data = self.db_manager.get_template_by_id(template_id)
        if not template_data:
            QMessageBox.critical(self, "Ошибка", "Выбранный шаблон не найден в базе данных!")
            return

        template = Template.from_db_row(template_data)

        # Диалог выбора места сохранения
        default_name = f"Документ_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
        output_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить документ", default_name, "DOCX files (*.docx)"
        )

        if not output_path:
            return

        try:
            self.status_bar.showMessage("Генерация документа...")
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

            # Генерируем документ
            self.generator.generate_document(template.file_path, self.temp_counterparty_data, output_path)

            # Сохраняем в историю
            counterparty_id = None
            inn = self.temp_counterparty_data.get('inn', '')
            if inn:
                existing = self.db_manager.find_counterparty_by_inn(inn)
                if existing:
                    counterparty_id = existing[0]

            if not counterparty_id:
                # Создаём временного контрагента из извлечённых данных
                counterparty_id = self.db_manager.add_counterparty(self.temp_counterparty_data)

            self.db_manager.add_document(counterparty_id, template_id, output_path)

            self.load_history()

            QApplication.restoreOverrideCursor()
            self.status_bar.showMessage(f"Документ создан: {output_path}", 5000)

            reply = QMessageBox.question(
                self, "Успех",
                f"Документ создан: {output_path}\n\n"
                f"Открыть файл?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply == QMessageBox.StandardButton.Yes:
                import subprocess
                import sys
                if sys.platform == 'win32':
                    os.startfile(output_path)
                elif sys.platform == 'darwin':
                    subprocess.run(['open', output_path])
                else:
                    subprocess.run(['xdg-open', output_path])

        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Ошибка", f"Ошибка при генерации документа:\n{str(e)}")
            self.status_bar.showMessage("Ошибка генерации документа")

    def open_history_file(self, item):
        """Открыть файл из истории"""
        if item.column() == 4:
            file_path = item.data(Qt.ItemDataRole.UserRole)
            if file_path and os.path.exists(file_path):
                import subprocess
                import sys
                if sys.platform == 'win32':
                    os.startfile(file_path)
                elif sys.platform == 'darwin':
                    subprocess.run(['open', file_path])
                else:
                    subprocess.run(['xdg-open', file_path])
            else:
                QMessageBox.warning(self, "Ошибка", "Файл не найден!")

    def clear_history(self):
        """Очистка истории (только документы)"""
        reply = QMessageBox.question(
            self, "Подтверждение",
            "Удалить всю историю документов?\n"
            "Сами файлы останутся на диске.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                # Удаляем все документы из БД
                self.db_manager.execute_query("DELETE FROM documents")
                self.load_history()
                QMessageBox.information(self, "Успех", "История очищена!")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Ошибка при очистке: {e}")

    def import_requisites(self):
        """Импорт реквизитов из файла"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите файл с реквизитами", "",
            "Все поддерживаемые файлы (*.pdf *.jpg *.jpeg *.png *.docx *.xlsx *.txt);;"
            "PDF files (*.pdf);;"
            "Изображения (*.jpg *.jpeg *.png);;"
            "Word documents (*.docx);;"
            "Excel files (*.xlsx);;"
            "Text files (*.txt)"
        )

        if file_path:
            self.process_uploaded_file(file_path)

    def show_dadata_settings(self):
        """Настройки DaData API"""
        current_key = self.theme_manager.get_dadata_api_key()

        dialog = QDialog(self)
        dialog.setWindowTitle("Настройки DaData API")
        dialog.setModal(True)
        layout = QVBoxLayout(dialog)

        layout.addWidget(QLabel("API ключ DaData:"))
        key_input = QLineEdit()
        key_input.setText(current_key)
        key_input.setPlaceholderText("Введите API ключ DaData")
        layout.addWidget(key_input)

        info_label = QLabel(
            "DaData позволяет получать точные данные по ИНН.\n"
            "Ключ можно получить на https://dadata.ru/api/"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(info_label)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)

        if dialog.exec():
            new_key = key_input.text().strip()
            self.theme_manager.set_dadata_api_key(new_key)
            self.init_extractor()
            QMessageBox.information(self, "Успех", "Настройки сохранены!")

    def show_about(self):
        """О программе"""
        QMessageBox.about(
            self, "О программе",
            "Автоматизация документов\n"
            "Версия 2.0\n\n"
            "Профессиональное решение для автоматического извлечения реквизитов\n"
            "и генерации документов по шаблонам.\n\n"
            "Особенности:\n"
            "• Многоступенчатое извлечение реквизитов\n"
            "• Поддержка всех популярных форматов\n"
            "• Разрешение конфликтов между стратегиями\n"
            "• Гибкая система шаблонов\n"
            "• Тёмная и светлая темы\n\n"
            "© 2024"
        )

    def show_fields_help(self):
        """Справка по полям"""
        help_text = "Доступные поля для использования в шаблонах:\n\n"
        for field in FIELDS:
            help_text += f"• {field.placeholder()} - {field.display_name}\n"
            help_text += f"  {field.description}\n"
            help_text += f"  Пример: {field.example}\n\n"

        help_text += "\nВставьте эти плейсхолдеры в документ Word, и они будут автоматически заменены."

        dialog = QDialog(self)
        dialog.setWindowTitle("Справка по полям")
        dialog.setGeometry(300, 200, 500, 500)

        layout = QVBoxLayout(dialog)
        text_edit = QTextEdit()
        text_edit.setPlainText(help_text)
        text_edit.setReadOnly(True)
        layout.addWidget(text_edit)

        button = QPushButton("Закрыть")
        button.clicked.connect(dialog.accept)
        layout.addWidget(button)

        dialog.exec()