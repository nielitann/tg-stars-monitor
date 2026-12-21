# Telegram Stars Parser & Admin System

Связка из Telethon-парсера, админ-бота на `python-telegram-bot` и SQLite для отслеживания платных комментариев за звёзды (Telegram Stars) в каналах, сбора статистики и автоматической рассылки приглашений.

Все зашитые токены, `API_ID`, `API_HASH`, прокси-пароли, `.session` и база из репозитория вычищены — всё берётся через переменные окружения.

## Как система работает

По сути это три независимых воркера, которые стартуют вместе из `start_all.py` (или по отдельности через `run_bot.py` / `run_parser.py`) и общаются через общую SQLite-базу `db.py`:

1. **Парсер (`parser.py`, альтернативный фикс `fixed_parser.py`)**:
   - Подключается к аккаунту Telegram через Telethon (поддерживает работу через SOCKS5-прокси `PySocks`, чтобы не ловить отвалы).
   - Слушает новые сообщения/комментарии в каналах из таблицы `monitored_channels`, выцепляет донаты звёздами (учитывает `MIN_STARS`, умеет игнорировать бесплатные комменты и админов).
   - Складывает события в таблицы `comments`, `users` и `parser_events`.
   - При наличии `destination_channels` умеет пересылать уведомления через бота в целевые чаты.

2. **Менеджер приглашений (`invitation_manager.py`)**:
   - Если пользователь накидал звёзд >= `MIN_STARS_FOR_INVITATION`, ставит его в очередь на отправку инвайта со ссылкой `INVITATION_CHAT_LINK`.
   - Встроены антиспам-тормоза: случайные задержки, перерывы после пачек сообщений, дневной лимит (`MAX_INVITATIONS_PER_DAY`), ротация шаблонов и автопроверка аккаунта через `@SpamBot` при ошибках вроде `PeerFloodError` / `FloodWaitError`.

3. **Админ-бот (`admin_bot.py`) и автоотчёты (`auto_stats.py`)**:
   - Управление списком отслеживаемых каналов, каналами назначения, админами, фильтрами и приглашениями прямо из Telegram через inline-кнопки (`/start`, `/menu`).
   - `auto_stats.py` раз в заданный интервал (`STATS_INTERVAL_MINUTES`) собирает сводку по комментариям и звёздам и кидает её в `AUTO_STATS_CHAT_ID`.

## Скрипты авторизации и отладки

В папке лежат отдельные скрипты, чтобы не трахаться с первичной авторизацией Telethon руками:
- `auth_client.py` / `auth_simple.py` — вход по номеру телефона (с поддержкой 2FA) и проверка API-ключей;
- `auth_qr.py` — вход по QR-коду прямо в консоли (если `qrcode-terminal` установлен);
- `check_auth.py`, `check_account.py`, `debug_config.py`, `test_*.py` — быстрая проверка сессии, прокси и бота.

## Запуск

1. Установить зависимости:

```bash
pip install -r requirements.txt
```

2. Задать переменные окружения (ориентир — `.env.example`):
   - `TG_API_ID`, `TG_API_HASH` — ключи Telegram API;
   - `BOT_TOKEN` — токен управляющего бота;
   - `ADMIN_IDS` — ID админов через запятую;
   - `AUTO_STATS_CHAT_ID` — ID чата для автостатистики;
   - `BOT_PROXY_HOST`, `BOT_PROXY_PORT`, `BOT_PROXY_USERNAME`, `BOT_PROXY_PASSWORD` — если `BOT_USE_PROXY = True` в `config.py`.

3. Авторизовать Telethon-сессию:

```bash
python auth_qr.py
# или по телефону:
python auth_client.py
```

4. Поднять всю связку целиком:

```bash
python start_all.py
```
