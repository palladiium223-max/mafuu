# Ficheiro: create_db.py
import sqlite3
from werkzeug.security import generate_password_hash

DB_FILE = "database.db"
print(f"A criar a base de dados '{DB_FILE}' com a estrutura completa...")
conn = sqlite3.connect(DB_FILE)
cursor = conn.cursor()

# Tabela users
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT UNIQUE, password TEXT,
    is_admin INTEGER DEFAULT 0, wallet REAL DEFAULT 0, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")
print("Tabela 'users' criada.")

# Tabela logins
cursor.execute("""
CREATE TABLE IF NOT EXISTS logins (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, senha TEXT, cpf TEXT, name TEXT, city TEXT,
    state TEXT, zip_code TEXT, loja TEXT, sold INTEGER DEFAULT 0
)
""")
print("Tabela 'logins' criada.")

# Tabela vouchers
cursor.execute("""
CREATE TABLE IF NOT EXISTS vouchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, user_id INTEGER, amount REAL,
    used INTEGER DEFAULT 0, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")
print("Tabela 'vouchers' criada.")

# Tabela orders
cursor.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, login_id INTEGER, status TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id), FOREIGN KEY (login_id) REFERENCES logins (id)
)
""")
print("Tabela 'orders' criada.")

# --- NOVA TABELA 'payments' ---
cursor.execute("""
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    mp_payment_id TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
""")
print("Tabela 'payments' criada.")

# Inserir utilizador admin
try:
    admin_pass_hash = generate_password_hash("admin123")
    cursor.execute(
        "INSERT INTO users (name, email, password, is_admin) VALUES (?, ?, ?, 1)",
        ('Administrador', 'admin@mafu171.com', admin_pass_hash)
    )
    print("Utilizador 'admin@mafu171.com' com senha 'admin123' criado.")
except sqlite3.IntegrityError:
    print("Utilizador administrador 'admin@mafu171.com' já existe.")

conn.commit()
conn.close()
print(f"\nBase de dados '{DB_FILE}' pronta para ser utilizada!")