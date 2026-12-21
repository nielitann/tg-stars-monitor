#!/usr/bin/env python3
"""
Скрипт для добавления каналов в базу данных через консоль
"""

import sys
from db import db

def main():
    print("Добавление канала в базу данных")
    print("=" * 50)
    
    if len(sys.argv) != 3:
        print("Использование: python create_channel.py <channel_id> <channel_name>")
        print("Пример: python create_channel.py -1001234567890 'Мой канал'")
        print("Пример: python create_channel.py @my_channel 'Мой канал'")
        return
    
    channel_id = sys.argv[1]
    channel_name = sys.argv[2]
    
    if db.add_channel(channel_id, channel_name):
        print(f"✅ Канал успешно добавлен:")
        print(f"   ID: {channel_id}")
        print(f"   Название: {channel_name}")
    else:
        print(f"❌ Ошибка при добавлении канала")

if __name__ == '__main__':
    main()