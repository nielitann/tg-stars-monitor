import os
import asyncio
from telethon.tl import functions
from telethon import TelegramClient
from telethon.errors import ApiIdInvalidError

async def test_api():
    print("🔍 Проверка API ID и HASH...")
    
    client = TelegramClient(None, API_ID, API_HASH)
    
    try:
        await client.connect()
        print("✅ Подключение успешно")
        
        result = await client(functions.help.GetConfigRequest())
        print(f"✅ API работает. DC: {result.this_dc}")
        
        return True
    except ApiIdInvalidError:
        print("❌ Неверный API_ID или API_HASH")
        return False
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return False
    finally:
        await client.disconnect()

API_ID = int(os.getenv('TG_API_ID', '0'))
API_HASH = os.getenv('TG_API_HASH', '')

if __name__ == '__main__':
    asyncio.run(test_api())