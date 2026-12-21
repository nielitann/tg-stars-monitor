#!/usr/bin/env python3
"""
Отладочный запуск системы
"""

import asyncio
import logging
import signal
import sys

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG,
    handlers=[
        logging.FileHandler('system_debug.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

async def run_components():
    """Запуск компонентов системы"""
    from admin_bot import AdminBot
    from fixed_parser import get_parser
    from auto_stats import stats_sender
    
    tasks = []
    
    try:
        admin_bot = AdminBot()
        admin_task = asyncio.create_task(admin_bot.run_bot())
        tasks.append(admin_task)
        
        parser = get_parser()
        parser_task = asyncio.create_task(parser.run())
        tasks.append(parser_task)
        
        stats_task = asyncio.create_task(stats_sender.run())
        tasks.append(stats_task)
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
    except KeyboardInterrupt:
        logger.info("🛑 Получен сигнал остановки...")
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        stats_sender.stop()
        
        for task in tasks:
            if not task.done():
                task.cancel()
        
        logger.info("✅ Система остановлена")

def signal_handler(signum, frame):
    """Обработчик сигналов"""
    print(f"\n🛑 Получен сигнал {signum}, остановка системы...")
    sys.exit(0)

if __name__ == '__main__':
    print("=" * 60)
    print("🔧 ОТЛАДОЧНЫЙ РЕЖИМ СИСТЕМЫ")
    print("=" * 60)
    print("Логи будут сохранены в файлы:")
    print("  • system_debug.log - общие логи системы")
    print("  • parser_debug.log - детальные логи парсера")
    print("=" * 60)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        asyncio.run(run_components())
    except KeyboardInterrupt:
        print("\n🛑 Программа остановлена пользователем")