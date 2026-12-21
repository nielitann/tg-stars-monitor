#!/usr/bin/env python3
"""
Запуск всей системы через Python
"""

import subprocess
import sys
import time
import signal
import os

def main():
    print("=" * 60)
    print("Telegram Stars System - Комплексное решение")
    print("=" * 60)
    
    parser_process = None
    bot_process = None
    
    try:
        print("1. Запускаю парсер...")
        parser_process = subprocess.Popen(
            [sys.executable, "run_parser.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        print("🔄 Инициализация парсера...")
        time.sleep(5)
        
        print("2. Запускаю админ-бота...")
        bot_process = subprocess.Popen(
            [sys.executable, "run_bot.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        print("\n" + "=" * 60)
        print("✅ Система успешно запущена!")
        print("📊 Для управления используйте команду /start в боте")
        print("🛑 Для остановки нажмите Ctrl+C")
        print("=" * 60 + "\n")
        
        def read_output(process, name):
            try:
                for line in iter(process.stdout.readline, ''):
                    if line:
                        print(f"[{name}] {line.strip()}")
            except:
                pass
        
        import threading
        
        parser_thread = threading.Thread(target=read_output, args=(parser_process, "Парсер"), daemon=True)
        bot_thread = threading.Thread(target=read_output, args=(bot_process, "Бот"), daemon=True)
        
        parser_thread.start()
        bot_thread.start()
        
        while True:
            if parser_process.poll() is not None:
                print("[Система] Парсер завершил работу")
                break
            if bot_process.poll() is not None:
                print("[Система] Бот завершил работу")
                break
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n\n🛑 Остановка системы по запросу пользователя...")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("\n🔄 Останавливаю процессы...")
        
        if bot_process and bot_process.poll() is None:
            bot_process.terminate()
            bot_process.wait()
            print("✅ Бот остановлен")
        
        if parser_process and parser_process.poll() is None:
            parser_process.terminate()
            parser_process.wait()
            print("✅ Парсер остановлен")
        
        print("\n✅ Система полностью остановлена")

if __name__ == '__main__':
    main()