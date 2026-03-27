import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QTextEdit, QPushButton, QListWidget, QListWidgetItem,
    QMessageBox, QFileDialog, QSplitter, QGroupBox, QFormLayout
)
from PyQt6.QtCore import Qt

from models.fields import FIELDS, FIELDS_DICT


class TemplateEditor(QDialog):
    """Диалог для создания и редактирования шаблонов"""

    def __init__(self, db_manager, template=None, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.template = template  # может быть None для нового
        self.setWindowTitle("Редактор шаблонов")
        self.setGeometry(200, 200, 900, 600)
        self.setup_ui()

        if template:
            self.load_template()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # Основной сплиттер: слева поля, справа форма
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Левая панель: список полей
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        left_layout.addWidget(QLabel("Доступные поля (двойной клик для копирования):"))

        self.fields_list = QListWidget()
        for field in FIELDS:
            item = QListWidgetItem(f"{field.display_name} - {field.key}")
            item.setData(Qt.ItemDataRole.UserRole, field)
            item.setToolTip(f"{field.description}\nПример: {field.example}")
            self.fields_list.addItem(item)

        self.fields_list.itemDoubleClicked.connect(self.insert_placeholder)
        left_layout.addWidget(self.fields_list)

        # Информация о полях
        info_label = QLabel(
            "Плейсхолдеры вставляются в документ в формате {{ключ}}\n"
            "Например: {{full_name}}, {{inn}}, {{settlement_account}}"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px; padding: 5px;")
        left_layout.addWidget(info_label)

        splitter.addWidget(left_widget)

        # Правая панель: форма и предпросмотр
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)

        # Форма для редактирования метаданных шаблона
        meta_group = QGroupBox("Метаданные шаблона")
        meta_layout = QFormLayout(meta_group)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Введите название шаблона")

        self.description_edit = QTextEdit()
        self.description_edit.setMaximumHeight(80)
        self.description_edit.setPlaceholderText("Описание шаблона (необязательно)")

        meta_layout.addRow("Название:", self.name_edit)
        meta_layout.addRow("Описание:", self.description_edit)
        right_layout.addWidget(meta_group)

        # Область для выбора файла шаблона
        file_group = QGroupBox("Файл шаблона")
        file_layout = QVBoxLayout(file_group)

        self.file_path_label = QLabel("Файл не выбран")
        self.file_path_label.setWordWrap(True)
        self.file_path_label.setStyleSheet("padding: 5px; background: #f0f0f0; border-radius: 4px;")

        file_buttons = QHBoxLayout()
        self.browse_button = QPushButton("📂 Выбрать DOCX файл")
        self.browse_button.clicked.connect(self.browse_file)

        self.open_button = QPushButton("📄 Открыть файл")
        self.open_button.clicked.connect(self.open_file)
        self.open_button.setEnabled(False)

        file_buttons.addWidget(self.browse_button)
        file_buttons.addWidget(self.open_button)

        file_layout.addWidget(self.file_path_label)
        file_layout.addLayout(file_buttons)
        right_layout.addWidget(file_group)

        # Список используемых полей в шаблоне
        fields_group = QGroupBox("Поля, используемые в шаблоне")
        fields_layout = QVBoxLayout(fields_group)

        self.used_fields_list = QListWidget()
        self.used_fields_list.setMaximumHeight(100)
        fields_layout.addWidget(self.used_fields_list)

        self.check_fields_button = QPushButton("🔍 Проверить наличие полей в шаблоне")
        self.check_fields_button.clicked.connect(self.check_template_fields)
        fields_layout.addWidget(self.check_fields_button)

        right_layout.addWidget(fields_group)

        splitter.addWidget(right_widget)
        splitter.setSizes([300, 600])
        layout.addWidget(splitter)

        # Кнопки внизу
        button_layout = QHBoxLayout()
        self.save_button = QPushButton("💾 Сохранить")
        self.save_button.clicked.connect(self.save)

        self.cancel_button = QPushButton("❌ Отмена")
        self.cancel_button.clicked.connect(self.reject)

        button_layout.addStretch()
        button_layout.addWidget(self.save_button)
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)

    def browse_file(self):
        """Выбор файла шаблона"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите шаблон документа", "", "DOCX files (*.docx)"
        )
        if file_path:
            self.file_path_label.setText(file_path)
            self.open_button.setEnabled(True)

    def open_file(self):
        """Открыть выбранный файл в проводнике"""
        file_path = self.file_path_label.text()
        if file_path and file_path != "Файл не выбран" and os.path.exists(file_path):
            import subprocess
            import sys
            if sys.platform == 'win32':
                os.startfile(file_path)
            elif sys.platform == 'darwin':
                subprocess.run(['open', file_path])
            else:
                subprocess.run(['xdg-open', file_path])

    def insert_placeholder(self, item):
        """Двойной клик по полю — копирует плейсхолдер в буфер обмена"""
        field = item.data(Qt.ItemDataRole.UserRole)
        placeholder = field.placeholder()

        clipboard = self.parent().clipboard() if self.parent() else None
        if clipboard:
            clipboard.setText(placeholder)
            QMessageBox.information(
                self, "Скопировано",
                f"Плейсхолдер {placeholder} скопирован в буфер обмена\n"
                f"Вставьте его в документ Word"
            )
        else:
            QMessageBox.information(
                self, "Плейсхолдер",
                f"Используйте {placeholder} в документе"
            )

    def check_template_fields(self):
        """Проверяет, какие поля используются в шаблоне"""
        file_path = self.file_path_label.text()
        if not file_path or file_path == "Файл не выбран":
            QMessageBox.warning(self, "Ошибка", "Сначала выберите файл шаблона")
            return

        if not os.path.exists(file_path):
            QMessageBox.warning(self, "Ошибка", "Файл шаблона не найден")
            return

        try:
            from docx import Document
            doc = Document(file_path)

            # Собираем весь текст из документа
            full_text = ""
            for paragraph in doc.paragraphs:
                full_text += paragraph.text + "\n"
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        full_text += cell.text + " "

            # Ищем плейсхолдеры
            found_fields = []
            for field in FIELDS:
                placeholder = field.placeholder()
                if placeholder in full_text:
                    found_fields.append(field)

            # Обновляем список
            self.used_fields_list.clear()
            if found_fields:
                for field in found_fields:
                    item = QListWidgetItem(f"✓ {field.display_name} ({field.key})")
                    item.setForeground(Qt.GlobalColor.darkGreen)
                    self.used_fields_list.addItem(item)

                QMessageBox.information(
                    self, "Проверка завершена",
                    f"Найдено {len(found_fields)} полей в шаблоне"
                )
            else:
                item = QListWidgetItem("⚠️ В шаблоне не найдено ни одного поля")
                item.setForeground(Qt.GlobalColor.darkOrange)
                self.used_fields_list.addItem(item)
                QMessageBox.warning(
                    self, "Проверка завершена",
                    "В шаблоне не найдено ни одного плейсхолдера.\n"
                    "Убедитесь, что в документе есть вставки вида {{key}}"
                )

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось прочитать шаблон: {e}")

    def load_template(self):
        """Загружает данные шаблона в форму"""
        self.name_edit.setText(self.template.name)
        self.description_edit.setPlainText(self.template.description or "")
        if self.template.file_path and os.path.exists(self.template.file_path):
            self.file_path_label.setText(self.template.file_path)
            self.open_button.setEnabled(True)

    def save(self):
        """Сохраняет шаблон"""
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Ошибка", "Название шаблона обязательно")
            return

        file_path = self.file_path_label.text()
        if file_path == "Файл не выбран" or not file_path:
            QMessageBox.warning(self, "Ошибка", "Необходимо выбрать файл шаблона")
            return

        if not os.path.exists(file_path):
            QMessageBox.warning(self, "Ошибка", "Выбранный файл не существует")
            return

        description = self.description_edit.toPlainText().strip()

        try:
            if self.template is None:
                # Новый шаблон
                template_id = self.db_manager.add_template(name, description, file_path)
                self.accept()
                QMessageBox.information(self, "Успех", "Шаблон сохранён")
            else:
                # Обновление существующего
                self.db_manager.update_template(self.template.id, name, description, file_path)
                self.accept()
                QMessageBox.information(self, "Успех", "Шаблон обновлён")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить шаблон: {e}")