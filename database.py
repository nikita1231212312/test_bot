# database.py
import sqlite3

DB = "submissions.db"

def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            content_type TEXT,
            file_id TEXT,
            caption TEXT,
            status TEXT,
            manager_id INTEGER,
            manager_comments TEXT,
            channel_post_id INTEGER
        )
    ''')
    conn.commit()
    conn.close()

def add_submission(user_id, username, content_type, file_id, caption):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        INSERT INTO submissions
        (user_id, username, content_type, file_id, caption, status)
        VALUES (?, ?, ?, ?, ?, 'pending')
    ''', (user_id, username, content_type, file_id, caption))
    sub_id = c.lastrowid
    conn.commit()
    conn.close()
    return sub_id

def get_submission(sub_id):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('SELECT * FROM submissions WHERE id = ?', (sub_id,))
    sub = c.fetchone()
    conn.close()
    return sub

def update_submission_status(sub_id, status, manager_id=None, manager_comments=None, channel_post_id=None):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        UPDATE submissions
        SET status = ?, manager_id = ?, manager_comments = ?, channel_post_id = ?
        WHERE id = ?
    ''', (status, manager_id, manager_comments, channel_post_id, sub_id))
    conn.commit()
    conn.close()

def count_checked_by_manager(manager_id):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        SELECT COUNT(*) FROM submissions
        WHERE manager_id = ? AND status IN ('approved', 'rejected')
    ''', (manager_id,))
    count = c.fetchone()[0]
    conn.close()
    return count