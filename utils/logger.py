# -*- coding: utf-8 -*-
"""
Минималистичный логгер.
Формат: время | уровень | источник | сообщение
"""

import logging
import sys
from pathlib import Path
from datetime import datetime


class CompactFormatter(logging.Formatter):
    """Компактный форматтер для логов."""
    
    def format(self, record: logging.LogRecord) -> str:
        # Формат: HH:MM:SS | LEVEL | source | message
        timestamp = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        level = record.levelname[0]  # I/W/E/D
        return f"{timestamp} | {level} | {record.name} | {record.getMessage()}"


def get_logger(name: str, log_dir: Path = None) -> logging.Logger:
    """
    Создаёт логгер с выводом в консоль и файл.
    
    Args:
        name: Имя логгера (обычно имя модуля)
        log_dir: Директория для логов (опционально)
        
    Returns:
        Настроенный логгер
    """
    logger = logging.getLogger(name)
    
    # Предотвращение дублирования хендлеров
    if logger.handlers:
        return logger
    
    logger.setLevel(logging.INFO)
    formatter = CompactFormatter()
    
    # Вывод в консоль
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # Вывод в файл (если указана директория)
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        # Один файл на день
        log_file = log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger

