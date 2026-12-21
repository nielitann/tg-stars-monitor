#!/usr/bin/env python3
"""
Основной скрипт для запуска всей системы
"""

import asyncio
import logging
import signal
import sys
from admin_bot import AdminBot
from auto_stats import stats_sender
from parser import get_parser

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class SystemManager:
    def __init__(self):
        self.admin_bot = None
        self.parser = None
        self.running = False
        self.tasks = []
    
    async def run_admin_bot(self):
        """Запуск админ-бота"""
        try:
            self.admin_bot = AdminBot()
            logger.info("🚀 Запуск админ-бота...")
            await self.admin_bot.run_bot()
        except Exception as e:
            logger.error(f"❌ Ошибка в админ-боте: {e}")
        finally:
            logger.info("✅ Админ-бот остановлен")
    
    async def run_parser(self):
        """Запуск парсера"""
        try:
            self.parser = get_parser()
            logger.info("🚀 Запуск парсера с поддержкой приглашений...")
            await self.parser.run()
        except Exception as e:
            logger.error(f"❌ Ошибка в парсере: {e}")
        finally:
            logger.info("✅ Парсер остановлен")
    
    async def run_auto_stats(self):
        """Запуск автоматической отправки статистики"""
        try:
            logger.info("🚀 Запуск авто-статистики...")
            await stats_sender.run()
        except Exception as e:
            logger.error(f"❌ Ошибка в авто-статистике: {e}")
        finally:
            logger.info("✅ Авто-статистика остановлена")
    
    async def shutdown(self):
        """Корректное завершение работы"""
        if not self.running:
            return
        
        self.running = False
        logger.info("🛑 Остановка системы...")
        
        if hasattr(stats_sender, 'stop'):
            stats_sender.stop()
        
        if self.parser:
            try:
                await self.parser.stop()
            except:
                pass
        
        if self.admin_bot:
            try:
                await self.admin_bot.stop()
            except:
                pass
        
        for task in self.tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        logger.info("✅ Все компоненты остановлены")
    
    async def main(self):
        """Основная функция запуска"""
        print("=" * 60)
        print("🌟 Telegram Stars System - Полная система с приглашениями")
        print("=" * 60)
        print("Запускаю компоненты:")
        print("1. 🤖 Админ-бот - управление системой и приглашениями")
        print("2. 📡 Парсер - сбор статистики и отправка приглашений")
        print("3. 📊 Авто-статистика - отправка отчетов")
        print("=" * 60)
        
        self.running = True
        
        try:
            
            parser_task = asyncio.create_task(self.run_parser())
            
            await asyncio.sleep(5)
            
            admin_task = asyncio.create_task(self.run_admin_bot())
            
            stats_task = asyncio.create_task(self.run_auto_stats())
            
            self.tasks = [parser_task, admin_task, stats_task]
            
            await asyncio.gather(*self.tasks, return_exceptions=True)
            
        except KeyboardInterrupt:
            logger.info("\n🛑 Получен сигнал остановки...")
        except Exception as e:
            logger.error(f"❌ Критическая ошибка: {e}")
        finally:
            await self.shutdown()
            print("\n✅ Система полностью остановлена")

def signal_handler(signum, frame):
    """Обработчик сигналов"""
    print(f"\n🛑 Получен сигнал {signum}, остановка системы...")
    sys.exit(0)

if __name__ == '__main__':
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        manager = SystemManager()
        asyncio.run(manager.main())
    except KeyboardInterrupt:
        print("\n🛑 Программа остановлена пользователем")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка при запуске: {e}")
        import traceback
        traceback.print_exc()