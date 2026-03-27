import os
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication


class ThemeManager:
    """Менеджер тем приложения"""

    THEME_DARK = "dark"
    THEME_LIGHT = "light"

    def __init__(self, app: QApplication):
        self.app = app
        self.settings = QSettings("DocumentAutomation", "App")
        self.current_theme = self.settings.value("theme", self.THEME_DARK)
        self.apply_theme(self.current_theme)

    def apply_theme(self, theme: str):
        """Применяет тему (загружает QSS)"""
        if theme == self.THEME_DARK:
            qss = self._load_qss("dark.qss")
        else:
            qss = self._load_qss("light.qss")

        if qss:
            self.app.setStyleSheet(qss)
            self.current_theme = theme
            self.settings.setValue("theme", theme)
            return True
        return False

    def _load_qss(self, filename: str) -> str:
        """Загружает QSS из файла resources/themes/"""
        path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "resources", "themes", filename
        )
        try:
            with open(path, "r", encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def toggle_theme(self):
        """Переключение между светлой и тёмной темой"""
        new_theme = self.THEME_LIGHT if self.current_theme == self.THEME_DARK else self.THEME_DARK
        self.apply_theme(new_theme)

    def get_dadata_api_key(self) -> str:
        """Получает API ключ DaData из настроек"""
        return self.settings.value("dadata_api_key", "")

    def set_dadata_api_key(self, key: str):
        """Сохраняет API ключ DaData в настройках"""
        self.settings.setValue("dadata_api_key", key)