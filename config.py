import os
from pathlib import Path

API_ID = os.getenv('TG_API_ID', '0')
API_HASH = os.getenv('TG_API_HASH', '')

BOT_TOKEN = os.getenv('BOT_TOKEN', '')

AUTO_STATS_CHAT_ID = int(os.getenv('AUTO_STATS_CHAT_ID', '0'))

ADMIN_IDS = [int(x) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip().isdigit()]  # ID можно получить у @userinfobot

MONITORED_CHANNELS = []     
MIN_STARS = 1
IGNORE_FREE_COMMENTS = True
IGNORE_ADMINS = True

STATS_INTERVAL_MINUTES = 1439

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / 'telegram_stats.db'
SESSION_PATH = BASE_DIR / 'parser_session'

os.makedirs(BASE_DIR, exist_ok=True)

BOT_USE_PROXY = False  # Использовать прокси для бота

BOT_PROXY_HOST = os.getenv('BOT_PROXY_HOST', '')
BOT_PROXY_PORT = int(os.getenv('BOT_PROXY_PORT', '1080'))
BOT_PROXY_USERNAME = os.getenv('BOT_PROXY_USERNAME', '')
BOT_PROXY_PASSWORD = os.getenv('BOT_PROXY_PASSWORD', '')
BOT_PROXY_URL = f'socks5://{BOT_PROXY_USERNAME}:{BOT_PROXY_PASSWORD}@{BOT_PROXY_HOST}:{BOT_PROXY_PORT}'

PROXY_TEST_URL = 'https://api.telegram.org'

USE_PROXY = BOT_USE_PROXY
PROXY_TYPE = 'socks5'
AUTO_SWITCH_PROXY = True
MAX_RETRIES = 3

PAID_PROXY = {
    'host': BOT_PROXY_HOST,
    'port': BOT_PROXY_PORT,
    'username': BOT_PROXY_USERNAME,
    'password': BOT_PROXY_PASSWORD,
    'type': PROXY_TYPE
}

FREE_PROXIES = {
    'socks5': [],
    'http': [],
    'mtproto': []
}

MAX_RETRIES = 3

ENABLE_INVITATIONS = True
INVITATION_CHAT_LINK = "https://t.me/your_group_link"
MIN_STARS_FOR_INVITATION = 1
MAX_INVITATIONS_PER_DAY = 50
INVITATION_COOLDOWN_MINUTES = 30

INVITATION_MESSAGES = [
    "🌟 Привет! Вижу, ты активен в каналах. У нас есть специальная группа для активных пользователей. Присоединяйся: {link}",
    "🎯 Отличные комментарии! У нас есть закрытая группа с эксклюзивным контентом. Заходи: {link}",
    "💎 Заметила твою активность. Есть предложение присоединиться к нашему сообществу: {link}",
    "🚀 Ты получаешь много звезд! Присоединяйся к группе топ-комментаторов: {link}",
    "🏆 Вижу твой прогресс! У нас есть специальная группа для лучших участников: {link}"
]

ANTI_SPAM_PROTECTION = True
MESSAGES_BEFORE_SLEEP = 20
SLEEP_AFTER_BATCH_MINUTES = 10
RANDOM_DELAY_BETWEEN_MESSAGES = True
MIN_DELAY_SECONDS = 30
MAX_DELAY_SECONDS = 120

SPAMBOT_USERNAME = "SpamBot"
CHECK_BLOCK_INTERVAL = 10