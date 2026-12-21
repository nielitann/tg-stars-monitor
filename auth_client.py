import os
import asyncio
from telethon import TelegramClient
from telethon.tl import functions
import sys

async def main():
    print("🇰🇿 Авторизация для казахстанского номера")
    print("=" * 60)
    
    API_ID = int(os.getenv('TG_API_ID', '0'))
    API_HASH = os.getenv('TG_API_HASH', '')
    
    client = TelegramClient('parser_session', API_ID, API_HASH)
    
    try:
        await client.connect()
        print("✅ Подключено к Telegram")
        
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Уже авторизован как: {me.first_name}")
            return
        
        print("\n📱 Введите номер в одном из форматов:")
        print("1. +79990000000 (с +7, но код Казахстана)")
        print("2. 79990000000  (без плюса)")
        print("3. +7 999 0000000 (с пробелами)")
        
        phone = input("\nНомер: ").strip()
        
        phone_clean = phone.replace(" ", "").replace("(", "").replace(")", "").replace("-", "")
        
        print(f"\n🔄 Отправляю код на номер: {phone_clean}")
        
        try:
            sent_code = await client.send_code_request(phone_clean)
            print(f"✅ Запрос отправлен. Тип: {sent_code.type}")
            
            if "app" in str(sent_code.type).lower():
                print("\n⚠️ Код будет отправлен в приложение Telegram")
                print("1. Проверьте уведомления в Telegram")
                print("2. Если не пришел, откройте настройки → Устройства")
                print("3. Или попробуйте 'Не получили код?' → 'Отправить SMS'")
            else:
                print("\n📲 Код будет отправлен по SMS")
            
            import time
            for i in range(30):
                print(f"\r⏳ Ожидание кода... {30-i} сек", end="", flush=True)
                time.sleep(1)
            print()
            
            code = input("\n🔢 Введите 5-значный код: ").strip()
            
            try:
                await client.sign_in(phone=phone_clean, code=code)
                print("✅ Вход успешен!")
            except Exception as e:
                if "password" in str(e).lower():
                    print("🔐 Нужен пароль 2FA")
                    password = input("Введите пароль 2FA: ")
                    await client.sign_in(password=password)
                    print("✅ Вход с 2FA успешен!")
                else:
                    print(f"❌ Ошибка входа: {e}")
                    raise
            
        except Exception as e:
            print(f"❌ Ошибка отправки кода: {e}")
            print("\nПопробуйте другой формат номера или QR-код")
            return
        
        me = await client.get_me()
        print(f"\n🎉 Авторизация успешна!")
        print(f"👤 Имя: {me.first_name}")
        print(f"📱 Телефон: {me.phone}")
        print(f"🆔 ID: {me.id}")
        
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if client.is_connected():
            await client.disconnect()
            print("\n🔌 Отключено")

if __name__ == '__main__':
    asyncio.run(main())