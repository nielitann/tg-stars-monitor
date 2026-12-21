#!/usr/bin/env python3
"""
Тестовый парсер для проверки структуры платных сообщений
"""

import asyncio
import logging
from datetime import datetime
from telethon import TelegramClient
from telethon.tl.types import ChannelParticipantsAdmins
import json

from config import API_ID, API_HASH, SESSION_PATH

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG
)
logger = logging.getLogger(__name__)

class TestMessageParser:
    def __init__(self):
        self.client = None
    
    async def init_client(self):
        """Инициализация клиента"""
        try:
            self.client = TelegramClient(
                str(SESSION_PATH),
                API_ID,
                API_HASH
            )
            
            await self.client.connect()
            
            if not await self.client.is_user_authorized():
                logger.error("❌ Клиент не авторизован")
                return False
            
            me = await self.client.get_me()
            logger.info(f"✅ Успешное подключение: {me.first_name} (@{me.username})")
            return True
            
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации: {e}")
            return False
    
    def analyze_message_structure(self, msg):
        """Анализ структуры сообщения"""
        logger.info(f"\n{'='*80}")
        logger.info(f"📨 АНАЛИЗ СООБЩЕНИЯ ID: {msg.id}")
        logger.info(f"{'='*80}")
        
        logger.info(f"📅 Дата: {msg.date}")
        logger.info(f"👤 Отправитель ID: {msg.sender_id}")
        logger.info(f"💬 Текст: {msg.text[:200] if msg.text else 'Нет текста'}")
        
        logger.info(f"\n📋 ВСЕ АТРИБУТЫ СООБЩЕНИЯ:")
        all_attrs = [attr for attr in dir(msg) if not attr.startswith('_')]
        for attr in all_attrs:
            try:
                value = getattr(msg, attr)
                if value and attr.lower().find('paid') != -1 or attr.lower().find('star') != -1:
                    logger.info(f"  ⭐ {attr}: {value}")
                elif isinstance(value, (str, int, float, bool)) and value:
                    logger.info(f"  📌 {attr}: {value}")
            except:
                pass
        
        logger.info(f"\n🔍 АТРИБУТЫ С 'PAID':")
        paid_attrs = [attr for attr in dir(msg) if 'paid' in attr.lower()]
        for attr in paid_attrs:
            try:
                value = getattr(msg, attr)
                logger.info(f"  💰 {attr}: {value} (тип: {type(value).__name__})")
                
                if not isinstance(value, (str, int, float, bool, type(None))):
                    logger.info(f"    📂 Атрибуты объекта {attr}:")
                    sub_attrs = [sub for sub in dir(value) if not sub.startswith('_')]
                    for sub_attr in sub_attrs:
                        try:
                            sub_value = getattr(value, sub_attr)
                            logger.info(f"      🎯 {attr}.{sub_attr}: {sub_value}")
                        except:
                            pass
            except Exception as e:
                logger.info(f"  ❌ {attr}: Ошибка получения - {e}")
        
        if hasattr(msg, 'media'):
            logger.info(f"\n🎬 АТРИБУТЫ MEDIA:")
            media_attrs = [attr for attr in dir(msg.media) if not attr.startswith('_')]
            for attr in media_attrs:
                try:
                    value = getattr(msg.media, attr)
                    if value:
                        logger.info(f"  📷 media.{attr}: {value}")
                except:
                    pass
        
        logger.info(f"\n🔎 ПРОВЕРКА НА ПЛАТНОЕ СООБЩЕНИЕ:")
        
        if hasattr(msg, 'paid_message_stars'):
            stars = msg.paid_message_stars
            logger.info(f"  ✅ paid_message_stars: {stars} звезд")
        
        elif hasattr(msg, 'paid') and hasattr(msg.paid, 'stars'):
            stars = msg.paid.stars
            logger.info(f"  ✅ msg.paid.stars: {stars} звезд")
        
        elif hasattr(msg, 'paid') and hasattr(msg.paid, 'amount'):
            stars = msg.paid.amount
            logger.info(f"  ✅ msg.paid.amount: {stars} звезд")
        
        elif hasattr(msg, 'paid') and isinstance(msg.paid, bool) and msg.paid:
            logger.info(f"  ✅ msg.paid: True (платное, но количество неизвестно)")
        
        elif hasattr(msg, 'media') and hasattr(msg.media, 'paid'):
            if hasattr(msg.media.paid, 'stars'):
                stars = msg.media.paid.stars
                logger.info(f"  ✅ msg.media.paid.stars: {stars} звезд")
        
        else:
            logger.info(f"  ❌ Платные атрибуты не найдены")
            
            if msg.text and '⭐' in msg.text:
                star_count = msg.text.count('⭐')
                logger.info(f"  ⚠️  Найдены {star_count} звезд в тексте сообщения")
        
        logger.info(f"{'='*80}\n")
    
    async def monitor_channel(self, channel_id):
        """Мониторинг канала"""
        try:
            entity = await self.client.get_entity(channel_id)
            logger.info(f"👁 Начинаю мониторинг канала: {entity.title}")
            
            logger.info(f"\n📊 ПОЛУЧАЮ ПОСЛЕДНИЕ 20 СООБЩЕНИЙ:")
            async for message in self.client.iter_messages(entity, limit=20):
                self.analyze_message_structure(message)
            
            logger.info(f"\n🔄 НАЧИНАЮ РЕАЛЬНЫЙ МОНИТОРИНГ (нажмите Ctrl+C для остановки)...")
            
            @self.client.on(events.NewMessage(chats=entity))
            async def handler(event):
                logger.info(f"\n🎯 НОВОЕ СООБЩЕНИЕ В РЕАЛЬНОМ ВРЕМЕНИ!")
                self.analyze_message_structure(event.message)
                
                try:
                    with open('message_dump.json', 'a') as f:
                        msg_data = {
                            'id': event.message.id,
                            'date': str(event.message.date),
                            'text': event.message.text,
                            'sender_id': event.message.sender_id,
                            'attrs': {}
                        }
                        
                        for attr in dir(event.message):
                            if not attr.startswith('_'):
                                try:
                                    value = getattr(event.message, attr)
                                    if isinstance(value, (str, int, float, bool, type(None))):
                                        msg_data['attrs'][attr] = value
                                except:
                                    pass
                        
                        json.dump(msg_data, f, ensure_ascii=False, default=str)
                        f.write('\n')
                        logger.info(f"💾 Сообщение сохранено в message_dump.json")
                        
                except Exception as e:
                    logger.error(f"Ошибка сохранения: {e}")
            
            await self.client.run_until_disconnected()
            
        except Exception as e:
            logger.error(f"❌ Ошибка мониторинга канала: {e}")
            import traceback
            traceback.print_exc()
    
    async def run(self):
        """Запуск тестового парсера"""
        logger.info("🚀 Запуск тестового парсера...")
        
        if not await self.init_client():
            return
        
        try:
            channel_input = input("Введите ID канала для мониторинга (например, -1001234567890): ").strip()
            
            if not channel_input:
                logger.error("❌ ID канала не введен")
                return
            
            await self.monitor_channel(channel_input)
            
        except KeyboardInterrupt:
            logger.info("\n🛑 Мониторинг остановлен пользователем")
        except Exception as e:
            logger.error(f"❌ Ошибка: {e}")
        finally:
            if self.client and self.client.is_connected():
                await self.client.disconnect()
                logger.info("✅ Клиент отключен")

if __name__ == '__main__':
    from telethon import events
    
    parser = TestMessageParser()
    asyncio.run(parser.run())