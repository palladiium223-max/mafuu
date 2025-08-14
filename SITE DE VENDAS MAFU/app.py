import sqlite3
import os
import json
import mercadopago
from flask import Flask, render_template, request, redirect, url_for, session, flash, g, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps

# --- Configuração da Aplicação ---
app = Flask(__name__)
# IMPORTANTE: Para produção, defina uma chave secreta fixa e segura.
app.secret_key = os.urandom(24) 
app.config['DATABASE'] = 'database.db'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['ALLOWED_EXTENSIONS'] = {'txt', 'json'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# --- CONFIGURAÇÃO MERCADO PAGO ---
# O seu Access Token foi inserido aqui.
MERCADO_PAGO_ACCESS_TOKEN = "APP_USR-2482003605786905-081314-6882afb7bbf904292e387237d3182baf-1105834794"
sdk = mercadopago.SDK(MERCADO_PAGO_ACCESS_TOKEN)

# A URL do seu site foi configurada aqui para receber as notificações de pagamento.
WEBHOOK_BASE_URL = "https://darkgrey-mantis-527832.hostingersite.com"

# --- Lista de Lojas ---
lojas_disponiveis = [
    "casas bahia", "magazine luiza", "pague menos", "oboticario", "carrefour",
    "colombo", "efácil", "email sortido", "pichau", "swift", "renner", "kabum",
    "qualidoc", "riachuelo", "drogasil", "drogaraia", "farmacia app",
    "drogaria sao paulo", "beleza na web", "extra", "ponto frio", "ifood"
]

# --- Funções de Base de Dados ---
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

# --- Decoradores de Autenticação ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        db = get_db()
        g.user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
        if g.user is None:
            session.clear()
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not g.user or not g.user['is_admin']:
            flash("Acesso negado. Apenas administradores.", "error")
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

# --- Filtro para Formatação de Moeda ---
@app.template_filter('currency')
def format_currency(value):
    if value is None: return "R$ 0,00"
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

# --- Rotas de Autenticação ---
@app.route('/')
def index():
    return redirect(url_for('login')) if 'user_id' not in session else redirect(url_for('home'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email, password = request.form['email'], request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            flash(f"Bem-vindo(a) de volta, {user['name']}", "success")
            return redirect(url_for('home'))
        else:
            flash("Credenciais inválidas.", "error")
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name, email, password = request.form['name'], request.form['email'], request.form['password']
        if not all([name, email, password]):
            flash("Todos os campos são obrigatórios.", "error")
            return redirect(url_for('register'))
        
        db = get_db()
        try:
            hashed_password = generate_password_hash(password)
            db.execute('INSERT INTO users (name, email, password) VALUES (?, ?, ?)', (name, email, hashed_password))
            db.commit()
            flash("Conta criada com sucesso! Faça o login.", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Este e-mail já está em uso.", "error")
            return redirect(url_for('register'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- Rotas Principais ---
@app.route('/home')
@login_required
def home():
    filter_loja = request.args.get('loja', '').lower()
    filter_estado = request.args.get('estado', '').upper()
    filter_cidade = request.args.get('cidade', '').lower()
    db = get_db()
    query = "SELECT * FROM logins WHERE sold=0"
    params = []
    if filter_loja:
        query += " AND loja = ?"
        params.append(filter_loja)
    if filter_estado:
        query += " AND state = ?"
        params.append(filter_estado)
    if filter_cidade:
        query += " AND city = ?"
        params.append(filter_cidade)
    query += " ORDER BY id DESC LIMIT 100"
    logins = db.execute(query, params).fetchall()
    return render_template('home.html', 
                           logins=logins, 
                           lojas_disponiveis=lojas_disponiveis, 
                           filters={'loja': filter_loja, 'estado': filter_estado, 'cidade': filter_cidade})

@app.route('/buy-login', methods=['POST'])
@login_required
def buy_login():
    login_id = request.form.get('id', type=int)
    db = get_db()
    login = db.execute("SELECT * FROM logins WHERE id = ? AND sold = 0", (login_id,)).fetchone()
    if not login:
        flash("Login indisponível ou já foi comprado.", "error")
        return redirect(url_for('home'))

    preco = 10.00
    if 'ifood' in login['loja']: preco = 5.00
    elif 'email sortido' in login['loja']: preco = 3.00

    if g.user['wallet'] < preco:
        flash("Saldo insuficiente. Por favor, recarregue sua wallet.", "error")
        return redirect(url_for('wallet'))

    try:
        db.execute("UPDATE users SET wallet = wallet - ? WHERE id = ?", (preco, g.user['id']))
        db.execute("UPDATE logins SET sold = 1 WHERE id = ?", (login_id,))
        db.execute("INSERT INTO orders (user_id, login_id, status) VALUES (?, ?, 'pago')", (g.user['id'], login_id))
        db.commit()
        flash("Compra efetuada com sucesso!", "success")
        return redirect(url_for('my_orders'))
    except sqlite3.Error as e:
        db.rollback()
        flash(f"Erro ao finalizar compra: {e}", "error")
        return redirect(url_for('home'))

@app.route('/my-orders')
@login_required
def my_orders():
    db = get_db()
    orders_query = """
    SELECT o.id, o.created_at, l.loja as login_loja, l.email as login_email, l.senha as login_senha, 
           l.cpf as login_cpf, l.name as login_name, l.city as login_city, 
           l.state as login_state, l.zip_code as login_zip 
    FROM orders o 
    JOIN logins l ON o.login_id = l.id 
    WHERE o.user_id = ? 
    ORDER BY o.created_at DESC
    """
    orders = db.execute(orders_query, (g.user['id'],)).fetchall()
    return render_template('my_orders.html', orders=orders)

# --- Rotas de Pagamento e Wallet ---
@app.route('/wallet')
@login_required
def wallet():
    return render_template('wallet.html')

@app.route('/create-payment', methods=['POST'])
@login_required
def create_payment():
    try:
        amount = float(request.form.get('amount'))
        if amount <= 0: raise ValueError("Valor deve ser positivo")
    except (ValueError, TypeError):
        flash("Valor inválido.", "error")
        return redirect(url_for('wallet'))

    payment_data = {
        "transaction_amount": round(amount, 2),
        "description": f"Recarga de saldo para {g.user['email']}",
        "payment_method_id": "pix",
        "payer": { "email": g.user['email'], "first_name": g.user['name'].split(' ')[0] },
        "notification_url": f"{WEBHOOK_BASE_URL}/webhook-mercado-pago"
    }

    try:
        payment_response = sdk.payment().create(payment_data)
        payment = payment_response["response"]
        
        db = get_db()
        db.execute("INSERT INTO payments (user_id, mp_payment_id, amount) VALUES (?, ?, ?)", (g.user['id'], payment['id'], amount))
        db.commit()

        return render_template('show_pix.html',
            qr_code_base64=payment['point_of_interaction']['transaction_data']['qr_code_base64'],
            qr_code=payment['point_of_interaction']['transaction_data']['qr_code'])
    except Exception as e:
        flash(f"Erro ao criar pagamento PIX: {str(e)}", "error")
        return redirect(url_for('wallet'))

@app.route('/webhook-mercado-pago', methods=['POST'])
def webhook_mercado_pago():
    data = request.json
    if data and data.get("type") == "payment":
        payment_id = data["data"]["id"]
        try:
            payment_info = sdk.payment().get(payment_id)["response"]
            if payment_info['status'] == 'approved':
                db = get_db()
                pending_payment = db.execute("SELECT * FROM payments WHERE mp_payment_id = ? AND status = 'PENDING'", (payment_id,)).fetchone()
                if pending_payment:
                    user_id, amount = pending_payment['user_id'], pending_payment['amount']
                    db.execute("UPDATE users SET wallet = wallet + ? WHERE id = ?", (amount, user_id))
                    db.execute("UPDATE payments SET status = 'COMPLETED' WHERE id = ?", (pending_payment['id'],))
                    db.commit()
        except Exception as e:
            print(f"Erro ao processar webhook: {e}")
            return jsonify({"status": "error"}), 500
    return jsonify({"status": "ok"}), 200

# --- Rotas de ADMIN ---
@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html', lojas=lojas_disponiveis)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

@app.route('/admin/upload-logins', methods=['POST'])
@login_required
@admin_required
def admin_upload_logins():
    loja = request.form.get('loja', '').lower()
    file = request.files.get('file')
    if not file or not loja or file.filename == '':
        flash("Ficheiro ou loja não selecionada.", "error")
        return redirect(url_for('admin_dashboard'))

    if allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        count = 0
        db = get_db()
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                for line in f:
                    if d := json.loads(line.strip()):
                        db.execute("INSERT INTO logins (email, senha, cpf, name, city, state, zip_code, loja) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                   (d.get('email'), d.get('senha'), d.get('cpf'), d.get('name'), d.get('city'), d.get('state'), d.get('zip_code'), loja))
                        count += 1
            db.commit()
            flash(f"Upload concluído: {count} logins adicionados.", "success")
        except Exception as e:
            db.rollback()
            flash(f"Erro no upload: {e}", "error")
        finally:
            os.remove(filepath)
    return redirect(url_for('admin_dashboard'))

# ... (outras rotas de admin) ...
@app.route('/admin/clear-by-loja', methods=['POST'])
@login_required
@admin_required
def admin_clear_by_loja():
    loja = request.form.get('loja', '').lower()
    db = get_db()
    db.execute("DELETE FROM logins WHERE loja = ?", (loja,))
    db.commit()
    flash(f"Logins da loja {loja.upper()} apagados.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/clear-all', methods=['POST'])
@login_required
@admin_required
def admin_clear_all():
    db = get_db()
    db.execute("DELETE FROM logins")
    db.commit()
    flash("TODOS os logins foram apagados.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/generate-voucher', methods=['POST'])
@login_required
@admin_required
def admin_generate_voucher():
    code = request.form.get('code', '').upper().strip()
    amount = request.form.get('amount', type=float)
    if not code or not amount or amount <= 0:
        flash("Código e valor são obrigatórios.", "error")
        return redirect(url_for('admin_dashboard'))
    
    db = get_db()
    try:
        db.execute("INSERT INTO vouchers (code, amount) VALUES (?, ?)", (code, amount))
        db.commit()
        flash("Voucher criado com sucesso!", "success")
    except sqlite3.IntegrityError:
        flash(f"O código '{code}' já existe.", "error")
    return redirect(url_for('admin_dashboard'))

# --- Ponto de entrada para WSGI (Hostinger) ---
# O Phusion Passenger (usado pela Hostinger) procurará por um objeto chamado 'application'.
application = app