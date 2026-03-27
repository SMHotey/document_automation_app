import sys
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow
from db.database import DatabaseManager


class DocumentAutomationApp:
    """Главный класс приложения"""

    def __init__(self, app: QApplication):
        self.app = app
        self.db_manager = DatabaseManager()
        self.main_window = MainWindow(self.db_manager, self.app)

    def show(self):
        self.main_window.show()

    def exec(self):
        return self.app.exec()