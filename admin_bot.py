#!/usr/bin/env python3
"""
Админ-бот для управления системой Telegram Stars с поддержкой приглашений
"""

import asyncio
import logging
import signal
import re
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from telegram.error import BadRequest, Forbidden, TimedOut
from telegram.request import HTTPXRequest

from config import BOT_TOKEN, ENABLE_INVITATIONS
from db import db

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class AdminBot:
    def __init__(self):
        self.app = None
        self.user_states = {}
        self.chats_to_clear = set()  # Множество чатов, ожидающих подтверждения очистки
        self.bot_running = False

    def sanitize_text_for_markdown(self, text: str) -> str:
        """Экранирует специальные символы Markdown для безопасного использования"""
        if not text:
            return text
        
        escape_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
        
        for char in escape_chars:
            text = text.replace(char, f'\\{char}')
        
        return text
    
    async def check_admin(self, user_id: int) -> bool:
        """Проверка прав администратора"""
        return db.is_admin(user_id)
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /start"""
        user_id = update.effective_user.id
        user_name = update.effective_user.first_name
        
        logger.info(f"Команда /start от {user_id} ({user_name})")
        
        if not await self.check_admin(user_id):
            await update.message.reply_text(
                "❌ У вас нет прав администратора!\n"
                "Обратитесь к текущим администраторам системы."
            )
            return
        
        try:
            await update.message.delete()
        except Exception as e:
            logger.debug(f"Не удалось удалить сообщение: {e}")
        
        await self.send_main_menu(update.effective_chat.id, user_id, context)
    
    async def menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /menu - отправляет главное меню"""
        user_id = update.effective_user.id
        
        if not await self.check_admin(user_id):
            await update.message.reply_text(
                "❌ У вас нет прав администратора!\n"
                "Обратитесь к текущим администраторам системы."
            )
            return
        
        try:
            await update.message.delete()
        except Exception as e:
            logger.debug(f"Не удалось удалить сообщение: {e}")
        
        await self.send_main_menu(update.effective_chat.id, user_id, context)
    
    async def clear(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Команда /clear - очистка чата с подтверждением"""
        user_id = update.effective_user.id
        chat_id = update.effective_chat.id
        
        if not await self.check_admin(user_id):
            await update.message.reply_text(
                "❌ У вас нет прав администратора!\n"
                "Обратитесь к текущим администраторам системы."
            )
            return
        
        try:
            await update.message.delete()
        except Exception as e:
            logger.debug(f"Не удалось удалить сообщение: {e}")
        
        self.chats_to_clear.add(chat_id)
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, удалить все", callback_data='confirm_clear_chat'),
                InlineKeyboardButton("❌ Отменить", callback_data='cancel_clear_chat')
            ],
            [
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        message = await context.bot.send_message(
            chat_id=chat_id,
            text="⚠️ **Внимание! Вы уверены, что хотите очистить чат?**\n\n"
                 "Это действие удалит ВСЕ сообщения в этом чате, включая сообщения других пользователей.\n"
                 "Действие нельзя отменить!\n\n"
                 "Продолжить?",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        
        self.save_message_id(context, message.message_id)
    
    async def send_main_menu(self, chat_id, user_id, context=None):
        """Отправка главного меню (используется из разных мест)"""
        keyboard = [
            [InlineKeyboardButton("📊 Статистика", callback_data='menu_stats')],
            [InlineKeyboardButton("📺 Управление каналами", callback_data='menu_channels')],
            [InlineKeyboardButton("🎯 Каналы назначения", callback_data='menu_destinations')],
            [InlineKeyboardButton("👥 Управление админами", callback_data='menu_admins')],
            [InlineKeyboardButton("📤 Приглашения", callback_data='menu_invitations')],
            [InlineKeyboardButton("⚙️ Настройки", callback_data='menu_settings')],
            [InlineKeyboardButton("🗑️ Очистить чат", callback_data='menu_clear')],
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            "👑 **Панель администратора**\n\n"
            "*Доступные команды:*\n"
            "• `/start` или `/menu` - Главное меню\n"
            "• `/clear` - Очистка чата\n\n"
            "*Быстрые действия:*\n"
            "• 📊 Просмотр статистики\n"
            "• 📺 Управление отслеживаемыми каналами\n"
            "• 🎯 Настройка каналов назначения\n"
            "• 👥 Управление администраторами\n"
            "• 📤 Управление приглашениями\n"
            "• ⚙️ Настройки системы\n"
            "• 🗑️ Очистка текущего чата"
        )
        
        if context and context.bot:
            message = await context.bot.send_message(
                chat_id=chat_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
            
            self.save_message_id(context, message.message_id)
            
            return message
        else:
            if self.app and self.app.bot:
                message = await self.app.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                return message
        
        return None
    
    def save_message_id(self, context, message_id):
        if 'all_message_ids' not in context.chat_data:
            context.chat_data['all_message_ids'] = []
        
        if message_id not in context.chat_data['all_message_ids']:
            context.chat_data['all_message_ids'].append(message_id)
    
    async def safe_edit_message(self, message, text, reply_markup=None, parse_mode=None):
        """Безопасное редактирование сообщения с обработкой ошибок"""
        try:
            if hasattr(message, 'edit_text'):
                await message.edit_text(
                    text=text, 
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
                return True
        except BadRequest as e:
            if "Message is not modified" in str(e):
                logger.debug(f"Ignoring 'Message not modified' error")
                return True
            else:
                logger.error(f"Error editing message: {e}")
                return False
        except Exception as e:
            logger.error(f"Error editing message: {e}")
            return False
        
        return False
    
    async def safe_delete_message(self, chat_id, message_id, context):
        """Безопасное удаление сообщения"""
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
            return True
        except BadRequest as e:
            logger.warning(f"Не удалось удалить сообщение {message_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения: {e}")
            return False
    
    async def delete_and_send_new(self, query, context, new_text, new_reply_markup=None, parse_mode=None):
        try:
            chat_id = query.message.chat_id
            message_id = query.message.message_id
            bot = context.bot
            
            try:
                await bot.delete_message(chat_id=chat_id, message_id=message_id)
            except BadRequest as e:
                logger.warning(f"Не удалось удалить сообщение {message_id}: {e}")
            
            if len(new_text) > 4000:
                new_text = new_text[:3900] + "\n\n... (текст сокращен из-за ограничений Telegram)"
            
            if parse_mode == 'Markdown':
                new_text = self.markdown_to_html(new_text)
                parse_mode = 'HTML'
            
            new_message = await bot.send_message(
                chat_id=chat_id,
                text=new_text,
                reply_markup=new_reply_markup,
                parse_mode=parse_mode if parse_mode != 'Markdown' else None
            )
            
            return new_message
            
        except AttributeError as e:
            logger.error(f"Ошибка в delete_and_send_new: {e}")
            await self.safe_edit_message(query.message, new_text, new_reply_markup, parse_mode)
            return query.message
        except Exception as e:
            logger.error(f"Ошибка в delete_and_send_new: {e}")
            await self.safe_edit_message(query.message, new_text, new_reply_markup, parse_mode)
            return query.message
    
    def markdown_to_html(self, text: str) -> str:
        """Конвертирует базовый Markdown в HTML для лучшей совместимости"""
        if not text:
            return text
        
        html_text = text
        
        html_text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', html_text)
        html_text = re.sub(r'__(.*?)__', r'<b>\1</b>', html_text)
        
        html_text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', html_text)
        html_text = re.sub(r'_(.*?)_', r'<i>\1</i>', html_text)
        
        html_text = re.sub(r'`(.*?)`', r'<code>\1</code>', html_text)
        
        html_text = re.sub(r'```(.*?)```', r'<pre>\1</pre>', html_text, flags=re.DOTALL)
        
        html_text = html_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        html_text = html_text.replace('&lt;b&gt;', '<b>').replace('&lt;/b&gt;', '</b>')
        html_text = html_text.replace('&lt;i&gt;', '<i>').replace('&lt;/i&gt;', '</i>')
        html_text = html_text.replace('&lt;code&gt;', '<code>').replace('&lt;/code&gt;', '</code>')
        html_text = html_text.replace('&lt;pre&gt;', '<pre>').replace('&lt;/pre&gt;', '</pre>')
        
        
        return html_text
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик нажатий кнопок"""
        query = update.callback_query
        await query.answer()
        
        user_id = query.from_user.id
        
        if not await self.check_admin(user_id):
            try:
                await query.edit_message_text("❌ Доступ запрещен!")
            except:
                try:
                    await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text="❌ Доступ запрещен!"
                    )
                except:
                    pass
            return
        
        data = query.data
        
        if data == 'menu_stats':
            await self.show_stats_menu(query, context, delete_old=True)
        elif data == 'menu_channels':
            await self.show_channels_menu(query, context, delete_old=True)
        elif data == 'menu_destinations':
            await self.show_destinations_menu(query, context, delete_old=True)
        elif data == 'menu_admins':
            await self.show_admins_menu(query, context, delete_old=True)
        elif data == 'menu_invitations':
            await self.show_invitations_menu(query, context, delete_old=True)
        elif data == 'menu_settings':
            await self.show_settings_menu(query, context, delete_old=True)
        elif data == 'menu_clear':
            await self.show_clear_confirmation(query, context)
        
        elif data == 'confirm_clear_chat':
            await self.execute_clear_chat(query, context)
        elif data == 'cancel_clear_chat':
            await self.cancel_clear_chat(query, context)
        
        elif data == 'stats_system':
            await self.show_system_stats(query, context, delete_old=True)
        elif data == 'stats_top_users':
            await self.show_top_users(query, context, page=1, delete_old=True)
        elif data.startswith('top_page_'):
            page = int(data.split('_')[2])
            await self.show_top_users(query, context, page=page, delete_old=True)
        elif data == 'stats_all_users':
            await self.show_all_users(query, context, page=1, delete_old=True)
        elif data.startswith('users_page_'):
            page = int(data.split('_')[2])
            await self.show_all_users(query, context, page=page, delete_old=True)
        
        elif data == 'invite_stats':
            await self.show_invitation_stats(query, context, delete_old=True)
        elif data == 'invite_users_list':
            await self.show_users_for_invitation(query, context, delete_old=True)
        elif data == 'invite_send_test':
            await self.send_test_invitation(query, context, delete_old=True)
        elif data == 'invite_settings':
            await self.show_invitation_settings(query, context, delete_old=True)
        
        elif data == 'channel_add':
            await self.start_add_channel(query, context, delete_old=True)
        elif data == 'channel_list':
            await self.show_channel_list(query, context, delete_old=True)
        elif data == 'channel_remove_select':
            await self.show_channel_remove_select(query, context, delete_old=True)
        elif data.startswith('channel_remove_'):
            channel_id = data.split('_')[2]
            await self.confirm_remove_channel(query, context, channel_id, delete_old=True)
        elif data.startswith('confirm_remove_'):
            channel_id = data.split('_')[2]
            await self.remove_channel(query, context, channel_id, delete_old=True)
        
        elif data == 'dest_add_stats':
            await self.start_add_destination_channel(query, context, 'stats', delete_old=True)
        elif data == 'dest_add_notifications':
            await self.start_add_destination_channel(query, context, 'notifications', delete_old=True)
        elif data == 'dest_add_reports':
            await self.start_add_destination_channel(query, context, 'reports', delete_old=True)
        elif data == 'dest_list':
            await self.show_destination_list(query, context, delete_old=True)
        elif data.startswith('dest_remove_'):
            dest_id = int(data.split('_')[2])
            await self.confirm_remove_destination(query, context, dest_id, delete_old=True)
        elif data.startswith('confirm_dest_remove_'):
            dest_id = int(data.split('_')[3])
            await self.remove_destination(query, context, dest_id, delete_old=True)
        elif data.startswith('dest_test_'):
            dest_id = int(data.split('_')[2])
            await self.test_destination_channel(query, context, dest_id, delete_old=True)
        
        elif data == 'admin_add':
            await self.start_add_admin(query, context, delete_old=True)
        elif data == 'admin_list':
            await self.show_admin_list(query, context, delete_old=True)
        elif data == 'admin_remove_select':
            await self.show_admin_remove_select(query, context, delete_old=True)
        elif data.startswith('admin_remove_'):
            admin_id = int(data.split('_')[2])
            await self.confirm_remove_admin(query, context, admin_id, delete_old=True)
        elif data.startswith('confirm_admin_remove_'):
            admin_id = int(data.split('_')[3])
            await self.remove_admin(query, context, admin_id, delete_old=True)
        
        elif data == 'back_to_menu':
            await self.delete_and_send_new(
                query, context,
                "👑 **Панель администратора**\n\n"
                "*Доступные команды:*\n"
                "• `/start` или `/menu` - Главное меню\n"
                "• `/clear` - Очистка чата\n\n"
                "*Быстрые действия:*\n"
                "• 📊 Просмотр статистики\n"
                "• 📺 Управление отслеживаемыми каналами\n"
                "• 🎯 Настройка каналов назначения\n"
                "• 👥 Управление администраторами\n"
                "• 📤 Управление приглашениями\n"
                "• ⚙️ Настройки системы\n"
                "• 🗑️ Очистка текущего чата",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("📊 Статистика", callback_data='menu_stats')],
                    [InlineKeyboardButton("📺 Управление каналами", callback_data='menu_channels')],
                    [InlineKeyboardButton("🎯 Каналы назначения", callback_data='menu_destinations')],
                    [InlineKeyboardButton("👥 Управление админами", callback_data='menu_admins')],
                    [InlineKeyboardButton("📤 Приглашения", callback_data='menu_invitations')],
                    [InlineKeyboardButton("⚙️ Настройки", callback_data='menu_settings')],
                    [InlineKeyboardButton("🗑️ Очистить чат", callback_data='menu_clear')],
                ]),
                parse_mode='Markdown'
            )
        elif data == 'back_to_invitations':
            await self.show_invitations_menu(query, context, delete_old=True)
        elif data == 'back_to_stats':
            await self.show_stats_menu(query, context, delete_old=True)
        elif data == 'back_to_channels':
            await self.show_channels_menu(query, context, delete_old=True)
        elif data == 'back_to_destinations':
            await self.show_destinations_menu(query, context, delete_old=True)
        elif data == 'back_to_admins':
            await self.show_admins_menu(query, context, delete_old=True)
        elif data == 'cancel_operation':
            user_id = query.from_user.id
            if user_id in self.user_states:
                del self.user_states[user_id]
            await self.delete_and_send_new(
                query, context,
                "❌ Операция отменена.",
                InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]),
                parse_mode='Markdown'
            )
        else:
            try:
                await self.delete_and_send_new(
                    query, context,
                    f"❌ Неизвестная команда: {data}\nНажмите /start или /menu для перезагрузки.",
                    InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]),
                    parse_mode='Markdown'
                )
            except:
                try:
                    await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=f"❌ Неизвестная команда: {data}\nНажмите /start для перезагрузки."
                    )
                except:
                    pass
    
    async def show_invitations_menu(self, query, context, delete_old=False):
        """Меню управления приглашениями"""
        from config import ENABLE_INVITATIONS, MIN_STARS_FOR_INVITATION
        
        stats = db.get_today_invitation_stats()
        
        keyboard = [
            [InlineKeyboardButton("📊 Статистика отправки", callback_data='invite_stats')],
            [InlineKeyboardButton("👥 Список для приглашений", callback_data='invite_users_list')],
            [InlineKeyboardButton("📤 Тестовое приглашение", callback_data='invite_send_test')],
            [InlineKeyboardButton("⚙️ Настройки приглашений", callback_data='invite_settings')],
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_invitations')
            ],
        ]
        
        text = (
            f"📤 *Управление приглашениями*\n\n"
            f"*Статус:* {'✅ Включено' if ENABLE_INVITATIONS else '❌ Выключено'}\n"
            f"*Минимальное количество звезд:* `{MIN_STARS_FOR_INVITATION}`\n"
            f"*Сегодня отправлено:* `{stats['sent']}`\n"
            f"*Сегодня ошибок:* `{stats['failed']}`\n"
            f"*Процент успеха:* `{stats['success_rate']}%`\n\n"
            f"*Выберите опцию:*"
        )
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_invitation_stats(self, query, context, delete_old=False):
        """Статистика отправки приглашений"""
        stats = db.get_today_invitation_stats()
        
        cursor = db.conn.cursor()
        cursor.execute('''
            SELECT i.user_id, u.username, i.status, i.sent_at, i.error_message
            FROM invitations i
            LEFT JOIN users u ON i.user_id = u.user_id
            ORDER BY i.sent_at DESC
            LIMIT 10
        ''')
        
        recent = cursor.fetchall()
        
        text = (
            "📊 *Статистика приглашений*\n\n"
            f"*За сегодня:*\n"
            f"• Отправлено: `{stats['sent']}`\n"
            f"• Ошибок: `{stats['failed']}`\n"
            f"• Заблокировано: `{stats['blocked']}`\n"
            f"• Успешность: `{stats['success_rate']}%`\n\n"
            "*Последние 10 отправок:*\n"
        )
        
        for user_id, username, status, sent_at, error in recent:
            status_emoji = "✅" if status == 'sent' else "❌"
            time_str = sent_at.split(' ')[1][:5] if sent_at else "N/A"
            text += f"{status_emoji} `{username or user_id}` - {status} ({time_str})\n"
        
        keyboard = [[
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_invitations'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_users_for_invitation(self, query, context, delete_old=False):
        """Показать пользователей для приглашений - ТОЛЬКО ТЕХ, КТО НИКОГДА НЕ ПОЛУЧАЛ"""
        from config import MIN_STARS_FOR_INVITATION
        
        users = db.get_users_for_invitation(
            min_stars=MIN_STARS_FOR_INVITATION,
            limit=15,
            exclude_sent=True
        )
        
        if not users:
            text = (
                "👥 *Нет пользователей для приглашений*\n\n"
                "*Пользователи должны:*\n"
                "• Никогда не получать приглашение\n"
                "• Иметь не менее 5 звезд\n\n"
                "*Система отправляет приглашение ТОЛЬКО ОДИН РАЗ в жизни.*\n\n"
                "✅ *Все подходящие пользователи уже получили приглашения.*"
            )
        else:
            text = f"👥 *Пользователи для приглашений (НИКОГДА НЕ ПОЛУЧАВШИЕ)*\n\n"
            text += f"*Найдено:* `{len(users)}` пользователей\n\n"
            
            for i, user in enumerate(users, 1):
                username_display = f"`@{user['username']}`" if user['username'] else f"`ID: {user['user_id']}`"
                text += f"*{i}.* {username_display}\n"
                text += f"   ⭐ `{user['total_stars']}` звезд | 📨 `{user['total_comments']}` сообщ.\n"
                text += f"   📅 *Приглашений не было*\n\n"
        
        keyboard = [[
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_invitations'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def send_test_invitation(self, query, context, delete_old=False):
        """Отправить тестовое приглашение"""
        from config import INVITATION_CHAT_LINK, INVITATION_MESSAGES
        
        text = (
            "📤 *Тестовое приглашение*\n\n"
            "*Примеры сообщений:*\n\n"
        )
        
        for i, template in enumerate(INVITATION_MESSAGES, 1):
            text += f"*{i}.* {template.replace('{link}', INVITATION_CHAT_LINK)}\n\n"
        
        text += "*Система автоматически выбирает уникальное сообщение для каждого пользователя.*"
        
        keyboard = [[
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_invitations'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_invitation_settings(self, query, context, delete_old=False):
        """Настройки приглашений"""
        from config import (
            ENABLE_INVITATIONS, MIN_STARS_FOR_INVITATION, MAX_INVITATIONS_PER_DAY,
            INVITATION_COOLDOWN_MINUTES, ANTI_SPAM_PROTECTION, MESSAGES_BEFORE_SLEEP,
            SLEEP_AFTER_BATCH_MINUTES, RANDOM_DELAY_BETWEEN_MESSAGES,
            MIN_DELAY_SECONDS, MAX_DELAY_SECONDS, CHECK_BLOCK_INTERVAL
        )
        
        text = (
            "⚙️ *Настройки приглашений*\n\n"
            f"*Основные:*\n"
            f"• Включено: `{'Да' if ENABLE_INVITATIONS else 'Нет'}`\n"
            f"• Мин. звезд: `{MIN_STARS_FOR_INVITATION}`\n"
            f"• Макс. в день: `{MAX_INVITATIONS_PER_DAY}`\n"
            f"• Кулдаун: `{INVITATION_COOLDOWN_MINUTES}` мин.\n\n"
            
            f"*Защита от спама:*\n"
            f"• Антиспам: `{'Да' if ANTI_SPAM_PROTECTION else 'Нет'}`\n"
            f"• Сообщений до паузы: `{MESSAGES_BEFORE_SLEEP}`\n"
            f"• Пауза после: `{SLEEP_AFTER_BATCH_MINUTES}` мин.\n"
            f"• Случайная задержка: `{'Да' if RANDOM_DELAY_BETWEEN_MESSAGES else 'Нет'}`\n"
            f"• Задержка: `{MIN_DELAY_SECONDS}`-`{MAX_DELAY_SECONDS}` сек.\n"
            f"• Проверка блокировки: каждые `{CHECK_BLOCK_INTERVAL}` сообщ.\n\n"
            
            "*Для изменения настроек отредактируйте файл* `config.py`"
        )
        
        keyboard = [[
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_invitations'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)    
    async def show_clear_confirmation(self, query, context):
        """Показать подтверждение очистки чата"""
        chat_id = query.message.chat_id
        
        self.chats_to_clear.add(chat_id)
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, удалить все", callback_data='confirm_clear_chat'),
                InlineKeyboardButton("❌ Отменить", callback_data='cancel_clear_chat')
            ],
            [
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await self.delete_and_send_new(
            query, context,
            "⚠️ **Внимание! Вы уверены, что хотите очистить чат?**\n\n"
            "Это действие удалит ВСЕ сообщения в этом чате, включая сообщения других пользователей.\n"
            "Действие нельзя отменить!\n\n"
            "Продолжить?",
            reply_markup,
            parse_mode='Markdown'
        )
    
    async def execute_clear_chat(self, query, context):
        """Выполнить очистку чата"""
        chat_id = query.message.chat_id
        
        status_message = await context.bot.send_message(
            chat_id=chat_id,
            text="🔄 Начинаю очистку чата...",
            parse_mode='Markdown'
        )
        
        self.save_message_id(context, status_message.message_id)
        
        deleted_count = await self.clear_chat_messages(chat_id, context)
        
        await status_message.edit_text(
            text=f"✅ **Очистка завершена!**\n\n"
                 f"Удалено сообщений: `{deleted_count}`\n\n"
                 f"Чат очищен.",
            parse_mode='Markdown'
        )
        
        self.chats_to_clear.discard(chat_id)
        
        await asyncio.sleep(3)
        
        try:
            await status_message.delete()
        except:
            pass
        
        await self.send_main_menu(chat_id, query.from_user.id, context)
    
    async def cancel_clear_chat(self, query, context):
        """Отменить очистку чата"""
        chat_id = query.message.chat_id
        
        self.chats_to_clear.discard(chat_id)
        
        await self.delete_and_send_new(
            query, context,
            "❌ **Очистка чата отменена.**\n\n"
            "Сообщения не были удалены.",
            InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]),
            parse_mode='Markdown'
        )
    
    async def show_stats_menu(self, query, context, delete_old=False):
        """Меню статистики"""
        stats = db.get_system_stats()
        
        total_users = self.sanitize_text_for_markdown(str(stats['total_users']))
        active_channels = self.sanitize_text_for_markdown(str(stats['active_channels']))
        total_comments = self.sanitize_text_for_markdown(str(stats['total_comments']))
        total_stars = self.sanitize_text_for_markdown(str(stats['total_stars']))
        
        keyboard = [
            [InlineKeyboardButton("📈 Общая статистика", callback_data='stats_system')],
            [InlineKeyboardButton("🏆 Топ 10 пользователей", callback_data='stats_top_users')],
            [InlineKeyboardButton("👥 Все пользователи", callback_data='stats_all_users')],
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_stats')
            ],
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            f"📊 *Меню статистики*\n\n"
            f"• *Всего пользователей:* `{total_users}`\n"
            f"• *Активных каналов:* `{active_channels}`\n"
            f"• *Всего комментариев:* `{total_comments}`\n"
            f"• *Всего звезд:* `{total_stars}`\n\n"
            f"*Выберите опцию:*"
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_system_stats(self, query, context, delete_old=False):
        """Общая статистика системы"""
        stats = db.get_system_stats()
        channel_stats = db.get_channel_stats()
        
        total_users = self.sanitize_text_for_markdown(str(stats['total_users']))
        active_channels = self.sanitize_text_for_markdown(str(stats['active_channels']))
        total_comments = self.sanitize_text_for_markdown(str(stats['total_comments']))
        total_stars = self.sanitize_text_for_markdown(str(stats['total_stars']))
        comments_7days = self.sanitize_text_for_markdown(str(channel_stats['total_comments']))
        stars_7days = self.sanitize_text_for_markdown(str(channel_stats['total_stars']))
        unique_users = self.sanitize_text_for_markdown(str(channel_stats['unique_users']))
        updated_at = self.sanitize_text_for_markdown(str(stats.get('updated_at', 'только что')))
        
        text = (
            "📈 *Общая статистика системы*\n\n"
            "*📊 Основные показатели:*\n"
            f"• *Пользователей в базе:* `{total_users}`\n"
            f"• *Отслеживаемых каналов:* `{active_channels}`\n"
            f"• *Всего комментариев:* `{total_comments}`\n"
            f"• *Всего звезд:* `{total_stars}`\n\n"
            
            "*📈 Статистика за 7 дней:*\n"
            f"• *Комментариев:* `{comments_7days}`\n"
            f"• *Звезд:* `{stars_7days}`\n"
            f"• *Уникальных пользователей:* `{unique_users}`\n\n"
            f"🕒 *Обновлено:* `{updated_at}`"
        )
        
        keyboard = [
            [
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_stats'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_top_users(self, query, context, page=1, delete_old=False):
        """Топ пользователей"""
        top_users = db.get_top_users(limit=10, days=7)
        
        if not top_users:
            text = "🏆 *За последние 7 дней активности не зафиксировано.*"
        else:
            text = "🏆 *Топ 10 пользователей (за 7 дней)*\n\n"
            for i, (user_id, username, full_name, total_comments, total_stars, avg_stars) in enumerate(top_users, 1):
                safe_username = self.sanitize_text_for_markdown(username or "")
                safe_full_name = self.sanitize_text_for_markdown(full_name or "")
                safe_comments = self.sanitize_text_for_markdown(str(total_comments))
                safe_stars = self.sanitize_text_for_markdown(str(total_stars))
                safe_avg = self.sanitize_text_for_markdown(f"{avg_stars:.1f}")
                
                display_name = f"`@{safe_username}`" if username else f"`ID: {user_id}`"
                text += (
                    f"*{i}.* {display_name} ({safe_full_name})\n"
                    f"   📨 *Сообщений:* `{safe_comments}`\n"
                    f"   ⭐ *Звезд:* `{safe_stars}`\n"
                    f"   📊 *Среднее:* `{safe_avg}` ⭐/сообщ\n\n"
                )
        
        keyboard = [
            [
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_stats'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_all_users(self, query, context, page=1, delete_old=False):
        """Все пользователи с пагинацией"""
        result = db.get_all_users_paginated(page=page, page_size=25)
        users = result['users']
        
        if not users:
            text = "👥 *Нет пользователей в базе данных.*"
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_stats'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    message = await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    self.save_message_id(context, message.message_id)
            return
        
        text = f"👥 *Все пользователи (страница {page}/{result['total_pages']})*\n"
        text += f"*Всего:* `{self.sanitize_text_for_markdown(str(result['total_users']))}` пользователей\n\n"
        
        start_num = (page - 1) * 25 + 1
        for i, (user_id, username, full_name, total_comments, total_stars) in enumerate(users, start_num):
            safe_username = self.sanitize_text_for_markdown(username or "")
            safe_full_name = self.sanitize_text_for_markdown(full_name or "")
            safe_comments = self.sanitize_text_for_markdown(str(total_comments))
            safe_stars = self.sanitize_text_for_markdown(str(total_stars))
            
            display_name = f"`@{safe_username}`" if username else f"`ID: {user_id}`"
            text += f"*{i}.* {display_name} ({safe_full_name})\n"
            text += f"   📨 `{safe_comments}` сообщ. | ⭐ `{safe_stars}` звезд\n\n"
        
        keyboard = []
        nav_buttons = []
        
        if page > 1:
            nav_buttons.append(InlineKeyboardButton("⬅️ Предыдущая", callback_data=f'users_page_{page-1}'))
        if page < result['total_pages']:
            nav_buttons.append(InlineKeyboardButton("Следующая ➡️", callback_data=f'users_page_{page+1}'))
        
        if nav_buttons:
            keyboard.append(nav_buttons)
        
        keyboard.append([
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_stats'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_channels_menu(self, query, context, delete_old=False):
        """Меню управления каналами"""
        channels = db.get_all_channels(active_only=True)
        
        keyboard = [
            [InlineKeyboardButton("➕ Добавить канал", callback_data='channel_add')],
            [InlineKeyboardButton("📋 Список каналов", callback_data='channel_list')],
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_channels')
            ],
        ]
        
        text = (
            f"📺 *Управление каналами отслеживания*\n\n"
            f"*Сейчас отслеживается:* `{self.sanitize_text_for_markdown(str(len(channels)))}` каналов\n\n"
            f"*Выберите опции:*"
        )
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def start_add_channel(self, query, context, delete_old=False):
        """Начало добавления канала"""
        self.user_states[query.from_user.id] = 'awaiting_channel'
        
        keyboard = [[
            InlineKeyboardButton("❌ Отмена", callback_data='cancel_operation'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            "✏️ *Введите информацию о канале для добавления:*\n\n"
            "*📌 Для публичных каналов:*\n"
            "• `@channel_name` (username)\n"
            "• `https://t.me/channel_name` (ссылка)\n\n"
            "*📌 Для приватных каналов:*\n"
            "• `t.me/+invite_hash` (пригласительная ссылка)\n"
            "• Полная ссылка из приглашения\n\n"
            "⚠️ *Убедитесь, что аккаунт парсера подписан на этот канал!*\n"
            "Если нет, парсер попытается вступить автоматически.\n\n"
            "*Для отмены нажмите кнопку ниже.*"
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_channel_list(self, query, context, delete_old=False):
        """Список всех каналов"""
        channels = db.get_all_channels(active_only=True)
        
        if not channels:
            text = "📭 *Нет активных каналов для отслеживания.*"
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_channels'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    message = await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    self.save_message_id(context, message.message_id)
            return
        
        text = "*📋 Список отслеживаемых каналов:*\n\n"
        for i, (channel_id, channel_name) in enumerate(channels, 1):
            safe_channel_name = self.sanitize_text_for_markdown(channel_name)
            safe_channel_id = self.sanitize_text_for_markdown(channel_id)
            text += f"*{i}.* `{safe_channel_name}`\n"
            text += f"   *ID:* `{safe_channel_id}`\n\n"
        
        text += f"*Всего:* `{self.sanitize_text_for_markdown(str(len(channels)))}` каналов"
        
        keyboard = [
            [InlineKeyboardButton("🗑️ Удалить канал", callback_data='channel_remove_select')],
            [
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_channels'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ],
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_channel_remove_select(self, query, context, delete_old=False):
        """Выбор канала для удаления"""
        channels = db.get_all_channels(active_only=True)
        
        if not channels:
            text = "📭 *Нет каналов для удаления.*"
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='channel_list'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    message = await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    self.save_message_id(context, message.message_id)
            return
        
        text = "*🗑️ Выберите канал для удаления:*\n\n"
        
        keyboard = []
        for i, (channel_id, channel_name) in enumerate(channels, 1):
            safe_channel_name = self.sanitize_text_for_markdown(channel_name)
            short_name = safe_channel_name[:30] + "..." if len(safe_channel_name) > 30 else safe_channel_name
            keyboard.append([InlineKeyboardButton(f"{i}. {short_name}", callback_data=f'channel_remove_{channel_id}')])
        
        keyboard.append([
            InlineKeyboardButton("🔙 Назад", callback_data='channel_list'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def confirm_remove_channel(self, query, context, channel_id, delete_old=False):
        """Подтверждение удаления канала"""
        channels = db.get_all_channels(active_only=True)
        channel_name = next((name for cid, name in channels if cid == channel_id), "Неизвестный канал")
        
        safe_channel_name = self.sanitize_text_for_markdown(channel_name)
        safe_channel_id = self.sanitize_text_for_markdown(channel_id)
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, удалить", callback_data=f'confirm_remove_{channel_id}'),
                InlineKeyboardButton("❌ Нет, отмена", callback_data='channel_list')
            ],
            [
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            f"⚠️ *Вы уверены, что хотите удалить канал?*\n\n"
            f"*Канал:* `{safe_channel_name}`\n"
            f"*ID:* `{safe_channel_id}`\n\n"
            f"Статистика по этому каналу останется в базе."
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def remove_channel(self, query, context, channel_id, delete_old=False):
        """Удаление канала"""
        success = db.remove_channel(channel_id)
        
        if success:
            text = "✅ *Канал успешно удален из отслеживания.*\n🔄 Парсер автоматически обновится."
        else:
            text = "❌ *Ошибка при удалении канала.*"
        
        keyboard = [[
            InlineKeyboardButton("🔙 К списку каналов", callback_data='channel_list'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success_edit = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success_edit:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_destinations_menu(self, query, context, delete_old=False):
        """Меню управления каналами назначения"""
        stats_channel = db.get_destination_channel('stats')
        notify_channel = db.get_destination_channel('notifications')
        reports_channel = db.get_destination_channel('reports')
        
        keyboard = [
            [InlineKeyboardButton("📊 Канал для статистики", callback_data='dest_add_stats')],
            [InlineKeyboardButton("🔔 Канал для уведомлений", callback_data='dest_add_notifications')],
            [InlineKeyboardButton("📋 Канал для отчетов", callback_data='dest_add_reports')],
            [InlineKeyboardButton("📋 Список каналов", callback_data='dest_list')],
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_destinations')
            ],
        ]
        
        text = "*🎯 Управление каналов назначения*\n\n"
        text += "Здесь вы можете настроить каналы, куда система будет отправлять сообщения:\n\n"
        
        text += "*📊 Канал для статистики:*\n"
        if stats_channel:
            safe_name = self.sanitize_text_for_markdown(stats_channel['chat_name'])
            text += f"✅ *Настроен:* `{safe_name}`\n"
        else:
            text += "❌ *Не настроен*\n"
        
        text += "\n*🔔 Канал для уведомлений:*\n"
        if notify_channel:
            safe_name = self.sanitize_text_for_markdown(notify_channel['chat_name'])
            text += f"✅ *Настроен:* `{safe_name}`\n"
        else:
            text += "❌ *Не настроен*\n"
        
        text += "\n*📋 Канал для отчетов:*\n"
        if reports_channel:
            safe_name = self.sanitize_text_for_markdown(reports_channel['chat_name'])
            text += f"✅ *Настроен:* `{safe_name}`\n"
        else:
            text += "❌ *Не настроен*\n"
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def start_add_destination_channel(self, query, context, purpose, delete_old=False):
        """Начало добавления канала назначения"""
        purposes = {
            'stats': 'статистики',
            'notifications': 'уведомлений',
            'reports': 'отчетов'
        }
        
        self.user_states[query.from_user.id] = f'awaiting_dest_{purpose}'
        
        current = db.get_destination_channel(purpose)
        
        text = f"✏️ *Настройка канала для {purposes[purpose]}*\n\n"
        
        if current:
            safe_name = self.sanitize_text_for_markdown(current['chat_name'])
            safe_id = self.sanitize_text_for_markdown(str(current['chat_id']))
            text += f"*Текущий канал:* `{safe_name}` (`{safe_id}`)\n\n"
        
        text += (
            "*Введите ID чата/канала куда отправлять сообщения:*\n\n"
            "*Как получить ID:*\n"
            "1. Для канала: добавьте бота в канал как администратора\n"
            "2. Перешлите любое сообщение из канала этому боту\n"
            "3. Бот автоматически определит ID\n\n"
            "*Или введите ID вручную:*\n"
            "• Для канала: `-1001234567890`\n"
            "• Для группы: `-123456789`\n"
            "• Для пользователя: `123456789`\n\n"
            "*Для отмены нажмите кнопку ниже.*"
        )
        
        keyboard = [[
            InlineKeyboardButton("❌ Отмена", callback_data='cancel_operation'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_destination_list(self, query, context, delete_old=False):
        """Список всех каналов назначения"""
        channels = db.get_all_destination_channels()
        
        if not channels:
            text = "📭 *Нет настроенных каналов назначения.*"
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_destinations'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    message = await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    self.save_message_id(context, message.message_id)
            return
        
        text = "*📋 Настроенные каналы назначения:*\n\n"
        
        for i, channel in enumerate(channels, 1):
            status = "✅ *Активен*" if channel['is_active'] else "❌ *Неактивен*"
            purpose_map = {
                'stats': '📊 *Статистика*',
                'notifications': '🔔 *Уведомления*',
                'reports': '📋 *Отчеты*'
            }
            purpose = purpose_map.get(channel['purpose'], channel['purpose'])
            
            safe_name = self.sanitize_text_for_markdown(channel['chat_name'])
            safe_id = self.sanitize_text_for_markdown(str(channel['chat_id']))
            
            text += f"*{i}.* {purpose}\n"
            text += f"   *Канал:* `{safe_name}`\n"
            text += f"   *ID:* `{safe_id}`\n"
            text += f"   *Статус:* {status}\n\n"
        
        keyboard = []
        for i, channel in enumerate(channels, 1):
            keyboard.append([
                InlineKeyboardButton(f"🗑️ Удалить #{i}", callback_data=f'dest_remove_{channel["id"]}'),
                InlineKeyboardButton(f"📤 Тест #{i}", callback_data=f'dest_test_{channel["id"]}')
            ])
        
        keyboard.append([
            InlineKeyboardButton("🔙 Назад", callback_data='back_to_destinations'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def confirm_remove_destination(self, query, context, dest_id, delete_old=False):
        """Подтверждение удаления канала назначения"""
        channels = db.get_all_destination_channels()
        channel = next((c for c in channels if c['id'] == dest_id), None)
        
        if not channel:
            if delete_old:
                await self.delete_and_send_new(query, context, "❌ *Канал не найден.*", parse_mode='Markdown')
            else:
                await query.edit_message_text("❌ Канал не найден.")
            return
        
        purpose_map = {
            'stats': 'статистики',
            'notifications': 'уведомлений',
            'reports': 'отчетов'
        }
        purpose = purpose_map.get(channel['purpose'], channel['purpose'])
        
        safe_name = self.sanitize_text_for_markdown(channel['chat_name'])
        safe_id = self.sanitize_text_for_markdown(str(channel['chat_id']))
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, удалить", callback_data=f'confirm_dest_remove_{dest_id}'),
                InlineKeyboardButton("❌ Нет, отмена", callback_data='dest_list')
            ],
            [
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            f"⚠️ *Вы уверены, что хотите удалить канал назначения?*\n\n"
            f"*Назначение:* {purpose}\n"
            f"*Канал:* `{safe_name}`\n"
            f"*ID:* `{safe_id}`\n\n"
            f"После удаления сообщения перестанут отправляться в этот канал."
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def remove_destination(self, query, context, dest_id, delete_old=False):
        """Удаление канала назначения"""
        channels = db.get_all_destination_channels()
        channel = next((c for c in channels if c['id'] == dest_id), None)
        
        if not channel:
            if delete_old:
                await self.delete_and_send_new(query, context, "❌ *Канал не найден.*", parse_mode='Markdown')
            else:
                await query.edit_message_text("❌ Канал не найден.")
            return
        
        success = db.remove_destination_channel(channel['chat_id'], channel['purpose'])
        
        if success:
            text = f"✅ *Канал назначения успешно удален.*"
        else:
            text = "❌ *Ошибка при удалении канала.*"
        
        keyboard = [[
            InlineKeyboardButton("🔙 К списку каналов", callback_data='dest_list'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success_edit = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success_edit:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def test_destination_channel(self, query, context, dest_id, delete_old=False):
        """Тестирование отправки сообщения в канал назначения"""
        channels = db.get_all_destination_channels()
        channel = next((c for c in channels if c['id'] == dest_id), None)
        
        if not channel:
            if delete_old:
                await self.delete_and_send_new(query, context, "❌ *Канал не найден.*", parse_mode='Markdown')
            else:
                await query.edit_message_text("❌ Канал не найден.")
            return
        
        try:
            bot = context.bot
            
            purpose_map = {
                'stats': 'статистики',
                'notifications': 'уведомлений',
                'reports': 'отчетов'
            }
            purpose = purpose_map.get(channel['purpose'], channel['purpose'])
            
            test_message = (
                f"✅ *Тестовое сообщение*\n\n"
                f"Это канал настроен для отправки *{purpose}*.\n"
                f"*Время отправки:* `{query.message.date.strftime('%H:%M %d.%m.%Y')}`\n\n"
                f"Если вы видите это сообщение, канал работает корректно!"
            )
            
            await bot.send_message(
                chat_id=channel['chat_id'],
                text=test_message,
                parse_mode='Markdown'
            )
            
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='dest_list'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            safe_name = self.sanitize_text_for_markdown(channel['chat_name'])
            safe_id = self.sanitize_text_for_markdown(str(channel['chat_id']))
            
            text = (
                f"✅ *Тестовое сообщение отправлено в канал:*\n\n"
                f"*📝 Название:* `{safe_name}`\n"
                f"*🆔 ID:* `{safe_id}`\n\n"
                f"Проверьте, получили ли вы сообщение."
            )
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    await query.message.reply_text(text, reply_markup=reply_markup, parse_mode='Markdown')
            
        except Exception as e:
            logger.error(f"Ошибка отправки тестового сообщения: {e}")
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='dest_list'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            safe_error = self.sanitize_text_for_markdown(str(e))
            
            text = (
                f"❌ *Ошибка отправки тестового сообщения:*\n"
                f"`{safe_error}`\n\n"
                f"*Проверьте:*\n"
                f"1. Добавлен ли бот в канал?\n"
                f"2. Есть ли у бота права на отправку сообщений?\n"
                f"3. Верный ли ID канала?"
            )
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    await query.message.reply_text(text, reply_markup=reply_markup, parse_mode='Markdown')
    
    async def show_admins_menu(self, query, context, delete_old=False):
        """Меню управления администраторами"""
        admins = db.get_all_admins()
        
        keyboard = [
            [InlineKeyboardButton("➕ Добавить админа", callback_data='admin_add')],
            [InlineKeyboardButton("📋 Список админов", callback_data='admin_list')],
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_admins')
            ],
        ]
        
        text = (
            f"👥 *Управление администраторами*\n\n"
            f"*Текущих администраторов:* `{self.sanitize_text_for_markdown(str(len(admins)))}`\n\n"
            f"*Выберите опцию:*"
        )
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def start_add_admin(self, query, context, delete_old=False):
        """Начало добавления администратора"""
        self.user_states[query.from_user.id] = 'awaiting_admin_id'
        
        keyboard = [[
            InlineKeyboardButton("❌ Отмена", callback_data='cancel_operation'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            "✏️ *Введите Telegram ID пользователя для добавления в администраторы:*\n\n"
            "*ID можно получить у* @userinfobot\n"
            "*Пример:* `123456789`\n\n"
            "*Для отмены нажмите кнопку ниже.*"
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_admin_list(self, query, context, delete_old=False):
        """Список всех администраторов"""
        admins = db.get_all_admins()
        
        text = "*📋 Список администраторов:*\n\n"
        for i, admin_id in enumerate(admins, 1):
            safe_id = self.sanitize_text_for_markdown(str(admin_id))
            text += f"*{i}.* `ID: {safe_id}`\n"
        
        text += f"\n*Всего:* `{self.sanitize_text_for_markdown(str(len(admins)))}` администраторов"
        
        keyboard = [
            [InlineKeyboardButton("🗑️ Удалить админа", callback_data='admin_remove_select')],
            [
                InlineKeyboardButton("🔙 Назад", callback_data='back_to_admins'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ],
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_admin_remove_select(self, query, context, delete_old=False):
        """Выбор администратора для удаления"""
        admins = db.get_all_admins()
        
        if not admins:
            text = "📭 *Нет администраторов для удаления.*"
            keyboard = [[
                InlineKeyboardButton("🔙 Назад", callback_data='admin_list'),
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if delete_old:
                await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
            else:
                success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
                if not success:
                    message = await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=text,
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    self.save_message_id(context, message.message_id)
            return
        
        text = "*🗑️ Выберите администратора для удаления:*\n\n"
        
        keyboard = []
        for i, admin_id in enumerate(admins, 1):
            safe_id = self.sanitize_text_for_markdown(str(admin_id))
            keyboard.append([InlineKeyboardButton(f"{i}. ID: {safe_id}", callback_data=f'admin_remove_{admin_id}')])
        
        keyboard.append([
            InlineKeyboardButton("🔙 Назад", callback_data='admin_list'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def confirm_remove_admin(self, query, context, admin_id, delete_old=False):
        """Подтверждение удаления администратора"""
        safe_id = self.sanitize_text_for_markdown(str(admin_id))
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, удалить", callback_data=f'confirm_admin_remove_{admin_id}'),
                InlineKeyboardButton("❌ Нет, отмена", callback_data='admin_list')
            ],
            [
                InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
            ]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = (
            f"⚠️ *Вы уверены, что хотите удалить администратора?*\n\n"
            f"*ID администратора:* `{safe_id}`\n\n"
            f"После удаления пользователь потеряет доступ к панели управления."
        )
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def remove_admin(self, query, context, admin_id, delete_old=False):
        """Удаление администратора"""
        success = db.remove_admin(admin_id)
        
        safe_id = self.sanitize_text_for_markdown(str(admin_id))
        
        if success:
            text = f"✅ *Администратор {safe_id} успешно удален.*"
        else:
            text = f"❌ *Ошибка при удалении администратора {safe_id}.*"
        
        keyboard = [[
            InlineKeyboardButton("🔙 К списку админов", callback_data='admin_list'),
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success_edit = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success_edit:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def show_settings_menu(self, query, context, delete_old=False):
        """Меню настроек"""
        from config import MIN_STARS, IGNORE_FREE_COMMENTS, IGNORE_ADMINS, STATS_INTERVAL_MINUTES
        
        safe_min_stars = self.sanitize_text_for_markdown(str(MIN_STARS))
        safe_interval = self.sanitize_text_for_markdown(str(STATS_INTERVAL_MINUTES))
        
        keyboard = [
            [
                InlineKeyboardButton("🔙 Главное меню", callback_data='back_to_menu'),
                InlineKeyboardButton("🔄 Обновить", callback_data='menu_settings')
            ],
        ]
        
        text = (
            "⚙️ *Настройки системы*\n\n"
            f"• *Минимальное количество звезд:* `{safe_min_stars}`\n"
            f"• *Игнорировать бесплатные комментарии:* `{'Да' if IGNORE_FREE_COMMENTS else 'Нет'}`\n"
            f"• *Игнорировать администраторов:* `{'Да' if IGNORE_ADMINS else 'Нет'}`\n"
            f"• *Интервал отправки статистики:* `{safe_interval}` мин.\n\n"
            "*Для изменения настроек отредактируйте файл* `config.py`"
        )
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if delete_old:
            await self.delete_and_send_new(query, context, text, reply_markup, parse_mode='Markdown')
        else:
            success = await self.safe_edit_message(query.message, text, reply_markup, parse_mode='Markdown')
            if not success:
                message = await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                self.save_message_id(context, message.message_id)
    
    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Отмена текущей операции"""
        user_id = update.effective_user.id
        if user_id in self.user_states:
            del self.user_states[user_id]
        
        try:
            await update.message.delete()
        except Exception as e:
            logger.debug(f"Не удалось удалить сообщение: {e}")
        
        keyboard = [[
            InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')
        ]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        message = await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="❌ *Операция отменена.*",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        
        if 'cancel_messages' not in context.chat_data:
            context.chat_data['cancel_messages'] = []
        context.chat_data['cancel_messages'].append(message.message_id)
    
    def normalize_channel_input(self, text: str) -> str:
        """Нормализует ввод канала для сохранения в базу"""
        text = text.strip()
        
        if text.startswith('https://t.me/'):
            parts = text.replace('https://t.me/', '').split('/')
            if parts[0].startswith('+') or parts[0].startswith('joinchat/'):
                return text
            else:
                return f'@{parts[0]}'
        
        elif text.startswith('t.me/'):
            parts = text.replace('t.me/', '').split('/')
            if parts[0].startswith('+') or parts[0].startswith('joinchat/'):
                return f'https://{text}'
            else:
                return f'@{parts[0]}'
        
        elif not text.startswith('@') and not text.startswith('-100'):
            if text.startswith('+'):
                return f'https://t.me/{text}'
            else:
                return f'@{text}'
        
        return text
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка текстовых сообщений"""
        user_id = update.effective_user.id
        text = update.message.text
        
        if not await self.check_admin(user_id):
            return
        
        state = self.user_states.get(user_id)
        
        if state == 'awaiting_channel':
            try:
                channel_input = text.strip()
                
                if not channel_input:
                    await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text="❌ *Введите username или ссылку на канал.*",
                        parse_mode='Markdown'
                    )
                    return
                
                try:
                    await update.message.delete()
                except Exception as e:
                    logger.debug(f"Не удалось удалить сообщение: {e}")
                
                channel_id = self.normalize_channel_input(channel_input)
                
                safe_channel_id = self.sanitize_text_for_markdown(channel_id)
                safe_channel_input = self.sanitize_text_for_markdown(channel_input)
                
                if db.add_channel(channel_id, channel_input):
                    keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"✅ *Канал успешно добавлен в базу данных!*\n\n"
                             f"*📺 Идентификатор:* `{safe_channel_id}`\n"
                             f"*📝 Введенное имя:* `{safe_channel_input}`\n\n"
                             f"🔄 *Парсер автоматически обновится в течение 5-10 секунд!*\n\n"
                             f"*📢 Если аккаунт парсера не подписан на канал,*\n"
                             f"он попытается вступить автоматически при следующей загрузке.",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"❌ *Канал уже существует в базе данных или произошла ошибка.*",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                
                if 'channel_messages' not in context.chat_data:
                    context.chat_data['channel_messages'] = []
                context.chat_data['channel_messages'].append(message.message_id)
                
                if user_id in self.user_states:
                    del self.user_states[user_id]
                    
            except Exception as e:
                logger.error(f"Ошибка добавления канала: {e}")
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                safe_error = self.sanitize_text_for_markdown(str(e))
                
                message = await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"❌ *Ошибка при добавлении канала:*\n`{safe_error}`",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
                if 'channel_messages' not in context.chat_data:
                    context.chat_data['channel_messages'] = []
                context.chat_data['channel_messages'].append(message.message_id)
                
                if user_id in self.user_states:
                    del self.user_states[user_id]
        
        elif state and state.startswith('awaiting_dest_'):
            try:
                purpose = state.replace('awaiting_dest_', '')
                purposes = {
                    'stats': 'статистики',
                    'notifications': 'уведомлений',
                    'reports': 'отчетов'
                }
                
                chat_id = text.strip()
                
                if update.message.forward_from_chat:
                    chat_id = str(update.message.forward_from_chat.id)
                    chat_name = update.message.forward_from_chat.title
                elif update.message.forward_from:
                    chat_id = str(update.message.forward_from.id)
                    chat_name = f"{update.message.forward_from.first_name} {update.message.forward_from.last_name or ''}".strip()
                else:
                    if not re.match(r'^-?\d+$', chat_id):
                        await context.bot.send_message(
                            chat_id=update.effective_chat.id,
                            text="❌ *Введите числовой ID канала (например: -1001234567890)*\n"
                                 "*Или перешлите сообщение из нужного канала/чата.*",
                            parse_mode='Markdown'
                        )
                        return
                    
                    chat_name = f"Канал для {purposes[purpose]}"
                
                try:
                    await update.message.delete()
                except Exception as e:
                    logger.debug(f"Не удалось удалить сообщение: {e}")
                
                safe_chat_name = self.sanitize_text_for_markdown(chat_name)
                safe_chat_id = self.sanitize_text_for_markdown(chat_id)
                
                if db.add_destination_channel(chat_id, chat_name, purpose):
                    keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"✅ *Канал для {purposes[purpose]} успешно настроен!*\n\n"
                             f"*📺 Название:* `{safe_chat_name}`\n"
                             f"*🆔 ID:* `{safe_chat_id}`\n\n"
                             f"Теперь система будет отправлять *{purposes[purpose]}* в этот канал.",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"❌ *Ошибка при настройке канала.*",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                
                if 'destination_messages' not in context.chat_data:
                    context.chat_data['destination_messages'] = []
                context.chat_data['destination_messages'].append(message.message_id)
                
                if user_id in self.user_states:
                    del self.user_states[user_id]
                    
            except Exception as e:
                logger.error(f"Ошибка настройки канала назначения: {e}")
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                safe_error = self.sanitize_text_for_markdown(str(e))
                
                message = await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"❌ *Ошибка:*\n`{safe_error}`\n\n"
                         f"*Убедитесь, что:*\n"
                         f"1. ID канала правильный\n"
                         f"2. Бот добавлен в канал как администратор\n"
                         f"3. У бота есть права на отправку сообщений",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
                if 'destination_messages' not in context.chat_data:
                    context.chat_data['destination_messages'] = []
                context.chat_data['destination_messages'].append(message.message_id)
                
                if user_id in self.user_states:
                    del self.user_states[user_id]
        
        elif state == 'awaiting_admin_id':
            try:
                admin_id = int(text.strip())
                
                try:
                    await update.message.delete()
                except Exception as e:
                    logger.debug(f"Не удалось удалить сообщение: {e}")
                
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                safe_admin_id = self.sanitize_text_for_markdown(str(admin_id))
                
                if db.add_admin(admin_id):
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"✅ *Пользователь {safe_admin_id} добавлен в администраторы!*\n"
                             f"Теперь он может использовать команду `/start`",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    message = await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text=f"❌ *Пользователь {safe_admin_id} уже является администратором.*",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                    
                if 'admin_messages' not in context.chat_data:
                    context.chat_data['admin_messages'] = []
                context.chat_data['admin_messages'].append(message.message_id)
                    
            except ValueError:
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                message = await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text="❌ *Введите корректный числовой ID.*",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
                if 'admin_messages' not in context.chat_data:
                    context.chat_data['admin_messages'] = []
                context.chat_data['admin_messages'].append(message.message_id)
            except Exception as e:
                logger.error(f"Ошибка добавления админа: {e}")
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                safe_error = self.sanitize_text_for_markdown(str(e))
                message = await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"❌ *Ошибка:*\n`{safe_error}`",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
                if 'admin_messages' not in context.chat_data:
                    context.chat_data['admin_messages'] = []
                context.chat_data['admin_messages'].append(message.message_id)
            
            self.user_states.pop(user_id, None)
        
        else:
            if text and not text.startswith('/'):
                try:
                    await update.message.delete()
                except Exception as e:
                    logger.debug(f"Не удалось удалить сообщение: {e}")
                
                keyboard = [[InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                message = await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text="*Для управления системой используйте кнопки меню.*\n"
                         "*Или отправьте* `/start` *для открытия главного меню.*",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
                if 'other_messages' not in context.chat_data:
                    context.chat_data['other_messages'] = []
                context.chat_data['other_messages'].append(message.message_id)
    
    async def clear_chat_messages(self, chat_id, context):
        """Очищает сообщения в чате"""
        deleted_count = 0
        
        try:
            if 'all_message_ids' in context.chat_data:
                for message_id in context.chat_data['all_message_ids']:
                    if await self.safe_delete_message(chat_id, message_id, context):
                        deleted_count += 1
                        await asyncio.sleep(0.1)  # Небольшая задержка, чтобы не превысить лимиты API
            
            context.chat_data['all_message_ids'] = []
            
        except Exception as e:
            logger.error(f"Ошибка при очистке сообщений: {e}")
        
        return deleted_count
    
    async def stop(self):
        """Корректная остановка бота"""
        try:
            if self.app:
                self.bot_running = False
                logger.info("Остановка админ-бота...")
                await self.app.updater.stop()
                await self.app.stop()
                await self.app.shutdown()
                logger.info("✅ Админ-бот корректно остановлен")
        except Exception as e:
            logger.error(f"Ошибка при остановке бота: {e}")
    
    async def run_bot(self):
        try:
            logger.info("Запуск админ-бота...")
        
            custom_request = HTTPXRequest(
                connection_pool_size=64,
                pool_timeout=10.0,
                read_timeout=30.0,
                write_timeout=30.0
            )
            self.app = Application.builder().token(BOT_TOKEN).request(custom_request).build()
            
            self.app.add_handler(CommandHandler("start", self.start))
            self.app.add_handler(CommandHandler("menu", self.menu))
            self.app.add_handler(CommandHandler("clear", self.clear))
            self.app.add_handler(CommandHandler("cancel", self.cancel))
            
            self.app.add_handler(CallbackQueryHandler(self.button_handler))
            
            self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
            self.app.add_handler(MessageHandler(filters.FORWARDED, self.handle_message))
            
            await self.app.initialize()
            await self.app.start()
            await self.app.updater.start_polling()
            
            me = await self.app.bot.get_me()
            logger.info(f"✅ Бот запущен: @{me.username}")
            logger.info(f"   Имя: {me.first_name}")
            logger.info(f"   ID: {me.id}")
            logger.info("✅ Бот готов принимать команды!")
            
            self.bot_running = True
            
            while self.bot_running:
                await asyncio.sleep(1)
            
        except KeyboardInterrupt:
            logger.info("Получен сигнал остановки...")
        except Exception as e:
            logger.error(f"Критическая ошибка в боте: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.stop()

def main():
    """Основная функция запуска"""
    print("=" * 60)
    print("Запуск админ-бота с поддержкой приглашений")
    print("=" * 60)
    
    bot = AdminBot()
    
    try:
        asyncio.run(bot.run_bot())
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()