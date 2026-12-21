import asyncio
import logging
import re
from datetime import datetime, timedelta
from telethon import TelegramClient, events
from telethon.errors import RPCError, SessionPasswordNeededError
from telethon.tl.types import ChannelParticipantsAdmins
import socks

from config import API_ID, API_HASH, SESSION_PATH, MIN_STARS, IGNORE_FREE_COMMENTS, IGNORE_ADMINS
from config import BOT_USE_PROXY, BOT_PROXY_HOST, BOT_PROXY_PORT, BOT_PROXY_USERNAME, BOT_PROXY_PASSWORD
from db import db

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class StarsParser:
    def __init__(self):
        self.client = None
        self.monitored_channels = {}
        self.channel_handlers = {}
        self.is_connected = False
        self.stop_requested = False
        self.event_check_interval = 5
        self.event_check_task = None
        self.user_notification_cd = {}
    
    async def init_client(self):
        """Инициализация Telegram клиента"""
        try:
            proxy = None
            if BOT_USE_PROXY and BOT_PROXY_HOST:
                proxy = (socks.SOCKS5, BOT_PROXY_HOST, BOT_PROXY_PORT, True, 
                        BOT_PROXY_USERNAME, BOT_PROXY_PASSWORD)
                logger.info(f"Использую прокси: {BOT_PROXY_HOST}:{BOT_PROXY_PORT}")
            
            self.client = TelegramClient(
                str(SESSION_PATH),
                API_ID,
                API_HASH,
                proxy=proxy,
                connection_retries=3,
                request_retries=3,
                timeout=30
            )
            
            await self.client.connect()
            
            if not await self.client.is_user_authorized():
                logger.error("❌ Клиент не авторизован. Запустите auth_client.py")
                return False
            
            me = await self.client.get_me()
            logger.info(f"✅ Успешное подключение: {me.first_name} (@{me.username}) ID: {me.id}")
            self.is_connected = True
            return True
            
        except SessionPasswordNeededError:
            logger.error("❌ Требуется двухфакторная аутентификация")
            return False
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def load_channels(self):
        """Загрузка активных каналов из базы"""
        channels = db.get_all_channels(active_only=True)
        self.monitored_channels = {}
        
        logger.info(f"📋 Загружаю каналы из базы ({len(channels)} каналов):")
        
        for channel_id, channel_name in channels:
            try:
                entity = await self.client.get_entity(channel_id)
                self.monitored_channels[channel_id] = {
                    'id': channel_id,
                    'name': channel_name,
                    'entity': entity,
                    'title': entity.title if hasattr(entity, 'title') else channel_name
                }
                logger.info(f"  ✅ {entity.title if hasattr(entity, 'title') else channel_name} ({channel_id})")
            except ValueError:
                try:
                    if channel_name.startswith('@'):
                        entity = await self.client.get_entity(channel_name)
                        self.monitored_channels[channel_id] = {
                            'id': channel_id,
                            'name': channel_name,
                            'entity': entity,
                            'title': entity.title if hasattr(entity, 'title') else channel_name
                        }
                        logger.info(f"  ✅ {entity.title if hasattr(entity, 'title') else channel_name} (через username)")
                except Exception as e:
                    logger.warning(f"  ❌ {channel_name}: {e}")
            except Exception as e:
                logger.warning(f"  ❌ {channel_name}: {e}")
        
        logger.info(f"✅ Загружено {len(self.monitored_channels)} каналов")
        return len(self.monitored_channels)
    
    async def send_comment_notification(self, user_id, username, full_name, channel_name, stars, total_comments, total_stars):
        """Отправка уведомления о комментарии"""
        try:
            current_time = datetime.now()
            if user_id in self.user_notification_cd:
                last_notification = self.user_notification_cd[user_id]
                if current_time - last_notification < timedelta(minutes=1):
                    logger.debug(f"⏳ Кулдаун для пользователя {user_id}")
                    return False
            
            dest_channel = db.get_destination_channel('notifications')
            if not dest_channel:
                dest_channel = db.get_destination_channel('stats')
                if not dest_channel:
                    logger.warning("❌ Не настроен канал для уведомлений")
                    return False
            
            username_display = f"@{username}" if username else f"ID: {user_id}"
            full_name_display = full_name if full_name else "Без имени"
            
            message = (
                f"📨 Новый комментарий с оплатой!\n\n"
                f"📺 Канал: {channel_name}\n"
                f"⭐ Звезд: {stars}\n"
                f"👤 Пользователь: {username_display}\n"
                f"📝 Имя: {full_name_display}\n"
                f"📊 Всего комментариев: {total_comments}\n"
                f"💰 Всего звезд: {total_stars}\n\n"
                f"🕐 Время: {datetime.now().strftime('%H:%M:%S %d.%m.%Y')}"
            )
            
            await self.client.send_message(
                entity=dest_channel['chat_id'],
                message=message
            )
            
            self.user_notification_cd[user_id] = current_time
            logger.info(f"✅ Уведомление отправлено в {dest_channel['chat_name']}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Ошибка отправки уведомления: {e}")
            return False
    
    def extract_stars_from_message(self, msg):
        """Улучшенное извлечение звезд из сообщения"""
        stars = 0
        is_free = True
        
        logger.debug(f"🔍 Анализ сообщения ID {msg.id}:")
        
        if hasattr(msg, 'paid_message_stars') and msg.paid_message_stars:
            stars = msg.paid_message_stars
            is_free = False
            logger.info(f"  ✅ Найдено через paid_message_stars: {stars} звезд")
            return stars, is_free
        
        if hasattr(msg, 'paid') and hasattr(msg.paid, 'stars'):
            stars = msg.paid.stars
            is_free = False
            logger.info(f"  ✅ Найдено через msg.paid.stars: {stars} звезд")
            return stars, is_free
        
        if hasattr(msg, 'paid') and hasattr(msg.paid, 'amount'):
            stars = msg.paid.amount
            is_free = False
            logger.info(f"  ✅ Найдено через msg.paid.amount: {stars} звезд")
            return stars, is_free
        
        if hasattr(msg, 'paid') and isinstance(msg.paid, bool) and msg.paid:
            stars = 1  # Минимальное количество
            is_free = False
            logger.info(f"  ✅ Найдено через bool msg.paid: {stars} звезд")
            return stars, is_free
        
        if hasattr(msg, 'media') and hasattr(msg.media, 'paid'):
            if hasattr(msg.media.paid, 'stars'):
                stars = msg.media.paid.stars
                is_free = False
                logger.info(f"  ✅ Найдено через msg.media.paid.stars: {stars} звезд")
                return stars, is_free
        
        text = msg.text or msg.message or ''
        if text:
            star_count = text.count('⭐')
            if star_count > 0:
                stars = star_count
                is_free = False
                logger.info(f"  ✅ Найдено {stars} звезд в тексте")
                return stars, is_free
            
            star_patterns = [
                r'(\d+)\s*звезд[ыа]?',
                r'(\d+)\s*star',
                r'⭐\s*(\d+)',
                r'🌟\s*(\d+)'
            ]
            
            for pattern in star_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    stars = int(match.group(1))
                    is_free = False
                    logger.info(f"  ✅ Найдено {stars} звезд по паттерну '{pattern}'")
                    return stars, is_free
        
        paid_attrs = [attr for attr in dir(msg) if 'paid' in attr.lower()]
        for attr in paid_attrs:
            try:
                value = getattr(msg, attr)
                if isinstance(value, (int, float)) and value > 0:
                    stars = int(value)
                    is_free = False
                    logger.info(f"  ✅ Найдено через {attr}: {stars} звезд")
                    return stars, is_free
            except:
                pass
        
        logger.debug(f"  ❌ Звезды не найдены в сообщении")
        return stars, is_free
    
    async def handle_message(self, event):
        """Обработка входящих сообщений"""
        try:
            msg = event.message
            
            logger.info(f"📨 Получено сообщение ID {msg.id}")
            
            if not msg:
                logger.debug(f"Пропускаем пустое сообщение")
                return
            
            chat = await event.get_chat()
            channel_id = str(chat.id)
            
            logger.debug(f"Канал ID: {channel_id}, Тип: {type(chat).__name__}")
            
            if channel_id not in self.monitored_channels:
                logger.debug(f"Канал {channel_id} не отслеживается, проверяю по username")
                channel_username = getattr(chat, 'username', None)
                if channel_username:
                    for cid, channel_data in self.monitored_channels.items():
                        entity = channel_data.get('entity')
                        if hasattr(entity, 'username') and entity.username == channel_username:
                            channel_id = cid
                            logger.debug(f"Найден канал по username: {channel_username} -> {channel_id}")
                            break
                    else:
                        logger.debug(f"Канал {channel_username} не найден в отслеживаемых")
                        return
                else:
                    logger.debug(f"Канал {channel_id} не отслеживается и нет username")
                    return
            
            logger.debug(f"Канал {channel_id} отслеживается")
            
            sender = await event.get_sender()
            if not sender:
                logger.debug(f"Не удалось получить информацию об отправителе")
                return
            
            user_id = sender.id
            
            if IGNORE_ADMINS:
                try:
                    channel_entity = self.monitored_channels[channel_id]['entity']
                    participants = await self.client.get_participants(
                        channel_entity,
                        filter=ChannelParticipantsAdmins
                    )
                    admin_ids = [p.id for p in participants]
                    if user_id in admin_ids:
                        logger.debug(f"👮 Пропускаем комментарий администратора {user_id}")
                        return
                except Exception as e:
                    logger.debug(f"Не удалось проверить администраторов: {e}")
            
            username = getattr(sender, 'username', '')
            first_name = getattr(sender, 'first_name', '')
            last_name = getattr(sender, 'last_name', '')
            full_name = f"{first_name or ''} {last_name or ''}".strip()
            
            stars, is_free = self.extract_stars_from_message(msg)
            
            logger.info(f"💬 Сообщение от {user_id} ({username}): stars={stars}, is_free={is_free}")
            
            if IGNORE_FREE_COMMENTS and is_free:
                logger.debug(f"Пропускаем бесплатный комментарий от {user_id}")
                return
            
            if stars < MIN_STARS:
                logger.debug(f"Пропускаем комментарий с {stars} звездами (минимум {MIN_STARS}) от {user_id}")
                return
            
            user_stats = db.get_user_stats(user_id)
            total_comments = user_stats.get('total_comments', 0)
            total_stars = user_stats.get('total_stars', 0)
            
            comment_data = {
                'message_id': msg.id,
                'user_id': user_id,
                'username': username,
                'full_name': full_name,
                'channel_id': channel_id,
                'channel_name': self.monitored_channels[channel_id].get('title', self.monitored_channels[channel_id]['name']),
                'stars_detected': stars,
                'message_text': msg.text or msg.message or '',
                'is_free': is_free
            }
            
            success = db.save_comment(comment_data)
            
            if success:
                logger.info(f"💾 Сохранен комментарий от {username or user_id} - {stars} ⭐")
                
                await self.send_comment_notification(
                    user_id=user_id,
                    username=username,
                    full_name=full_name,
                    channel_name=self.monitored_channels[channel_id]['name'],
                    stars=stars,
                    total_comments=total_comments + 1,
                    total_stars=total_stars + stars
                )
            else:
                logger.error(f"❌ Ошибка сохранения комментария от {user_id}")
            
        except Exception as e:
            logger.error(f"❌ Ошибка обработки сообщения: {e}")
            import traceback
            traceback.print_exc()
    
    async def monitor_channels(self):
        """Мониторинг каналов"""
        for handler in self.channel_handlers.values():
            self.client.remove_event_handler(handler)
        self.channel_handlers.clear()
        
        if not self.monitored_channels:
            logger.warning("⚠️ Нет активных каналов для отслеживания")
            return
        
        logger.info(f"👁 Начинаю отслеживание {len(self.monitored_channels)} каналов:")
        
        for channel_id, channel_data in self.monitored_channels.items():
            try:
                entity = channel_data['entity']
                
                @self.client.on(events.NewMessage(chats=entity))
                async def handler(event, channel_id=channel_id):
                    await self.handle_message(event)
                
                self.channel_handlers[channel_id] = handler
                logger.info(f"  ✅ {channel_data.get('title', channel_data['name'])}")
                
            except Exception as e:
                logger.error(f"  ❌ Ошибка регистрации канала {channel_id}: {e}")
    
    async def check_parser_events(self):
        """Проверка событий от бота"""
        while not self.stop_requested:
            try:
                events = db.get_pending_events()
                for event in events:
                    if event['event_type'] == 'channel_added':
                        logger.info(f"🔄 Получено уведомление о добавлении канала")
                        await self.reload_channels()
                    elif event['event_type'] == 'channel_removed':
                        logger.info(f"🔄 Получено уведомление об удалении канала")
                        await self.reload_channels()
                    
                    db.mark_event_processed(event['id'])
                
                db.clear_processed_events()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Ошибка при проверке событий: {e}")
            
            try:
                await asyncio.sleep(self.event_check_interval)
            except asyncio.CancelledError:
                break
    
    async def reload_channels(self):
        """Перезагрузка каналов"""
        logger.info("🔄 Перезагружаю список каналов...")
        old_count = len(self.monitored_channels)
        await self.load_channels()
        
        if self.is_connected:
            await self.monitor_channels()
        
        new_count = len(self.monitored_channels)
        logger.info(f"✅ Теперь отслеживается {new_count} каналов (было {old_count})")
    
    async def stop(self):
        """Корректная остановка парсера"""
        logger.info("🛑 Запрос на остановку парсера...")
        self.stop_requested = True
        
        if self.event_check_task and not self.event_check_task.done():
            self.event_check_task.cancel()
            try:
                await self.event_check_task
            except asyncio.CancelledError:
                logger.info("✅ Задача проверки событий отменена")
            except Exception as e:
                logger.error(f"Ошибка при отмене задачи: {e}")
        
        if self.client and self.client.is_connected():
            await self.client.disconnect()
            logger.info("✅ Клиент парсера отключен")
        
        self.is_connected = False
        logger.info("✅ Парсер остановлен")
    
    async def run(self):
        """Основной цикл работы парсера"""
        logger.info("🚀 Запуск парсера...")
        
        try:
            if not self.is_connected:
                logger.info("Инициализация клиента парсера...")
                if not await self.init_client():
                    logger.error("❌ Не удалось подключить парсер")
                    return
            
            channel_count = await self.load_channels()
            if channel_count == 0:
                logger.warning("⚠️ Нет активных каналов для отслеживания")
            
            await self.monitor_channels()
            
            self.event_check_task = asyncio.create_task(self.check_parser_events())
            
            logger.info("✅ Парсер запущен и работает!")
            logger.info(f"📊 Отслеживается {len(self.monitored_channels)} каналов")
            logger.info("🛑 Для остановки нажмите Ctrl+C")
            
            await self.client.run_until_disconnected()
            
        except KeyboardInterrupt:
            logger.info("🛑 Остановка парсера по запросу пользователя...")
        except Exception as e:
            logger.error(f"❌ Ошибка в парсере: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.stop()

def get_parser():
    """Получение инстанса парсера"""
    return StarsParser()

async def main():
    """Запуск парсера как отдельного приложения"""
    parser = get_parser()
    
    try:
        await parser.run()
    except KeyboardInterrupt:
        logger.info("🛑 Парсер остановлен пользователем")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}")

if __name__ == '__main__':
    asyncio.run(main())