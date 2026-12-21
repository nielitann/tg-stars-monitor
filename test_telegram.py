#!/usr/bin/env python3
"""
Тест доступности Telegram API
"""

import asyncio
from telethon import TelegramClient
import time

async def test():
    print("="*60)
    print("ТЕСТ ДОСТУПНОСТИ TELEGRAM")
    print("="*60)
    
    try:
        print("1. Проверяю доступность API...")
        import socket
        socket.setdefaulttimeout(5)
        
        servers = [
            ('149.154.167.50', 443),  # Основной сервер
            ('149.154.167.51', 443),  # Резервный
            ('149.154.167.40', 443),
        ]
        
        for server, port in servers:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3)
                result = sock.connect_ex((server, port))
                if result == 0:
                    print(f"✅ Сервер {server}:{port} доступен")
                else:
                    print(f"❌ Сервер {server}:{port} недоступен (код: {result})")
                sock.close()
            except Exception as e:
                print(f"❌ Ошибка подключения к {server}:{port} - {e}")
        
        print("\n2. Пробую получить DC информацию...")
        from telethon.network import ConnectionTcpFull
        from telethon import functions
        
        client = TelegramClient('test_session', 12345, '12345')
        await client.connect()
        
        try:
            result = await client(functions.help.GetConfigRequest())
            print(f"✅ Telegram API доступен! DC count: {len(result.dc_options)}")
            
            for dc in result.dc_options[:3]:
                print(f"   DC {dc.id}: {dc.ip_address}:{dc.port}")
            
            return True
        except Exception as e:
            print(f"❌ Ошибка при получении конфигурации: {e}")
            return False
        finally:
            await client.disconnect()
            
    except Exception as e:
        print(f"❌ Общая ошибка: {e}")
        return False

if __name__ == '__main__':
    asyncio.run(test())