#!/usr/bin/env python3
"""
Конфигурация для отладки
"""

import logging

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG,  # Изменяем на DEBUG
    handlers=[
        logging.FileHandler('parser_debug.log'),
        logging.StreamHandler()
    ]
)

# Устанавливаем уровень DEBUG для всех компонентов
logging.getLogger('parser').setLevel(logging.DEBUG)
logging.getLogger('telethon').setLevel(logging.DEBUG)
logging.getLogger('httpx').setLevel(logging.DEBUG)
logging.getLogger('asyncio').setLevel(logging.DEBUG)

print("✅ Отладочное логирование включено. Логи будут сохранены в parser_debug.log")