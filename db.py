import sqlite3
from datetime import datetime, timedelta
from config import DB_PATH, AUTO_STATS_CHAT_ID
import json

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.init_database()
    
    def init_database(self):
        cursor = self.conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER,
                user_id INTEGER,
                username TEXT,
                full_name TEXT,
                channel_id TEXT,
                channel_name TEXT,
                stars_detected INTEGER,
                message_text TEXT,
                is_free BOOLEAN,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                total_comments INTEGER DEFAULT 0,
                total_stars INTEGER DEFAULT 0,
                last_seen DATETIME,
                first_seen DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS monitored_channels (
                channel_id TEXT PRIMARY KEY,
                channel_name TEXT,
                is_active BOOLEAN DEFAULT 1,
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admins (
                admin_id INTEGER PRIMARY KEY,
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS parser_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                event_data TEXT,
                processed BOOLEAN DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS destination_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT,
                chat_name TEXT,
                purpose TEXT,  -- 'stats', 'notifications', 'reports'
                is_active BOOLEAN DEFAULT 1,
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(chat_id, purpose)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS invitations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                message_template TEXT,
                stars_count INTEGER,
                status TEXT DEFAULT 'pending', -- pending, sent, failed, blocked
                sent_at DATETIME,
                delivered BOOLEAN DEFAULT 0,
                error_message TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS invitation_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date DATE,
                sent_count INTEGER DEFAULT 0,
                failed_count INTEGER DEFAULT 0,
                blocked_count INTEGER DEFAULT 0,
                success_rate FLOAT DEFAULT 0.0,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS spam_protection (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                parser_id INTEGER,
                last_message_sent DATETIME,
                messages_sent_today INTEGER DEFAULT 0,
                is_blocked BOOLEAN DEFAULT 0,
                block_reason TEXT,
                unblock_attempts INTEGER DEFAULT 0,
                last_unblock_attempt DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, parser_id)
            )
        ''')
        
        from config import ADMIN_IDS
        for admin_id in ADMIN_IDS:
            cursor.execute('''
                INSERT OR IGNORE INTO admins (admin_id) VALUES (?)
            ''', (admin_id,))
        
        if AUTO_STATS_CHAT_ID:
            cursor.execute('''
                INSERT OR IGNORE INTO destination_channels (chat_id, chat_name, purpose)
                VALUES (?, ?, ?)
            ''', (str(AUTO_STATS_CHAT_ID), "Авто-статистика (из конфига)", "stats"))
        
        self.conn.commit()
    
    def add_parser_event(self, event_type, event_data):
        """Добавить событие для парсера"""
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT INTO parser_events (event_type, event_data)
            VALUES (?, ?)
        ''', (event_type, json.dumps(event_data)))
        self.conn.commit()
        return cursor.lastrowid
    
    def get_pending_events(self, event_type=None):
        """Получить непрочитанные события"""
        cursor = self.conn.cursor()
        if event_type:
            cursor.execute('''
                SELECT id, event_type, event_data FROM parser_events
                WHERE processed = 0 AND event_type = ?
                ORDER BY created_at ASC
            ''', (event_type,))
        else:
            cursor.execute('''
                SELECT id, event_type, event_data FROM parser_events
                WHERE processed = 0
                ORDER BY created_at ASC
            ''')
        
        events = []
        for row in cursor.fetchall():
            events.append({
                'id': row[0],
                'event_type': row[1],
                'event_data': json.loads(row[2])
            })
        return events
    
    def mark_event_processed(self, event_id):
        """Пометить событие как обработанное"""
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE parser_events SET processed = 1 WHERE id = ?
        ''', (event_id,))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def clear_processed_events(self):
        """Очистить обработанные события"""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM parser_events WHERE processed = 1')
        self.conn.commit()
    
    def get_users_for_invitation(self, min_stars=5, limit=10, exclude_sent=True):
        """
        Получить пользователей для отправки приглашений - ТОЛЬКО ТЕХ, КОМУ НИКОГДА НЕ ОТПРАВЛЯЛИ
        exclude_sent игнорируется, всегда возвращаем только никогда не получавших
        """
        cursor = self.conn.cursor()
        
        query = '''
            SELECT 
                u.user_id, 
                u.username, 
                u.full_name, 
                u.total_stars,
                u.total_comments
            FROM users u
            WHERE u.total_stars >= ?
            AND u.user_id NOT IN (
                SELECT DISTINCT user_id 
                FROM invitations 
                WHERE status IN ('sent', 'pending', 'failed')
            )
            ORDER BY u.total_stars DESC
            LIMIT ?
        '''
        
        cursor.execute(query, (min_stars, limit))
        
        users = []
        for row in cursor.fetchall():
            users.append({
                'user_id': row[0],
                'username': row[1],
                'full_name': row[2],
                'total_stars': row[3],
                'total_comments': row[4],
                'last_invitation': None
            })
        return users
    
    def has_user_received_any_invitation(self, user_id: int) -> bool:
        """Проверяет, получал ли пользователь приглашение КОГДА-ЛИБО"""
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT COUNT(*) FROM invitations 
            WHERE user_id = ? 
            AND status IN ('sent', 'pending', 'failed')
        ''', (user_id,))
        count = cursor.fetchone()[0]
        return count > 0
    
    def save_invitation(self, user_id, message_template, stars_count, status='pending'):
        """Сохранить информацию об отправленном приглашении"""
        cursor = self.conn.cursor()
        
        cursor.execute('''
            INSERT INTO invitations (user_id, message_template, stars_count, status, sent_at)
            VALUES (?, ?, ?, ?, datetime('now'))
        ''', (user_id, message_template, stars_count, status))
        
        self.conn.commit()
        return cursor.lastrowid
    
    def update_invitation_status(self, invitation_id, status, error_message=None, delivered=False):
        """Обновить статус приглашения"""
        cursor = self.conn.cursor()
        
        if error_message:
            cursor.execute('''
                UPDATE invitations 
                SET status = ?, error_message = ?, delivered = ?
                WHERE id = ?
            ''', (status, error_message, delivered, invitation_id))
        else:
            cursor.execute('''
                UPDATE invitations 
                SET status = ?, delivered = ?
                WHERE id = ?
            ''', (status, delivered, invitation_id))
        
        self.conn.commit()
        return cursor.rowcount > 0
    
    def get_today_invitation_stats(self):
        """Получить статистику приглашений за сегодня"""
        cursor = self.conn.cursor()
        
        cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as sent,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) as blocked
            FROM invitations 
            WHERE date(sent_at) = date('now')
        ''')
        
        result = cursor.fetchone()
        total = result[0] or 1
        sent = result[1] or 0
        success_rate = round(sent / total * 100, 2) if total > 0 else 0
        
        return {
            'total': total,
            'sent': sent,
            'failed': result[2] or 0,
            'blocked': result[3] or 0,
            'success_rate': success_rate
        }
    
    def update_spam_protection_stats(self, user_id, parser_id, is_blocked=False, block_reason=None):
        """Обновить статистику защиты от спама"""
        cursor = self.conn.cursor()
        
        cursor.execute('SELECT 1 FROM spam_protection WHERE user_id = ? AND parser_id = ?', (user_id, parser_id))
        exists = cursor.fetchone()
        
        if exists:
            if is_blocked:
                cursor.execute('''
                    UPDATE spam_protection 
                    SET is_blocked = 1, 
                        block_reason = ?,
                        last_unblock_attempt = datetime('now'),
                        unblock_attempts = unblock_attempts + 1
                    WHERE user_id = ? AND parser_id = ?
                ''', (block_reason, user_id, parser_id))
            else:
                cursor.execute('''
                    UPDATE spam_protection 
                    SET last_message_sent = datetime('now'),
                        messages_sent_today = messages_sent_today + 1
                    WHERE user_id = ? AND parser_id = ?
                ''', (user_id, parser_id))
        else:
            cursor.execute('''
                INSERT INTO spam_protection (user_id, parser_id, last_message_sent, messages_sent_today, is_blocked, block_reason)
                VALUES (?, ?, datetime('now'), 1, ?, ?)
            ''', (user_id, parser_id, is_blocked, block_reason))
        
        self.conn.commit()
        return True
    
    def reset_daily_counters(self):
        """Сбросить дневные счетчики"""
        cursor = self.conn.cursor()
        cursor.execute('UPDATE spam_protection SET messages_sent_today = 0 WHERE date(last_message_sent) < date("now")')
        self.conn.commit()
        return True
    
    def get_spam_protection_stats(self, user_id, parser_id):
        """Получить статистику защиты от спама для пользователя"""
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT messages_sent_today, is_blocked, block_reason, last_message_sent
            FROM spam_protection 
            WHERE user_id = ? AND parser_id = ?
        ''', (user_id, parser_id))
        
        result = cursor.fetchone()
        if result:
            return {
                'messages_sent_today': result[0] or 0,
                'is_blocked': bool(result[1]),
                'block_reason': result[2],
                'last_message_sent': result[3]
            }
        return None
    
    def is_user_blocked(self, user_id, parser_id):
        """Проверка, заблокирован ли пользователь"""
        stats = self.get_spam_protection_stats(user_id, parser_id)
        return stats and stats['is_blocked']
    
    def get_parser_stats(self, parser_id):
        """Получить статистику для парсера"""
        cursor = self.conn.cursor()
        
        cursor.execute('''
            SELECT 
                SUM(messages_sent_today) as total_sent_today,
                SUM(CASE WHEN is_blocked = 1 THEN 1 ELSE 0 END) as blocked_count
            FROM spam_protection 
            WHERE parser_id = ?
        ''', (parser_id,))
        
        result = cursor.fetchone()
        return {
            'total_sent_today': result[0] or 0,
            'blocked_count': result[1] or 0
        }
    
    def add_channel(self, channel_id, channel_name):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO monitored_channels (channel_id, channel_name, is_active)
            VALUES (?, ?, 1)
        ''', (channel_id, channel_name))
        self.conn.commit()
        
        if cursor.rowcount > 0:
            self.add_parser_event('channel_added', {
                'channel_id': channel_id,
                'channel_name': channel_name,
                'timestamp': datetime.now().isoformat()
            })
            return True
        return False
    
    def remove_channel(self, channel_id):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE monitored_channels SET is_active = 0 WHERE channel_id = ?
        ''', (channel_id,))
        self.conn.commit()
        
        if cursor.rowcount > 0:
            self.add_parser_event('channel_removed', {
                'channel_id': channel_id,
                'timestamp': datetime.now().isoformat()
            })
            return True
        return False
    
    def get_all_channels(self, active_only=True):
        cursor = self.conn.cursor()
        query = 'SELECT channel_id, channel_name FROM monitored_channels'
        if active_only:
            query += ' WHERE is_active = 1'
        cursor.execute(query)
        return cursor.fetchall()
    
    def add_destination_channel(self, chat_id, chat_name, purpose='stats'):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO destination_channels (chat_id, chat_name, purpose, is_active)
            VALUES (?, ?, ?, 1)
        ''', (str(chat_id), chat_name, purpose))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def get_destination_channel(self, purpose='stats'):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT chat_id, chat_name FROM destination_channels
            WHERE purpose = ? AND is_active = 1
            ORDER BY added_at DESC LIMIT 1
        ''', (purpose,))
        
        result = cursor.fetchone()
        if result:
            return {
                'chat_id': result[0],
                'chat_name': result[1]
            }
        return None
    
    def get_all_destination_channels(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT id, chat_id, chat_name, purpose, is_active 
            FROM destination_channels 
            ORDER BY purpose, added_at DESC
        ''')
        
        channels = []
        for row in cursor.fetchall():
            channels.append({
                'id': row[0],
                'chat_id': row[1],
                'chat_name': row[2],
                'purpose': row[3],
                'is_active': bool(row[4])
            })
        return channels
    
    def remove_destination_channel(self, chat_id, purpose=None):
        cursor = self.conn.cursor()
        if purpose:
            cursor.execute('''
                DELETE FROM destination_channels 
                WHERE chat_id = ? AND purpose = ?
            ''', (str(chat_id), purpose))
        else:
            cursor.execute('''
                DELETE FROM destination_channels 
                WHERE chat_id = ?
            ''', (str(chat_id),))
        
        self.conn.commit()
        return cursor.rowcount > 0
    
    def update_destination_channel(self, old_chat_id, new_chat_id, new_chat_name, purpose='stats'):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE destination_channels 
            SET chat_id = ?, chat_name = ?, added_at = CURRENT_TIMESTAMP
            WHERE chat_id = ? AND purpose = ?
        ''', (str(new_chat_id), new_chat_name, str(old_chat_id), purpose))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def is_admin(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT 1 FROM admins WHERE admin_id = ?', (user_id,))
        return cursor.fetchone() is not None
    
    def add_admin(self, admin_id):
        cursor = self.conn.cursor()
        cursor.execute('INSERT OR IGNORE INTO admins (admin_id) VALUES (?)', (admin_id,))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def remove_admin(self, admin_id):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM admins WHERE admin_id = ?', (admin_id,))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def get_all_admins(self):
        cursor = self.conn.cursor()
        cursor.execute('SELECT admin_id FROM admins ORDER BY added_at')
        return [row[0] for row in cursor.fetchall()]
    
    def save_comment(self, comment_data):
        cursor = self.conn.cursor()
        
        try:
            cursor.execute('''
                INSERT INTO comments 
                (message_id, user_id, username, full_name, channel_id, channel_name, 
                 stars_detected, message_text, is_free)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                comment_data['message_id'],
                comment_data['user_id'],
                comment_data['username'],
                comment_data['full_name'],
                comment_data['channel_id'],
                comment_data['channel_name'],
                comment_data['stars_detected'],
                comment_data['message_text'],
                comment_data['is_free']
            ))
            
            cursor.execute('''
                INSERT OR REPLACE INTO users (user_id, username, full_name, total_comments, total_stars, last_seen)
                VALUES (
                    ?,
                    ?,
                    ?,
                    COALESCE((SELECT total_comments FROM users WHERE user_id = ?), 0) + 1,
                    COALESCE((SELECT total_stars FROM users WHERE user_id = ?), 0) + ?,
                    CURRENT_TIMESTAMP
                )
            ''', (
                comment_data['user_id'],
                comment_data['username'],
                comment_data['full_name'],
                comment_data['user_id'],
                comment_data['user_id'],
                comment_data['stars_detected']
            ))
            
            self.conn.commit()
            return True
            
        except Exception as e:
            print(f"Ошибка при сохранении комментария: {e}")
            self.conn.rollback()
            return False
    
    def get_user_stats(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT total_comments, total_stars FROM users WHERE user_id = ?
        ''', (user_id,))
        
        result = cursor.fetchone()
        if result:
            return {
                'total_comments': result[0] or 0,
                'total_stars': result[1] or 0
            }
        return {'total_comments': 0, 'total_stars': 0}
    
    def get_user_recent_comments(self, user_id, limit=5):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT channel_name, stars_detected, timestamp 
            FROM comments 
            WHERE user_id = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        ''', (user_id, limit))
        
        comments = []
        for row in cursor.fetchall():
            comments.append({
                'channel_name': row[0],
                'stars_detected': row[1],
                'timestamp': row[2]
            })
        return comments
    
    def get_system_stats(self):
        cursor = self.conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM users')
        total_users = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM monitored_channels WHERE is_active = 1')
        active_channels = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*), SUM(stars_detected) FROM comments')
        result = cursor.fetchone()
        total_comments = result[0] or 0
        total_stars = result[1] or 0
        
        return {
            'total_users': total_users,
            'active_channels': active_channels,
            'total_comments': total_comments,
            'total_stars': total_stars,
            'updated_at': datetime.now().strftime('%H:%M:%S %d.%m.%Y')
        }
    
    def get_top_users(self, limit=10, days=None):
        cursor = self.conn.cursor()
        
        where_clause = ''
        params = (limit,)
        
        if days:
            where_clause = 'WHERE c.timestamp >= datetime("now", ?)'
            params = (f'-{days} days', limit)
        
        query = f'''
            SELECT 
                u.user_id, u.username, u.full_name,
                COUNT(c.id) as total_comments,
                SUM(c.stars_detected) as total_stars,
                CAST(SUM(c.stars_detected) AS FLOAT) / COUNT(c.id) as avg_stars
            FROM users u
            INNER JOIN comments c ON u.user_id = c.user_id
            {where_clause}
            GROUP BY u.user_id, u.username, u.full_name
            ORDER BY total_stars DESC
            LIMIT ?
        '''
        
        cursor.execute(query, params)
        return cursor.fetchall()
    
    def get_all_users_paginated(self, page=1, page_size=25):
        cursor = self.conn.cursor()
        offset = (page - 1) * page_size
        
        cursor.execute('SELECT COUNT(*) FROM users')
        total = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT user_id, username, full_name, total_comments, total_stars
            FROM users
            ORDER BY total_stars DESC
            LIMIT ? OFFSET ?
        ''', (page_size, offset))
        
        users = cursor.fetchall()
        total_pages = (total + page_size - 1) // page_size
        
        return {
            'users': users,
            'page': page,
            'total_pages': total_pages,
            'total_users': total
        }
    
    def get_channel_stats(self, channel_id=None, days=7):
        cursor = self.conn.cursor()
        
        if channel_id:
            cursor.execute('''
                SELECT 
                    COUNT(*) as total_comments,
                    SUM(stars_detected) as total_stars,
                    COUNT(DISTINCT user_id) as unique_users
                FROM comments
                WHERE channel_id = ? AND timestamp >= datetime('now', ?)
            ''', (channel_id, f'-{days} days'))
        else:
            cursor.execute('''
                SELECT 
                    COUNT(*) as total_comments,
                    SUM(stars_detected) as total_stars,
                    COUNT(DISTINCT user_id) as unique_users
                FROM comments
                WHERE timestamp >= datetime('now', ?)
            ''', (f'-{days} days',))
        
        result = cursor.fetchone()
        if result:
            return {
                'total_comments': result[0] or 0,
                'total_stars': result[1] or 0,
                'unique_users': result[2] or 0
            }
        return {'total_comments': 0, 'total_stars': 0, 'unique_users': 0}
    
    def get_daily_stats(self, days=7):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT 
                DATE(timestamp) as day,
                COUNT(*) as total_comments,
                SUM(stars_detected) as total_stars,
                COUNT(DISTINCT user_id) as unique_users
            FROM comments
            WHERE timestamp >= datetime('now', ?)
            GROUP BY DATE(timestamp)
            ORDER BY day DESC
        ''', (f'-{days} days',))
        
        stats = []
        for row in cursor.fetchall():
            stats.append({
                'day': row[0],
                'total_comments': row[1] or 0,
                'total_stars': row[2] or 0,
                'unique_users': row[3] or 0
            })
        return stats
    
    def get_user_activity_timeline(self, user_id, days=30):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT 
                DATE(timestamp) as day,
                COUNT(*) as total_comments,
                SUM(stars_detected) as total_stars
            FROM comments
            WHERE user_id = ? AND timestamp >= datetime('now', ?)
            GROUP BY DATE(timestamp)
            ORDER BY day
        ''', (user_id, f'-{days} days'))
        
        timeline = []
        for row in cursor.fetchall():
            timeline.append({
                'day': row[0],
                'total_comments': row[1] or 0,
                'total_stars': row[2] or 0
            })
        return timeline
    
    def get_channel_top_users(self, channel_id, limit=10):
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT 
                u.user_id, u.username, u.full_name,
                COUNT(c.id) as total_comments,
                SUM(c.stars_detected) as total_stars
            FROM users u
            INNER JOIN comments c ON u.user_id = c.user_id
            WHERE c.channel_id = ?
            GROUP BY u.user_id, u.username, u.full_name
            ORDER BY total_stars DESC
            LIMIT ?
        ''', (channel_id, limit))
        
        return cursor.fetchall()
    
    def cleanup_old_data(self, days=90):
        cursor = self.conn.cursor()
        try:
            cursor.execute('''
                DELETE FROM comments 
                WHERE timestamp < datetime('now', ?)
            ''', (f'-{days} days',))
            
            cursor.execute('''
                DELETE FROM users 
                WHERE user_id NOT IN (SELECT DISTINCT user_id FROM comments)
            ''')
            
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Ошибка очистки данных: {e}")
            self.conn.rollback()
            return False
    
    def close(self):
        self.conn.close()

db = Database()