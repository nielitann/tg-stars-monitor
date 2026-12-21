import os
import asyncio
import sys
import subprocess
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError

def generate_console_qr(qr_url):
    """Генерирует QR-код в консоли ASCII символами"""
    try:
        import qrcode_terminal
        
        print("\n" + "="*60)
        print("📲 QR-КОД ДЛЯ СКАНИРОВАНИЯ")
        print("="*60)
        print("1. Откройте Telegram на телефоне")
        print("2. Настройки → Устройства → Подключить устройство")
        print("3. Нажмите 'Подключить по QR-коду'")
        print("4. Сканируйте код ниже:")
        print("="*60 + "\n")
        
        qrcode_terminal.draw(qr_url)
        return True
    except ImportError:
        print("\n❌ Библиотека qrcode-terminal не установлена.")
        print("📲 Ссылка для авторизации (откройте в браузере):")
        print(qr_url)
        print("\n💡 Для удобства установите: pip install qrcode-terminal")
        return False

async def main():
    print("🔐 АВТОРИЗАЦИЯ ПО QR-КОДУ (с поддержкой 2FA)")
    print("=" * 70)
    
    API_ID = int(os.getenv('TG_API_ID', '0'))
    API_HASH = os.getenv('TG_API_HASH', '')
    
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    
    try:
        await client.connect()
        print("✅ Подключено к Telegram")
        
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Уже авторизован как: {me.first_name}")
            print(f"📱 Телефон: {me.phone}")
            
            session_string = client.session.save()
            with open('parser_session', 'w', encoding='utf-8') as f:
                f.write(session_string)
            with open('session_backup.txt', 'w', encoding='utf-8') as f:
                f.write(f"API_ID: {API_ID}\nAPI_HASH: {API_HASH}\nSESSION: {session_string}\n")
            print("✅ Сессия сохранена")
            return
        
        print("\n🔄 Запрашиваю QR-код для авторизации...")
        
        qr_login = await client.qr_login()
        qr_url = qr_login.url
        
        qr_displayed = generate_console_qr(qr_url)
        
        if not qr_displayed:
            try:
                print("\n⚡ Пытаюсь установить qrcode-terminal...")
                subprocess.check_call([sys.executable, "-m", "pip", "install", "qrcode-terminal"])
                import qrcode_terminal
                qrcode_terminal.draw(qr_url)
                print("✅ QR-код отображён после установки библиотеки")
            except Exception as e:
                print(f"⚠️ Не удалось отобразить QR, используйте ссылку: {qr_url}")
        
        print("\n" + "="*60)
        print("⏳ Ожидание сканирования QR-кода...")
        print("Для отмены нажмите Ctrl+C")
        print("="*60)
        
        try:
            await asyncio.wait_for(qr_login.wait(), timeout=120)
            
            if await client.is_user_authorized():
                me = await client.get_me()
                print(f"\n🎉 АВТОРИЗАЦИЯ УСПЕШНА!")
                print(f"👤 Имя: {me.first_name}")
                print(f"📱 Телефон: {me.phone}")
                
                session_string = client.session.save()
                with open('parser_session', 'w', encoding='utf-8') as f:
                    f.write(session_string)
                with open('session_backup.txt', 'w', encoding='utf-8') as f:
                    f.write(f"API_ID: {API_ID}\nAPI_HASH: {API_HASH}\nSESSION: {session_string}\n")
                
                print("\n✅ Сессия сохранена")
                return
            else:
                print("\n❌ QR-код не был отсканирован")
                
        except asyncio.TimeoutError:
            print("\n⌛ Время ожидания истекло (2 минуты)")
            print("Перезапустите скрипт для генерации нового QR-кода")
            
        except SessionPasswordNeededError:
            print("\n🔐 Аккаунт защищён двухфакторным паролём (2FA).")
            password = input("Введите пароль 2FA: ").strip()
            if not password:
                print("❌ Пароль не введён, авторизация отменена.")
                return
            
            await client.sign_in(password=password)
            
            if await client.is_user_authorized():
                me = await client.get_me()
                print(f"\n🎉 АВТОРИЗАЦИЯ С 2FA УСПЕШНА!")
                print(f"👤 Имя: {me.first_name}")
                print(f"📱 Телефон: {me.phone}")
                
                session_string = client.session.save()
                with open('parser_session', 'w', encoding='utf-8') as f:
                    f.write(session_string)
                with open('session_backup.txt', 'w', encoding='utf-8') as f:
                    f.write(f"API_ID: {API_ID}\nAPI_HASH: {API_HASH}\nSESSION: {session_string}\n")
                
                print("\n✅ Сессия сохранена")
                return
            else:
                print("❌ Не удалось авторизоваться после ввода пароля 2FA.")
                
    except SessionPasswordNeededError:
        print("\n🔐 Требуется пароль двухфакторной аутентификации.")
        password = input("Введите пароль 2FA: ").strip()
        if not password:
            print("❌ Пароль не введён.")
            return
        await client.sign_in(password=password)
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Авторизован как: {me.first_name}")
            session_string = client.session.save()
            with open('parser_session', 'w', encoding='utf-8') as f:
                f.write(session_string)
            with open('session_backup.txt', 'w', encoding='utf-8') as f:
                f.write(f"API_ID: {API_ID}\nAPI_HASH: {API_HASH}\nSESSION: {session_string}\n")
            print("✅ Сессия сохранена")
        else:
            print("❌ Не удалось авторизоваться.")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if client.is_connected():
            await client.disconnect()
            print("\n🔌 Отключено от Telegram")

if __name__ == '__main__':
    try:
        import qrcode_terminal
    except ImportError:
        print("📦 Устанавливаю qrcode-terminal...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "qrcode-terminal"])
        print("✅ Библиотека установлена")
    
    asyncio.run(main())