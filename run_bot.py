#!/usr/bin/env python3
"""
Запуск только админ-бота
"""

import asyncio
import logging
import signal

async def main():
    print("=" * 60)
    print("🤖 Запуск админ-бота")
    print("=" * 60)
    
    try:
        from admin_bot import AdminBot
        
        bot = AdminBot()
        print("🔄 Бот запускается...")
        await bot.run_bot()
        
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    asyncio.run(main())