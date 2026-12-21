#!/usr/bin/env python3
"""
Простой тест для проверки работы бота
"""

import asyncio
import logging
from telegram import Bot, Update
from telegram.ext import Application, CommandHandler, ContextTypes

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Простая команда /start"""
    user = update.effective_user
    logger.info(f"Получена команда /start от {user.id}")
    
    await update.message.reply_text(
        f"👋 Привет, {user.first_name}!\n"
        f"🆔 Твой ID: {user.id}\n"
        f"✅ Бот работает!"
    )

async def test():
    """Тестирование бота"""
    print("="*60)
    print("ТЕСТИРОВАНИЕ ТЕЛЕГРАМ БОТА")
    print("="*60)
    
    from config import BOT_TOKEN
    
    if not BOT_TOKEN or BOT_TOKEN == 'ваш_токен_бота':
        print("❌ BOT_TOKEN не настроен в config.py!")
        return
    
    print(f"Токен: {BOT_TOKEN[:10]}...")
    
    try:
        application = Application.builder().token(BOT_TOKEN).build()
        
        application.add_handler(CommandHandler("start", start))
        
        await application.initialize()
        await application.start()
        
        bot = application.bot
        me = await bot.get_me()
        print(f"\n✅ Бот инициализирован:")
        print(f"   👤 Имя: {me.first_name}")
        print(f"   📱 Username: @{me.username}")
        print(f"   🆔 ID: {me.id}")
        
        await application.updater.start_polling()
        
        print("\n" + "="*60)
        print("✅ Бот запущен и готов принимать команды!")
        print("Отправьте /start боту в Telegram")
        print("="*60)
        
        import signal
        
        loop = asyncio.get_event_loop()
        stop = loop.create_future()
        
        def signal_handler():
            if not stop.done():
                stop.set_result(None)
        
        loop.add_signal_handler(signal.SIGINT, signal_handler)
        loop.add_signal_handler(signal.SIGTERM, signal_handler)
        
        await stop
        
    except Exception as e:
        print(f"\n❌ Ошибка: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if 'application' in locals():
            await application.updater.stop()
            await application.stop()
            await application.shutdown()
        print("\n✅ Тест завершен")

if __name__ == '__main__':
    asyncio.run(test())