import sqlite3
import os

db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'votes.db')

if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        cursor.execute("ALTER TABLE vote_topic ADD COLUMN is_anonymous BOOLEAN DEFAULT 0")
        print("成功添加 is_anonymous 列到 vote_topic 表")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("列 is_anonymous 已存在，无需添加")
        else:
            print(f"错误: {e}")
    
    conn.commit()
    conn.close()
else:
    print(f"数据库文件不存在: {db_path}")
    print("首次运行应用时会自动创建数据库")
