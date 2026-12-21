"""
Менеджер отправки приглашений с защитой от блокировок
"""

import asyncio
import random
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from telethon.errors import (
    FloodWaitError, UserBlockedError, PeerFloodError,
    UserIsBlockedError, UserDeactivatedError, ChatWriteForbiddenError
)

from config import (
    ENABLE_INVITATIONS, INVITATION_CHAT_LINK, MIN_STARS_FOR_INVITATION,
    MAX_INVITATIONS_PER_DAY, INVITATION_COOLDOWN_MINUTES,
    INVITATION_MESSAGES, ANTI_SPAM_PROTECTION, MESSAGES_BEFORE_SLEEP,
    SLEEP_AFTER_BATCH_MINUTES, RANDOM_DELAY_BETWEEN_MESSAGES,
    MIN_DELAY_SECONDS, MAX_DELAY_SECONDS, SPAMBOT_USERNAME,
    CHECK_BLOCK_INTERVAL
)
from db import db

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class InvitationManager:
    def __init__(self, telegram_client, parser_id: int):
        self.client = telegram_client
        self.parser_id = parser_id
        self.sent_messages_count = 0
        self.is_blocked = False
        self.block_reason = None
        self.message_templates = INVITATION_MESSAGES.copy()
        self.used_templates = {}  # user_id -> [template_indexes]
        
        self.stats = {
            'total_sent': 0,
            'total_failed': 0,
            'blocked_count': 0,
            'last_block_check': datetime.now()
        }
        
        self.send_queue = []
        self.is_processing_queue = False
        
        self.current_user_id = None
        
        self.scheduler_task = None
        self.is_scheduler_running = False
        
        logger.info(f"✅ Менеджер приглашений инициализирован для парсера {parser_id}")
    
    async def check_if_blocked(self) -> bool:
        """Проверить, заблокирован ли аккаунт"""
        try:
            me = await self.client.get_me()
            await self.client.send_message(me.id, "test")
            self.is_blocked = False
            return False
        except Exception as e:
            error_msg = str(e).lower()
            if any(keyword in error_msg for keyword in [
                'blocked', 'banned', 'flood', 'too many requests',
                'write forbidden', 'user deactivated'
            ]):
                self.is_blocked = True
                self.block_reason = error_msg
                logger.error(f"📛 Аккаунт заблокирован: {error_msg}")
                return True
        return False
    
    async def unblock_account(self) -> bool:
        """Попытка разблокировать аккаунт через @SpamBot"""
        try:
            logger.info("🔄 Пытаюсь разблокировать аккаунт через @SpamBot")
            
            spam_bot = await self.client.get_entity(SPAMBOT_USERNAME)
            
            unblock_message = (
                "/start\n"
                "I'm not a spam bot, I'm an automated system for sending "
                "notifications to users about their achievements. "
                "Please unblock my account."
            )
            
            await self.client.send_message(spam_bot, unblock_message)
            
            await asyncio.sleep(5)
            
            if await self.check_if_blocked():
                logger.error("❌ Не удалось разблокировать аккаунт")
                await self.send_block_notification()
                return False
            else:
                logger.info("✅ Аккаунт разблокирован!")
                self.is_blocked = False
                self.block_reason = None
                return True
                
        except Exception as e:
            logger.error(f"❌ Ошибка при разблокировке: {e}")
            await self.send_block_notification()
            return False
    
    async def send_block_notification(self):
        """Отправить уведомление о блокировке в канал"""
        try:
            dest_channel = db.get_destination_channel('notifications') or db.get_destination_channel('stats')
            
            if dest_channel and self.client:
                message = (
                    "🚨 *ВНИМАНИЕ: Парсер заблокирован!*\n\n"
                    f"*Причина:* {self.block_reason or 'Неизвестно'}\n"
                    f"*Время:* {datetime.now().strftime('%H:%M %d.%m.%Y')}\n\n"
                    "*Предпринятые действия:*\n"
                    "1. Отправлена жалоба в @SpamBot\n"
                    "2. Приостановлена отправка приглашений\n"
                    "3. Ожидание разблокировки...\n\n"
                    "*Что делать:*\n"
                    "• Проверить аккаунт вручную\n"
                    "• Отправить жалобу через @SpamBot\n"
                    "• Временно отключить отправку приглашений"
                )
                
                entity = await self.get_destination_entity(dest_channel['chat_id'])
                await self.client.send_message(entity, message)
                logger.info("📢 Отправлено уведомление о блокировке")
                
        except Exception as e:
            logger.error(f"❌ Ошибка отправки уведомления о блокировке: {e}")
    
    def get_random_message_template(self, user_id: int) -> str:
        """Получить случайный шаблон сообщения, который еще не использовался для этого пользователя"""
        if user_id not in self.used_templates:
            self.used_templates[user_id] = []
        
        available_templates = [
            idx for idx in range(len(self.message_templates))
            if idx not in self.used_templates[user_id]
        ]
        
        if not available_templates:
            self.used_templates[user_id] = []
            available_templates = list(range(len(self.message_templates)))
        
        template_idx = random.choice(available_templates)
        self.used_templates[user_id].append(template_idx)
        
        template = self.message_templates[template_idx]
        return template.replace("{link}", INVITATION_CHAT_LINK)
    
    async def can_send_to_user(self, user_id: int) -> bool:
        """Проверить, можно ли отправить сообщение пользователю (только если никогда не отправляли)"""
        if self.is_blocked:
            logger.warning("📛 Пропускаем отправку: аккаунт заблокирован")
            return False
        
        if db.is_user_blocked(user_id, self.parser_id):
            logger.warning(f"📛 Пользователь {user_id} заблокирован для отправки")
            return False
        
        stats = db.get_spam_protection_stats(self.parser_id, self.parser_id)
        if stats and stats['messages_sent_today'] >= MAX_INVITATIONS_PER_DAY:
            logger.warning(f"📛 Достигнут дневной лимит: {MAX_INVITATIONS_PER_DAY} сообщений")
            return False
        
        if stats and stats['last_message_sent']:
            last_sent = datetime.fromisoformat(stats['last_message_sent'].replace('Z', '+00:00'))
            if datetime.now() - last_sent < timedelta(minutes=INVITATION_COOLDOWN_MINUTES):
                logger.warning("⏳ Кулдаун активен")
                return False
        
        if db.has_user_received_any_invitation(user_id):
            logger.warning(f"📛 Пользователь {user_id} УЖЕ получал приглашение ранее (один раз в жизни) - больше никогда не отправляем")
            return False
        
        if ANTI_SPAM_PROTECTION:
            if self.sent_messages_count > 0 and self.sent_messages_count % MESSAGES_BEFORE_SLEEP == 0:
                logger.info(f"💤 Пауза после {MESSAGES_BEFORE_SLEEP} сообщений")
                await asyncio.sleep(SLEEP_AFTER_BATCH_MINUTES * 60)
        
        return True
    
    async def send_invitation(self, user_id: int, username: Optional[str], full_name: str) -> Dict:
        """Отправить приглашение пользователю - ТОЛЬКО ОДИН РАЗ В ЖИЗНИ"""
        
        if db.has_user_received_any_invitation(user_id):
            logger.error(f"🚨 КРИТИЧЕСКАЯ ОШИБКА: Пользователь {username or user_id} УЖЕ получал приглашение ранее! Отмена отправки.")
            return {
                'success': False,
                'message': 'Пользователь УЖЕ получал приглашение (один раз в жизни)',
                'error': 'Already invited (once in lifetime)'
            }
        
        result = {
            'success': False,
            'message': '',
            'error': None
        }
        
        try:
            if not await self.can_send_to_user(user_id):
                result['message'] = "Отправка невозможна (блокировка/лимит/уже отправляли)"
                return result
            
            try:
                user_entity = await self.client.get_entity(user_id)
            except Exception as e:
                logger.error(f"❌ Не удалось найти пользователя {user_id}: {e}")
                result['error'] = str(e)
                return result
            
            message = self.get_random_message_template(user_id)
            
            if RANDOM_DELAY_BETWEEN_MESSAGES:
                delay = random.randint(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
                logger.debug(f"⏳ Задержка {delay} секунд перед отправкой")
                await asyncio.sleep(delay)
            
            logger.info(f"📤 Отправляю приглашение пользователю {username or user_id} (ПЕРВОЕ И ЕДИНСТВЕННОЕ)")
            await self.client.send_message(user_entity, message)
            
            self.sent_messages_count += 1
            self.stats['total_sent'] += 1
            
            invitation_id = db.save_invitation(
                user_id=user_id,
                message_template=message,
                stars_count=0,
                status='sent'
            )
            
            db.update_spam_protection_stats(user_id, self.parser_id)
            
            result['success'] = True
            result['message'] = f"Приглашение отправлено (ID: {invitation_id}) - ОДИН РАЗ В ЖИЗНИ"
            result['invitation_id'] = invitation_id
            
            if self.sent_messages_count % CHECK_BLOCK_INTERVAL == 0:
                if await self.check_if_blocked():
                    await self.unblock_account()
            
            logger.info(f"✅ Приглашение успешно отправлено пользователю {username or user_id} (отправлено один раз и навсегда)")
            
        except FloodWaitError as e:
            logger.warning(f"⏳ FloodWait: {e.seconds} секунд")
            result['error'] = f"FloodWait: {e.seconds} секунд"
            await asyncio.sleep(e.seconds)
            
        except (UserBlockedError, UserIsBlockedError) as e:
            logger.error(f"📛 Пользователь заблокировал бота: {e}")
            result['error'] = "Пользователь заблокировал бота"
            db.update_spam_protection_stats(user_id, self.parser_id, 
                                           is_blocked=True, 
                                           block_reason="User blocked bot")
            
        except UserDeactivatedError as e:
            logger.error(f"📛 Пользователь деактивирован: {e}")
            result['error'] = "Пользователь деактивирован"
            
        except PeerFloodError as e:
            logger.error(f"📛 Flood protection: {e}")
            result['error'] = "Flood protection"
            self.is_blocked = True
            self.block_reason = "Peer Flood"
            await self.unblock_account()
            
        except ChatWriteForbiddenError as e:
            logger.error(f"📛 Нельзя писать в чат: {e}")
            result['error'] = "Нельзя писать в чат"
            
        except Exception as e:
            logger.error(f"❌ Ошибка отправки приглашения: {e}")
            result['error'] = str(e)
            
            if any(keyword in str(e).lower() for keyword in ['blocked', 'banned', 'forbidden']):
                self.is_blocked = True
                self.block_reason = str(e)
                await self.unblock_account()
        
        if result.get('invitation_id') and result['error']:
            db.update_invitation_status(
                result['invitation_id'],
                'failed',
                result['error']
            )
        
        return result
    
    async def process_invitation_queue(self):
        """Обработать очередь отправки"""
        if self.is_processing_queue:
            logger.warning("⚠️ Очередь уже обрабатывается")
            return
        
        self.is_processing_queue = True
        
        try:
            logger.info(f"🔄 Обработка очереди из {len(self.send_queue)} пользователей (НИКОГДА НЕ ПОЛУЧАВШИХ ПРИГЛАШЕНИЯ)")
            
            for user_data in self.send_queue[:]:
                if not self.is_blocked:
                    if db.has_user_received_any_invitation(user_data['user_id']):
                        logger.warning(f"❌ Пользователь {user_data['username'] or user_data['user_id']} УЖЕ в базе приглашений, удаляем из очереди")
                        self.send_queue.remove(user_data)
                        continue
                    
                    result = await self.send_invitation(
                        user_id=user_data['user_id'],
                        username=user_data['username'],
                        full_name=user_data['full_name']
                    )
                    
                    if result['success']:
                        self.send_queue.remove(user_data)
                    
                    await asyncio.sleep(random.uniform(1.0, 3.0))
                else:
                    logger.warning("⏸ Отправка приостановлена из-за блокировки")
                    break
        
        except Exception as e:
            logger.error(f"❌ Ошибка обработки очереди: {e}")
        finally:
            self.is_processing_queue = False
    
    async def add_to_invitation_queue(self, user_data: Dict):
        """Добавить пользователя в очередь отправки - ТОЛЬКО ЕСЛИ НИКОГДА НЕ ПОЛУЧАЛ ПРИГЛАШЕНИЕ"""
        user_id = user_data['user_id']
        
        if db.has_user_received_any_invitation(user_id):
            logger.warning(f"❌ Пользователь {user_data['username'] or user_id} УЖЕ получал приглашение ранее - НИКОГДА больше не отправляем")
            return
        
        for existing_user in self.send_queue:
            if existing_user['user_id'] == user_id:
                logger.warning(f"⚠️ Пользователь {user_data['username'] or user_id} уже в очереди")
                return
        
        self.send_queue.append(user_data)
        logger.info(f"➕ Добавлен в очередь (НИКОГДА не получал): {user_data['username'] or user_data['user_id']}")
        
        if not self.is_processing_queue and len(self.send_queue) > 0:
            asyncio.create_task(self.process_invitation_queue())
    
    async def start_scheduler(self, interval_minutes: int = 60):
        """Запустить планировщик отправки приглашений"""
        self.is_scheduler_running = True
        logger.info(f"⏰ Запуск планировщика приглашений (интервал: {interval_minutes} мин) - ТОЛЬКО ДЛЯ НИКОГДА НЕ ПОЛУЧАВШИХ")
        
        while self.is_scheduler_running:
            try:
                now = datetime.now()
                if now.hour == 0 and now.minute < 1:
                    db.reset_daily_counters()
                    logger.info("🔄 Сброшены дневные счетчики")
                
                users = db.get_users_for_invitation(
                    min_stars=MIN_STARS_FOR_INVITATION,
                    limit=5,
                    exclude_sent=True
                )
                
                if users:
                    logger.info(f"📋 Найдено {len(users)} пользователей, которые НИКОГДА НЕ ПОЛУЧАЛИ приглашений")
                    
                    for user in users:
                        await self.add_to_invitation_queue(user)
                else:
                    logger.info("📭 Нет новых пользователей для приглашений (все уже получили)")
                
                stats = self.get_stats()
                logger.info(f"📊 Статистика: всего отправлено {stats['total_sent']}, сегодня: {stats['today']['sent']}, очередь: {stats['queue_size']}")
                
                await asyncio.sleep(interval_minutes * 60)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Ошибка в планировщике: {e}")
                await asyncio.sleep(300)
    
    async def stop_scheduler(self):
        """Остановить планировщик"""
        self.is_scheduler_running = False
        if self.scheduler_task:
            self.scheduler_task.cancel()
            try:
                await self.scheduler_task
            except asyncio.CancelledError:
                pass
        
        logger.info("🛑 Планировщик приглашений остановлен")
    
    def get_stats(self) -> Dict:
        """Получить статистику отправки"""
        today_stats = db.get_today_invitation_stats()
        
        return {
            **self.stats,
            'today': today_stats,
            'queue_size': len(self.send_queue),
            'is_blocked': self.is_blocked,
            'block_reason': self.block_reason,
            'sent_messages_count': self.sent_messages_count
        }
    
    async def get_destination_entity(self, chat_id):
        """Получение сущности канала назначения"""
        try:
            if isinstance(chat_id, str) and chat_id.lstrip('-').isdigit():
                chat_id_int = int(chat_id)
                return await self.client.get_entity(chat_id_int)
            elif isinstance(chat_id, str):
                return await self.client.get_entity(chat_id)
            else:
                return chat_id
        except Exception as e:
            logger.error(f"❌ Ошибка получения сущности для {chat_id}: {e}")
            return chat_id