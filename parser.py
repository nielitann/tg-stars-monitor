import asyncio
import logging
import re
import os
from datetime import datetime, timedelta
from telethon import TelegramClient, events
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.types import ChannelParticipantsAdmins, Message, PeerChannel, PeerChat, InputPeerChannel, InputPeerChat
from telethon.errors import RPCError, SessionPasswordNeededError, ChannelPrivateError, ChatAdminRequiredError
from telethon.sessions import StringSession
import socks
from telegram import Bot as TelegramBot
from telegram.error import TelegramError

from config import API_ID, API_HASH, SESSION_PATH, MIN_STARS, IGNORE_FREE_COMMENTS, IGNORE_ADMINS, BOT_TOKEN
from config import BOT_USE_PROXY, BOT_PROXY_HOST, BOT_PROXY_PORT, BOT_PROXY_USERNAME, BOT_PROXY_PASSWORD
from config import ENABLE_INVITATIONS, MIN_STARS_FOR_INVITATION
from db import db
from invitation_manager import InvitationManager

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class StarsParser:
    def __init__(self):
        self.client = None
        self.bot = None  # Бот для отправки уведомлений
        self.invitation_manager = None  # Менеджер приглашений
        self.monitored_channels = {}
        self.channel_handlers = {}
        self.is_connected = False
        self.stop_requested = False
        self.event_check_interval = 5
        self.event_check_task = None
        self.user_notification_cd = {}
        self.parser_id = None
    
    async def test_destination_channels(self):
        """Тестирование всех каналов назначения с использованием бота"""
        logger.info("🔍 Тестирую каналы назначения через бота...")
    
        try:
            channels = db.get_all_destination_channels()
        
            if not channels:
                logger.warning("❌ Нет настроенных каналов назначения")
                return
        
            logger.info(f"📡 Проверяю {len(channels)} каналов назначения")
        
            for channel in channels:
                if not channel.get('is_active', True):
                    logger.info(f"  ⚠️ Пропускаю неактивный канал: {channel['chat_name']}")
                    continue
            
                chat_id = channel['chat_id']
                chat_name = channel['chat_name']
                purpose = channel['purpose']
            
                logger.info(f"  📋 Проверяю канал: {chat_name}")
                logger.info(f"     Назначение: {purpose}")
                logger.info(f"     ID: {chat_id}")
            
                test_message = (
                    f"✅ Тестовое сообщение от бота-парсера\n\n"
                    f"📝 Канал: {chat_name}\n"
                    f"🎯 Назначение: {purpose}\n"
                    f"🕐 Время: {datetime.now().strftime('%H:%M:%S %d.%m.%Y')}\n\n"
                    f"Если вы видите это сообщение, канал настроен корректно!"
                )
            
                success = False
                try:
                    if self.bot:
                        await self.bot.send_message(
                            chat_id=chat_id,
                            text=test_message
                        )
                        success = True
                        logger.info(f"    ✅ Канал {chat_name} работает корректно через бота!")
                    else:
                        logger.warning(f"    ⚠️ Бот не инициализирован для {chat_name}")
                    
                        try:
                            entity = await self.get_destination_entity(chat_id)
                            await self.client.send_message(entity, test_message)
                            success = True
                            logger.info(f"    ✅ Канал {chat_name} работает через Telethon клиент")
                        except Exception as e:
                            logger.warning(f"    ❌ Telethon клиент тоже не имеет доступа: {e}")
                        
                except Exception as e:
                    logger.warning(f"    ⚠️ Канал {chat_name} недоступен для бота. Ошибка: {e}")
                
                    logger.info(f"    💡 Решения:")
                    logger.info(f"      1. Добавьте бота в канал как администратора")
                    logger.info(f"      2. Убедитесь, что у бота есть права на отправку сообщений")
                    logger.info(f"      3. Проверьте ID канала: {chat_id}")
                    logger.info(f"      4. Убедитесь, что бот не заблокирован в канале")
            
                logger.info(f"    {'='*40}")
        
            logger.info("✅ Тестирование каналов назначения завершено")
        
        except Exception as e:
            logger.error(f"❌ Ошибка тестирования каналов назначения: {e}")
        import traceback
        traceback.print_exc()

    async def init_client(self):
        """Инициализация Telegram клиента для Telethon 1.42.0"""
        try:
            proxy = None
            if BOT_USE_PROXY and BOT_PROXY_HOST:
                proxy = (socks.SOCKS5, BOT_PROXY_HOST, BOT_PROXY_PORT, True, 
                        BOT_PROXY_USERNAME, BOT_PROXY_PASSWORD)
                logger.info(f"Использую прокси: {BOT_PROXY_HOST}:{BOT_PROXY_PORT}")
            else:
                logger.info("⚠️ Прокси отключен в конфигурации")
            
            session_string = None
            session_file = str(SESSION_PATH)
            
            if os.path.exists(session_file):
                try:
                    with open(session_file, 'r', encoding='utf-8') as f:
                        session_string = f.read().strip()
                    logger.info(f"✅ Сессия загружена из файла: {session_file}")
                except Exception as e:
                    logger.error(f"❌ Ошибка чтения файла сессии: {e}")
                    return False
            else:
                logger.error(f"❌ Файл сессии не найден: {session_file}")
                return False
            
            self.client = TelegramClient(
                StringSession(session_string),
                API_ID,
                API_HASH,
                proxy=proxy,
                connection_retries=3,
                request_retries=3,
                timeout=30,
                device_model="Stars Parser",
                system_version="1.0",
                app_version="1.0",
                system_lang_code="ru",
                lang_code="ru"
            )
            
            await self.client.connect()
            
            if not await self.client.is_user_authorized():
                logger.error("❌ Клиент не авторизован. Проверьте сессию.")
                try:
                    await self.client.disconnect()
                    self.client = TelegramClient(
                        StringSession(session_string),
                        API_ID,
                        API_HASH,
                        device_model="Stars Parser",
                        system_version="1.0",
                        app_version="1.0",
                        system_lang_code="ru",
                        lang_code="ru"
                    )
                    await self.client.connect()
                    
                    if not await self.client.is_user_authorized():
                        logger.error("❌ Клиент не авторизован даже без прокси.")
                        return False
                except Exception as e:
                    logger.error(f"❌ Ошибка при переподключении: {e}")
                    return False
            
            me = await self.client.get_me()
            self.parser_id = me.id
            logger.info(f"✅ Успешное подключение: {me.first_name} (@{me.username}) ID: {me.id}")
            
            try:
                self.bot = TelegramBot(token=BOT_TOKEN)
                bot_info = await self.bot.get_me()
                logger.info(f"✅ Бот для уведомлений инициализирован: @{bot_info.username}")
            except Exception as bot_error:
                logger.error(f"❌ Ошибка инициализации бота: {bot_error}")
                self.bot = None
            
            if ENABLE_INVITATIONS:
                self.invitation_manager = InvitationManager(self.client, self.parser_id)
                logger.info("✅ Менеджер приглашений инициализирован")
            
            self.is_connected = True
            return True
            
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации клиента: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def join_channel_if_needed(self, channel_identifier):
        """Автоматическое вступление в канал при необходимости"""
        try:
            try:
                entity = await self.client.get_input_entity(channel_identifier)
                return entity, True
            except (ValueError, ChannelPrivateError) as e:
                logger.debug(f"Не удалось получить доступ к каналу напрямую: {e}")
            
            entity = await self.client.get_entity(channel_identifier)
            return entity, True
            
        except (ValueError, ChannelPrivateError) as e:
            logger.info(f"⚠️ Пытаюсь вступить в канал: {channel_identifier}")
            
            try:
                if isinstance(channel_identifier, str):
                    if channel_identifier.startswith('@'):
                        result = await self.client(JoinChannelRequest(channel=channel_identifier))
                        logger.info(f"✅ Успешно вступил в канал: {channel_identifier}")
                        return result.chats[0], True
                    elif 't.me/' in channel_identifier:
                        username = channel_identifier.split('t.me/')[-1].split('/')[0]
                        if not username.startswith('@'):
                            username = '@' + username
                        
                        result = await self.client(JoinChannelRequest(channel=username))
                        logger.info(f"✅ Успешно вступил в канал по ссылке: {channel_identifier}")
                        return result.chats[0], True
                    elif channel_identifier.startswith('+'):
                        result = await self.client(JoinChannelRequest(channel=channel_identifier))
                        logger.info(f"✅ Успешно вступил по пригласительной ссылке: {channel_identifier}")
                        return result.chats[0], True
                
                logger.error(f"❌ Не могу вступить в канал {channel_identifier}: неподдерживаемый формат")
                return None, False
                    
            except Exception as join_error:
                logger.error(f"❌ Ошибка вступления в канал {channel_identifier}: {join_error}")
                return None, False
        except Exception as e:
            logger.error(f"❌ Ошибка получения канала {channel_identifier}: {e}")
            return None, False
    
    async def load_channels(self):
        """Загрузка активных каналов из базы (поддержка числовых ID)"""
        channels = db.get_all_channels(active_only=True)
        self.monitored_channels = {}
    
        for channel_id, channel_name in channels:
            try:
                entity = None
                if channel_id.startswith('-100') or channel_id.lstrip('-').isdigit():
                    try:
                        entity = await self.client.get_entity(int(channel_id))
                    except:
                        pass
            
                if not entity:
                    entity = await self.client.get_entity(channel_name)
            
                if entity:
                    self.monitored_channels[channel_id] = {
                        'id': channel_id,
                        'name': channel_name,
                        'entity': entity,
                        'title': getattr(entity, 'title', channel_name),
                        'username': getattr(entity, 'username', ''),
                        'numeric_id': entity.id,
                        'joined': False
                    }
                    logger.info(f"✅ Загружен канал: {self.monitored_channels[channel_id]['title']}")
                else:
                    logger.warning(f"❌ Не удалось получить доступ к каналу: {channel_name}")
            except Exception as e:
                logger.warning(f"❌ Ошибка загрузки канала {channel_name}: {e}")
    
        logger.info(f"✅ Загружено {len(self.monitored_channels)} из {len(channels)} каналов")
        return len(self.monitored_channels)
    
    async def get_destination_entity(self, chat_id):
        """Получение сущности канала назначения по его ID"""
        try:
            if isinstance(chat_id, str) and chat_id.lstrip('-').isdigit():
                chat_id_int = int(chat_id)
                
                try:
                    entity = await self.client.get_entity(chat_id_int)
                    logger.debug(f"✅ Получена сущность для chat_id {chat_id_int} (как число)")
                    return entity
                except ValueError:
                    if chat_id_int < 0:
                        try:
                            entity = await self.client.get_entity(PeerChannel(abs(chat_id_int)))
                            logger.debug(f"✅ Получена сущность для chat_id {chat_id_int} (как PeerChannel)")
                            return entity
                        except:
                            pass
                    
                    try:
                        entity = InputPeerChannel(abs(chat_id_int), 0)
                        logger.debug(f"✅ Создан InputPeerChannel для chat_id {chat_id_int}")
                        return entity
                    except:
                        pass
                
                logger.debug(f"⚠️ Не удалось получить сущность для {chat_id_int}, использую как int")
                return chat_id_int
            
            elif isinstance(chat_id, str):
                try:
                    entity = await self.client.get_entity(chat_id)
                    logger.debug(f"✅ Получена сущность для username {chat_id}")
                    return entity
                except Exception as e:
                    logger.debug(f"⚠️ Не удалось получить сущность для username {chat_id}: {e}")
                    return chat_id
            
            elif isinstance(chat_id, int):
                return chat_id
            
            else:
                logger.warning(f"❌ Неизвестный тип chat_id: {type(chat_id)}")
                return chat_id
                
        except Exception as e:
            logger.error(f"❌ Ошибка получения сущности для {chat_id}: {e}")
            return chat_id
    
    async def send_comment_notification(self, user_id, username, full_name, channel_name, stars, total_comments, total_stars):
        """Отправка уведомления о комментарии через бота"""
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
            
            if not self.bot:
                logger.error("❌ Бот не инициализирован для отправки уведомлений")
                return False
            
            username_display = f"@{username}" if username else f"ID: {user_id}"
            full_name_display = full_name if full_name else "Без имени"
            
            message = (
                f"📨 Новый комментарий\n\n"
                f"📺 Канал: {channel_name}\n"
                f"⭐ Звезд: {stars}\n"
                f"👤 Пользователь: {username_display}\n"
                f"📝 Имя: {full_name_display}\n"
                f"📊 Всего комментариев: {total_comments}\n"
                f"💰 Всего звезд: {total_stars}\n\n"
                f"🕐 Время: {datetime.now().strftime('%H:%M:%S %d.%m.%Y')}"
            )
            
            chat_id = dest_channel['chat_id']
            chat_name = dest_channel['chat_name']
            
            logger.info(f"📤 Пытаюсь отправить уведомление через бота в {chat_name} (ID: {chat_id})")
            
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    text=message
                )
                
                self.user_notification_cd[user_id] = current_time
                logger.info(f"✅ Уведомление отправлено через бота в {chat_name}")
                return True
                
            except TelegramError as e:
                logger.error(f"❌ Ошибка отправки через бота: {e}")
                
                success = await self.try_alternative_send_methods(chat_id, message, chat_name)
                if success:
                    self.user_notification_cd[user_id] = current_time
                    return True
                    
                return False
            
        except Exception as e:
            logger.error(f"❌ Общая ошибка отправки уведомления: {e}")
            return False
    
    async def try_alternative_send_methods(self, chat_id, message, chat_name):
        """Пробуем альтернативные методы отправки"""
        methods = [
            self.try_send_with_client_fallback,
        ]
        
        for method in methods:
            try:
                success = await method(chat_id, message, chat_name)
                if success:
                    return True
            except Exception as e:
                logger.debug(f"Альтернативный метод {method.__name__} не сработал: {e}")
                continue
        
        return False
    
    async def try_send_with_client_fallback(self, chat_id, message, chat_name):
        """Умный фолбэк на отправку через Telethon клиент"""
        try:
            if not self.client:
                return False
            logger.warning(f"⚠️ Использую фолбэк метод для {chat_name}")
            try:
                entity = await self.client.get_entity(int(chat_id)) 
            except ValueError:
                from telethon.tl.functions.channels import GetFullChannelRequest
                from telethon.tl.types import InputPeerChannel
            
                real_id = chat_id if chat_id > 0 else abs(chat_id)
                try:
                    full_chat = await self.client(GetFullChannelRequest(InputPeerChannel(real_id, 0)))
                    entity = full_chat.chats[0] if hasattr(full_chat, 'chats') else None
                except Exception as e:
                    logger.error(f"Получение сущности для канала {real_id} не удалось: {e}")
                    return False
        
            if not entity:
                logger.error(f"Сущность для канала {chat_id} не найдена.")
                return False

            await self.client.send_message(entity, message)
            logger.info(f"✅ Уведомление отправлено через Telethon клиент в {chat_name}")
            return True
        except Exception as e:
            logger.error(f"❌ Фолбэк метод не сработал: {e}")
            return False
    
    def extract_stars_from_message(self, msg):
        """
        Извлечение звезд из платного сообщения
        ОБНОВЛЕНО для Telethon 1.42.0
        """
        stars = 0
        is_free = True
        
        if hasattr(msg, 'paid_message_stars') and msg.paid_message_stars is not None:
            try:
                stars = int(msg.paid_message_stars)
                is_free = False
                logger.info(f"✅ Найдено через paid_message_stars: {stars} звезд")
                return stars, is_free
            except (TypeError, ValueError) as e:
                logger.warning(f"⚠️ Неверный формат paid_message_stars: {msg.paid_message_stars}, ошибка: {e}")
        
        if hasattr(msg, 'paid'):
            if hasattr(msg.paid, 'stars') and msg.paid.stars is not None:
                try:
                    stars = int(msg.paid.stars)
                    is_free = False
                    logger.info(f"✅ Найдено через msg.paid.stars: {stars} звезд")
                    return stars, is_free
                except (TypeError, ValueError) as e:
                    logger.warning(f"⚠️ Неверный формат msg.paid.stars: {msg.paid.stars}, ошибка: {e}")
            
            elif hasattr(msg.paid, 'amount') and msg.paid.amount is not None:
                try:
                    stars = int(msg.paid.amount)
                    is_free = False
                    logger.info(f"✅ Найдено через msg.paid.amount: {stars} звезд")
                    return stars, is_free
                except (TypeError, ValueError) as e:
                    logger.warning(f"⚠️ Неверный формат msg.paid.amount: {msg.paid.amount}, ошибка: {e}")
            
            elif isinstance(msg.paid, bool) and msg.paid:
                stars = 1
                is_free = False
                logger.info(f"✅ Найдено через bool msg.paid: {stars} звезд")
                return stars, is_free
        
        if hasattr(msg, 'media') and hasattr(msg.media, 'paid'):
            paid_obj = msg.media.paid
            if hasattr(paid_obj, 'stars') and paid_obj.stars is not None:
                try:
                    stars = int(paid_obj.stars)
                    is_free = False
                    logger.info(f"✅ Найдено через msg.media.paid.stars: {stars} звезд")
                    return stars, is_free
                except (TypeError, ValueError) as e:
                    logger.warning(f"⚠️ Неверный формат media.paid.stars: {paid_obj.stars}, ошибка: {e}")
            elif hasattr(paid_obj, 'amount') and paid_obj.amount is not None:
                try:
                    stars = int(paid_obj.amount)
                    is_free = False
                    logger.info(f"✅ Найдено через msg.media.paid.amount: {stars} звезд")
                    return stars, is_free
                except (TypeError, ValueError) as e:
                    logger.warning(f"⚠️ Неверный формат media.paid.amount: {paid_obj.amount}, ошибка: {e}")
        
        text = getattr(msg, 'text', '') or getattr(msg, 'message', '')
        if text:
            star_count = text.count('⭐')
            if star_count > 0:
                stars = star_count
                is_free = False
                logger.info(f"✅ Найдено {stars} звезд в тексте (символы ⭐)")
                return stars, is_free
            
            star_patterns = [
                r'(\d+)\s*звезд[ыа]?',
                r'(\d+)\s*star',
                r'⭐\s*(\d+)',
                r'🌟\s*(\d+)',
                r'paid[:\s]+(\d+)\s*stars?',
                r'оплачено[:\s]+(\d+)\s*звезд'
            ]
            
            for pattern in star_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    try:
                        stars = int(match.group(1))
                        is_free = False
                        logger.info(f"✅ Найдено {stars} звезд по паттерну '{pattern}'")
                        return stars, is_free
                    except (ValueError, TypeError) as e:
                        logger.warning(f"⚠️ Ошибка преобразования звезд из паттерна: {e}")
        
        if hasattr(msg, 'reactions') and msg.reactions:
            try:
                reactions = msg.reactions.results
                for reaction in reactions:
                    if hasattr(reaction.reaction, 'emoticon'):
                        if reaction.reaction.emoticon in ['⭐', '🌟', '💫']:
                            stars = reaction.count
                            is_free = False
                            logger.info(f"✅ Найдено {stars} звезд в реакциях")
                            return stars, is_free
            except Exception as e:
                logger.debug(f"Не удалось проверить реакции: {e}")
        
        logger.debug(f"⚠️ Звезды не найдены в сообщении (ID: {getattr(msg, 'id', 'N/A')})")
        return stars, is_free
    
    async def handle_message(self, event):
        """Обработка входящих сообщений для Telethon 1.42.0"""
        try:
            if not isinstance(event, events.NewMessage.Event):
                logger.debug(f"Пропускаем не-NewMessage событие типа: {type(event).__name__}")
                return
            
            msg = event.message
            
            if not msg:
                logger.debug("Пустое сообщение, пропускаем")
                return
            
            chat = await event.get_chat()
            if not chat:
                logger.debug("Не удалось получить чат")
                return
            
            channel_id = str(chat.id)
            
            channel_key = None
            target_numeric_id = chat.id
            
            for key, data in self.monitored_channels.items():
                numeric_id = data.get('numeric_id')
                entity = data.get('entity')
                
                if not entity or not numeric_id:
                    continue
                
                if hasattr(entity, 'id') and entity.id == target_numeric_id:
                    channel_key = key
                    break
                elif numeric_id == target_numeric_id:
                    channel_key = key
                    break
                elif (hasattr(entity, 'username') and entity.username and 
                      hasattr(chat, 'username') and chat.username):
                    if entity.username == chat.username:
                        channel_key = key
                        break
            
            if not channel_key:
                logger.debug(f"Канал {chat.id} не отслеживается или не найден в monitored_channels")
                return
            
            sender = await event.get_sender()
            if not sender:
                logger.debug(f"Не удалось получить отправителя для сообщения {msg.id}")
                return
            
            user_id = sender.id
            
            if IGNORE_ADMINS:
                try:
                    channel_entity = self.monitored_channels[channel_key]['entity']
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
                'channel_id': channel_key,
                'channel_name': self.monitored_channels[channel_key].get('title', self.monitored_channels[channel_key]['name']),
                'stars_detected': stars,
                'message_text': getattr(msg, 'text', getattr(msg, 'message', '')),
                'is_free': is_free
            }
            
            success = db.save_comment(comment_data)
            
            if success:
                logger.info(f"💾 Сохранен комментарий от {username or user_id} - {stars} ⭐")
                
                if (ENABLE_INVITATIONS and 
                    self.invitation_manager and 
                    stars >= MIN_STARS_FOR_INVITATION):
                    
                    if not db.has_user_received_any_invitation(user_id):
                        user_data = {
                            'user_id': user_id,
                            'username': username,
                            'full_name': full_name,
                            'stars': stars,
                            'total_stars': total_stars + stars
                        }
                        
                        asyncio.create_task(
                            self.invitation_manager.add_to_invitation_queue(user_data)
                        )
                        logger.info(f"🎯 Пользователь {username or user_id} добавлен в очередь приглашений (еще не получал)")
                    else:
                        logger.info(f"⚠️ Пользователь {username or user_id} УЖЕ получал приглашение - пропускаем НАВСЕГДА")
                
                await self.send_comment_notification(
                    user_id=user_id,
                    username=username,
                    full_name=full_name,
                    channel_name=self.monitored_channels[channel_key]['name'],
                    stars=stars,
                    total_comments=total_comments + 1,
                    total_stars=total_stars + stars
                )
            else:
                logger.error(f"❌ Ошибка сохранения комментария от {user_id}")
            
        except AttributeError as e:
            logger.debug(f"Пропускаем событие: {type(event).__name__} - {e}")
            return
        except Exception as e:
            logger.error(f"❌ Ошибка обработки сообщения: {e}")
            import traceback
            traceback.print_exc()
    
    async def monitor_channels(self):
        """Мониторинг каналов для Telethon 1.42.0"""
        for handler in self.channel_handlers.values():
            try:
                self.client.remove_event_handler(handler)
            except:
                pass
        self.channel_handlers.clear()
        
        if not self.monitored_channels:
            logger.warning("⚠️ Нет активных каналов для отслеживания")
            return
        
        logger.info(f"👁 Начинаю отслеживание {len(self.monitored_channels)} каналов:")
        
        for channel_id, channel_data in self.monitored_channels.items():
            try:
                entity = channel_data['entity']
                
                async def handler(event, ch_id=channel_id, ch_name=channel_data['name']):
                    await self.handle_message(event)
                
                self.client.add_event_handler(
                    handler,
                    events.NewMessage(chats=entity)
                )
                
                self.channel_handlers[channel_id] = handler
                logger.info(f"  ✅ {channel_data.get('title', channel_data['name'])}")
                
            except Exception as e:
                logger.error(f"  ❌ Ошибка регистрации канала {channel_id}: {e}")
    
    async def check_parser_events(self):
        """Проверка событий от бота"""
        while not self.stop_requested:
            try:
                events_list = db.get_pending_events()
                for event in events_list:
                    if event['event_type'] == 'channel_added':
                        logger.info(f"🔄 Получено уведомление о добавлении канала")
                        await self.reload_channels()
                    elif event['event_type'] == 'channel_removed':
                        logger.info(f"🔄 Получено уведомление об удалении канала")
                        await self.reload_channels()
                    
                    db.mark_event_processed(event['id'])
                
                db.clear_processed_events()
                
            except asyncio.CancelledError:
                logger.info("Задача проверки событий отменена")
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
        """Корректная остановка парсера для Telethon 1.42.0"""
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
        
        if self.invitation_manager:
            await self.invitation_manager.stop_scheduler()
            logger.info("✅ Менеджер приглашений остановлен")
        
        for handler in self.channel_handlers.values():
            try:
                self.client.remove_event_handler(handler)
            except:
                pass
        self.channel_handlers.clear()
        
        if self.client and self.client.is_connected():
            try:
                await self.client.disconnect()
                logger.info("✅ Клиент парсера отключен")
            except Exception as e:
                logger.error(f"Ошибка при отключении клиента: {e}")
        
        self.is_connected = False
        self.monitored_channels = {}
        logger.info("✅ Парсер полностью остановлен")
    
    async def run(self):
        """Основной цикл работы парсера для Telethon 1.42.0"""
        logger.info("🚀 Запуск парсера для Telethon 1.42.0...")
        
        try:
            if not self.is_connected:
                logger.info("Инициализация клиента парсера...")
                if not await self.init_client():
                    logger.error("❌ Не удалось подключить парсер")
                    return
            
            channel_count = await self.load_channels()
            if channel_count == 0:
                logger.warning("⚠️ Нет активных каналов для отслеживания")
            
            await self.test_destination_channels()
            
            if ENABLE_INVITATIONS and self.invitation_manager:
                asyncio.create_task(self.invitation_manager.start_scheduler(interval_minutes=60))
                logger.info("⏰ Планировщик приглашений запущен")
            
            await self.monitor_channels()
            
            self.event_check_task = asyncio.create_task(self.check_parser_events())
            
            logger.info("✅ Парсер запущен и работает!")
            logger.info(f"📊 Отслеживается {len(self.monitored_channels)} каналов")
            logger.info("🛑 Для остановки нажмите Ctrl+C")
            
            await self.client.run_until_disconnected()
            
        except KeyboardInterrupt:
            logger.info("🛑 Остановка парсера по запросу пользователя...")
        except Exception as e:
            logger.error(f"❌ Критическая ошибка в парсере: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.stop()

def get_parser():
    """Создание и возврат инстанса парсера"""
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
        import traceback
        traceback.print_exc()
    

if __name__ == '__main__':
    asyncio.run(main())