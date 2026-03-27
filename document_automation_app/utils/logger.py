import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler


def setup_logger(name: str = "document_automation", level: int = logging.INFO) -> logging.Logger:
    """Настройка логирования с ротацией файлов"""
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Проверяем, есть ли уже обработчики
    if logger.handlers:
        return logger

    # Создаем форматтер
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Создаем директорию для логов, если не существует
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    # Обработчик для файла с ротацией
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, f"app.log"),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # Обработчик для консоли
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger