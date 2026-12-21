#!/usr/bin/env python3
"""
Автоматическая отправка статистики в указанный канал
"""

import asyncio
import logging
from datetime import datetime, timedelta
from db import db
from config import BOT_TOKEN, STATS_INTERVAL_MINUTES
from telegram import Bot
from telegram.error import TelegramError

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class AutoStatsSender:
    def __init__(self):
        self.bot = None
        self.is_running = False
    
    async def init_bot(self):
        """Инициализация бота для отправки статистики"""
        try:
            self.bot = Bot(token=BOT_TOKEN)
            
            me = await self.bot.get_me()
            logger.info(f"Бот для авто-статистики запущен: @{me.username}")
            return True
        except Exception as e:
            logger.error(f"Ошибка инициализации бота для статистики: {e}")
            return False
    
    async def send_daily_stats(self, chat_id):
        """Отправка ежедневной статистики"""
        try:
            stats = db.get_system_stats()
            
            day_stats = db.get_channel_stats(days=1)
            
            top_users = db.get_top_users(limit=5, days=1)
            
            message = "📊 Ежедневная статистика\n\n"
            message += "📈 Общая статистика:\n"
            message += f"• Всего пользователей: {stats['total_users']}\n"
            message += f"• Отслеживаемых каналов: {stats['active_channels']}\n"
            message += f"• Всего комментариев: {stats['total_comments']}\n"
            message += f"• Всего звезд: {stats['total_stars']}\n\n"
            
            message += "📅 За последние 24 часа:\n"
            message += f"• Комментариев: {day_stats['total_comments']}\n"
            message += f"• Звезд: {day_stats['total_stars']}\n"
            message += f"• Уникальных пользователей: {day_stats['unique_users']}\n\n"
            
            if top_users:
                message += "🏆 Топ 5 пользователей за день:\n"
                for i, (user_id, username, full_name, total_comments, total_stars, avg_stars) in enumerate(top_users, 1):
                    display_name = f"@{username}" if username else f"ID: {user_id}"
                    message += f"{i}. {display_name}\n"
                    message += f"   📨 {total_comments} сообщ. | ⭐ {total_stars} звезд\n"
            
            message += f"\n⏰ Время отправки: {datetime.now().strftime('%H:%M %d.%m.%Y')}"
            
            await self.bot.send_message(chat_id=chat_id, text=message)
            logger.info(f"Статистика отправлена в канал {chat_id}")
            
        except Exception as e:
            logger.error(f"Ошибка отправки статистики: {e}")
    
    async def send_new_comment_notification(self, comment_data):
        """Отправка уведомления о новом комментарии с звездами"""
        try:
            channel = db.get_destination_channel('notifications')
            if not channel:
                return False
            
            chat_id = channel['chat_id']
            
            stars = comment_data['stars_detected']
            if stars == 0:
                return False
            
            message = "⭐ Новый комментарий с звездами!\n\n"
            message += f"👤 Пользователь: {comment_data['full_name']}\n"
            if comment_data['username']:
                message += f"📱 @{comment_data['username']}\n"
            message += f"🆔 ID: {comment_data['user_id']}\n\n"
            
            message += f"📺 Канал: {comment_data['channel_name']}\n"
            message += f"📝 Сообщение: {comment_data['message_text'][:200]}...\n\n"
            message += f"✨ Звезд: {stars}"
            
            await self.bot.send_message(chat_id=chat_id, text=message)
            logger.info(f"Уведомление о комментарии отправлено в канал {chat_id}")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления: {e}")
            return False
    
    async def send_summary_report(self, chat_id, period_hours=24):
        """Отправка сводного отчета"""
        try:
            stats = db.get_channel_stats(days=period_hours/24)
            
            if stats['total_comments'] == 0:
                message = f"📭 За последние {period_hours} часов комментариев не обнаружено."
            else:
                message = f"📈 Сводный отчет ({period_hours} часов)\n\n"
                message += f"• Комментариев: {stats['total_comments']}\n"
                message += f"• Звезд: {stats['total_stars']}\n"
                message += f"• Уникальных пользователей: {stats['unique_users']}\n"
                message += f"• Средняя активность: {stats['total_comments']/period_hours:.1f} сообщ./час"
            
            await self.bot.send_message(chat_id=chat_id, text=message)
            
        except Exception as e:
            logger.error(f"Ошибка отправки отчета: {e}")
    
    async def run(self):
        """Основной цикл отправки статистики"""
        logger.info("Запуск автоматической отправки статистики...")
        
        if not await self.init_bot():
            logger.error("Не удалось инициализировать бота для статистики")
            return
        
        self.is_running = True
        
        interval_seconds = STATS_INTERVAL_MINUTES * 60
        
        while self.is_running:
            try:
                channel = db.get_destination_channel('stats')
                
                if channel:
                    chat_id = channel['chat_id']
                    await self.send_daily_stats(chat_id)
                else:
                    logger.warning("Канал для статистики не настроен. Используйте /start в админ-боте для настройки.")
                
                await asyncio.sleep(interval_seconds)
                
            except asyncio.CancelledError:
                logger.info("Авто-статистика остановлена")
                break
            except Exception as e:
                logger.error(f"Ошибка в цикле авто-статистики: {e}")
                await asyncio.sleep(60)  # Ждем минуту при ошибке
    
    def stop(self):
        """Остановка авто-статистики"""
        self.is_running = False

stats_sender = AutoStatsSender()