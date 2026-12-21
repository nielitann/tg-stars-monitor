import os
import asyncio
from telethon.tl import functions
from telethon import TelegramClient

async def check_phone():
    phone = input("Введите номер телефона (+79991234567): ")
    
    client = TelegramClient(None, API_ID, API_HASH)
    
    try:
        await client.connect()
        result = await client.send_code_request(phone)
        print(f"✅ Код может быть отправлен. Тип: {result.type}")
        return True
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return False
    finally:
        await client.disconnect()

API_ID = int(os.getenv('TG_API_ID', '0'))
API_HASH = os.getenv('TG_API_HASH', '')

if __name__ == '__main__':
    asyncio.run(check_phone())