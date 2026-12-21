#!/usr/bin/env python3
"""
Запуск только парсера
"""

import asyncio
import logging

async def main():
    print("=" * 60)
    print("📡 Запуск парсера")
    print("=" * 60)
    
    try:
        from parser import get_parser
        
        parser = get_parser()
        print("🔄 Парсер запускается...")
        await parser.run()
        
    except KeyboardInterrupt:
        print("\n🛑 Парсер остановлен")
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