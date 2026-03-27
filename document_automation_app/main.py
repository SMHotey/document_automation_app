import sys
import os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from app import DocumentAutomationApp
from utils.logger import setup_logger


def main():
    # Настройка логирования
    logger = setup_logger()
    logger.info("=== Запуск приложения ===")

    # Создание приложения
    app = QApplication(sys.argv)
    app.setApplicationName("Document Automation")
    app.setApplicationVersion("2.0.0")

    # Установка стилей по умолчанию (будут переопределены менеджером тем)
    app.setStyle("Fusion")

    # Запуск главного окна
    window = DocumentAutomationApp(app)
    window.show()

    logger.info("Приложение запущено")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()