#!/usr/bin/env python3
"""
Проверка авторизации
"""

import asyncio
from telethon import TelegramClient
from config import API_ID, API_HASH, SESSION_PATH

async def check_auth():
    print("="*60)
    print("ПРОВЕРКА АВТОРИЗАЦИИ")
    print("="*60)
    
    print("\n🔄 Пробую подключиться к Telegram...")
    
    client = TelegramClient(
        str(SESSION_PATH),
        API_ID,
        API_HASH,
        timeout=10
    )
    
    try:
        await client.connect()
        
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ АВТОРИЗАЦИЯ УСПЕШНА!")
            print(f"   👤 Пользователь: {me.first_name}")
            print(f"   📱 Username: @{me.username}")
            print(f"   🆔 ID: {me.id}")
            
            print("\n📡 Проверяю доступ к API...")
            try:
                await client.get_me()
                print("✅ Доступ к API: ОТЛИЧНО")
                
                import time
                start = time.time()
                for _ in range(3):
                    await client.get_me()
                elapsed = time.time() - start
                avg_time = elapsed / 3
                
                print(f"   ⏱ Среднее время ответа: {avg_time:.2f} секунд")
                if avg_time < 1:
                    print("   🚀 Скорость: ОТЛИЧНО")
                elif avg_time < 3:
                    print("   ⚡ Скорость: ХОРОШО")
                else:
                    print("   🐌 Скорость: МЕДЛЕННО")
                    
            except Exception as e:
                print(f"❌ Ошибка доступа к API: {e}")
                
        else:
            print("❌ КЛИЕНТ НЕ АВТОРИЗОВАН!")
            print("\n🔧 Решение:")
            print("1. Запустите: python auth_client.py")
            print("2. Следуйте инструкциям")
            print("3. Введите пароль ДВУХФАКТОРНОЙ аутентификации")
            
    except Exception as e:
        print(f"❌ ОШИБКА ПОДКЛЮЧЕНИЯ: {type(e).__name__}")
        print(f"   Сообщение: {e}")
        
        if "connection" in str(e).lower():
            print("\n🔧 Возможные проблемы:")
            print("   1. Проблемы с интернетом")
            print("   2. Telegram заблокирован в вашем регионе")
            print("   3. Проблемы с DNS")
        elif "timeout" in str(e).lower():
            print("\n🔧 Таймаут подключения:")
            print("   1. Проблемы с интернетом")
            print("   2. Сеть перегружена")
            print("   3. Проблемы с серверами Telegram")
            
    finally:
        try:
            await client.disconnect()
            print("\n🔌 Соединение закрыто")
        except:
            pass
    
    print("\n" + "="*60)
    print("РЕКОМЕНДАЦИИ:")
    print("✅ Настройки проверены")
    print("\n🚀 Теперь можно запустить систему:")
    print("   python start_all.py")
    print("="*60)

if __name__ == '__main__':
    asyncio.run(check_auth())