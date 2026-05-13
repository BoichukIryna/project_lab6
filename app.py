from flask import Flask, render_template, request, redirect, url_for, make_response, session
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf import FlaskForm
from wtforms import StringField, IntegerField, DecimalField, DateField, SelectField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional
from datetime import datetime, date
import json

# ========== КОНФІГУРАЦІЯ ==========
app = Flask(__name__)
app.config['SECRET_KEY'] = 'super-secret-key-2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///insurance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
migrate = Migrate(app, db)


# ========== МОДЕЛІ ==========

# 1. ОДИН-ДО-БАГАТЬОХ (Client → Contract)
class Client(db.Model):
    __tablename__ = 'clients'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    birth_date = db.Column(db.Date, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    role = db.Column(db.String(20), default='client')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    contracts = db.relationship('Contract', backref='client', lazy=True, cascade='all, delete-orphan')
    passport = db.relationship('Passport', backref='client', uselist=False, cascade='all, delete-orphan')


# 2. ОДИН-ДО-ОДНОГО (Client → Passport)
class Passport(db.Model):
    __tablename__ = 'passports'

    id = db.Column(db.Integer, primary_key=True)
    series = db.Column(db.String(2), nullable=False)
    number = db.Column(db.String(6), nullable=False)
    issued_by = db.Column(db.String(200), nullable=False)
    issued_date = db.Column(db.Date, nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), unique=True, nullable=False)


# 3. ОДИН-ДО-БАГАТЬОХ (Contract)
class Contract(db.Model):
    __tablename__ = 'contracts'

    CONTRACT_TYPES = [
        ('Страхування життя'),
        ('Страхування здоров\'я'),
        ('Страхування від нещасних випадків')
    ]

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), nullable=False)
    contract_type = db.Column(db.String(20), nullable=False)
    sum_insured = db.Column(db.Float, nullable=False)
    monthly_premium = db.Column(db.Float, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # БАГАТО-ДО-БАГАТЬОХ через проміжну таблицю
    products = db.relationship('InsuranceProduct', secondary='contract_products', backref='contracts')


# 4. БАГАТО-ДО-БАГАТЬОХ (Contract ↔ InsuranceProduct)
class InsuranceProduct(db.Model):
    __tablename__ = 'insurance_products'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    base_price = db.Column(db.Float, nullable=False)
    risk_level = db.Column(db.String(20), default='medium')


# 5. ПРОМІЖНА ТАБЛИЦЯ ДЛЯ БАГАТО-ДО-БАГАТЬОХ
contract_products = db.Table('contract_products',
                             db.Column('contract_id', db.Integer, db.ForeignKey('contracts.id'), primary_key=True),
                             db.Column('product_id', db.Integer, db.ForeignKey('insurance_products.id'),
                                       primary_key=True),
                             db.Column('added_at', db.DateTime, default=datetime.utcnow)
                             )


# ========== ФОРМИ ==========

class ClientForm(FlaskForm):
    name = StringField('ПІБ', validators=[DataRequired(), Length(min=2, max=100)])
    birth_date = DateField('Дата народження', validators=[DataRequired()], format='%Y-%m-%d')
    phone = StringField('Телефон', validators=[DataRequired(), Length(max=20)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    role = SelectField('Роль', choices=[('client', 'Клієнт'), ('admin', 'Адмін')], default='client')
    submit = SubmitField('Зберегти')


class PassportForm(FlaskForm):
    series = StringField('Серія (2 літери)', validators=[DataRequired(), Length(min=2, max=2)])
    number = StringField('Номер (6 цифр)', validators=[DataRequired(), Length(min=6, max=6)])
    issued_by = StringField('Ким виданий', validators=[DataRequired()])
    issued_date = DateField('Дата видачі', validators=[DataRequired()], format='%Y-%m-%d')
    submit = SubmitField('Зберегти')


class ContractForm(FlaskForm):
    client_id = SelectField('Клієнт', coerce=int, validators=[DataRequired()])
    contract_type = SelectField('Тип страхування', choices=Contract.CONTRACT_TYPES, validators=[DataRequired()])
    sum_insured = DecimalField('Сума страхування (грн)', validators=[DataRequired(), NumberRange(min=1000)], places=2)
    monthly_premium = DecimalField('Щомісячний платіж (грн)', validators=[DataRequired(), NumberRange(min=50)],
                                   places=2)
    start_date = DateField('Дата початку', validators=[DataRequired()], format='%Y-%m-%d')
    end_date = DateField('Дата закінчення', validators=[DataRequired()], format='%Y-%m-%d')
    is_active = SelectField('Статус', choices=[('True', 'Активний'), ('False', 'Неактивний')], default='True')
    products = SelectField('Додаткові продукти', coerce=int, choices=[], validators=[Optional()])
    submit = SubmitField('Зберегти')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.client_id.choices = [(c.id, c.name) for c in Client.query.order_by('name').all()]
        self.products.choices = [(0, '-- Без додаткових --')] + [(p.id, f"{p.name} (+{p.base_price} грн)") for p in
                                                                 InsuranceProduct.query.all()]

class InsuranceProductForm(FlaskForm):
    name = StringField('Назва продукту', validators=[DataRequired(), Length(max=100)])
    description = TextAreaField('Опис', validators=[Optional()])
    base_price = DecimalField('Базова ціна (грн)', validators=[DataRequired(), NumberRange(min=0)], places=2)
    risk_level = SelectField('Рівень ризику', choices=[('low', 'Низький'), ('medium', 'Середній'), ('high', 'Високий')],
                             default='medium')
    submit = SubmitField('Зберегти')


# ========== ДОПОМІЖНІ ФУНКЦІЇ ==========
def is_admin(client_id):
    client = Client.query.get(client_id)
    return client and client.role == 'admin'


def get_last_viewed_contracts():
    last_viewed = request.cookies.get('last_viewed_contracts')
    if last_viewed:
        try:
            ids = json.loads(last_viewed)
            return Contract.query.filter(Contract.id.in_(ids)).limit(5).all()
        except:
            return []
    return []


# ========== ГОЛОВНІ СТОРІНКИ ==========
@app.route('/')
def index():
    previous_page = session.get('last_page', 'жодної')
    session['last_page'] = request.path

    products = [
        {'name': 'Базове страхування', 'price': 500},
        {'name': 'Преміум страхування', 'price': 1000},
        {'name': 'Сімейний поліс', 'price': 1500}
    ]
    return render_template('index.html',
                           products=products,
                           last_viewed=get_last_viewed_contracts(),
                           previous_page=previous_page)

@app.route('/about/')
def about():
    session['last_page'] = request.path
    return render_template('about.html')


@app.route('/contacts/')
def contacts():
    session['last_page'] = request.path
    return render_template('contacts.html')


@app.route('/calculate/<int:age>/')
def calculate(age):
    session['last_page'] = request.path
    cost = 200 + age * 10
    return render_template('calculate.html', age=age, cost=cost)


# ========== CRUD ДЛЯ КЛІЄНТІВ ==========
@app.route('/clients/')
def client_list():
    session['last_page'] = request.path

    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    clients = Client.query.all()
    return render_template('clients/list.html', clients=clients)


@app.route('/clients/create/', methods=['GET', 'POST'])
def client_create():
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    form = ClientForm()
    if form.validate_on_submit():
        client = Client(
            name=form.name.data,
            birth_date=form.birth_date.data,
            phone=form.phone.data,
            email=form.email.data,
            role=form.role.data
        )
        db.session.add(client)
        db.session.commit()
        return redirect(url_for('client_list'))
    return render_template('clients/form.html', form=form, title='Додати клієнта')


@app.route('/clients/edit/<int:id>/', methods=['GET', 'POST'])
def client_edit(id):
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    client = Client.query.get_or_404(id)
    form = ClientForm(obj=client)
    if form.validate_on_submit():
        client.name = form.name.data
        client.birth_date = form.birth_date.data
        client.phone = form.phone.data
        client.email = form.email.data
        client.role = form.role.data
        db.session.commit()
        return redirect(url_for('client_list'))
    return render_template('clients/form.html', form=form, title='Редагувати клієнта')


@app.route('/clients/delete/<int:id>/')
def client_delete(id):
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    client = Client.query.get_or_404(id)
    db.session.delete(client)
    db.session.commit()
    return redirect(url_for('client_list'))


# ========== CRUD ДЛЯ ПАСПОРТІВ (ОДИН-ДО-ОДНОГО) ==========
@app.route('/passport/<int:client_id>/', methods=['GET', 'POST'])
def passport_edit(client_id):
    if not is_admin(1) and client_id != 1:
        return render_template('access_denied.html', message='Тільки для адміністратора або власника')

    client = Client.query.get_or_404(client_id)
    passport = Passport.query.filter_by(client_id=client_id).first()
    form = PassportForm(obj=passport)

    if form.validate_on_submit():
        if passport:
            passport.series = form.series.data
            passport.number = form.number.data
            passport.issued_by = form.issued_by.data
            passport.issued_date = form.issued_date.data
        else:
            passport = Passport(
                client_id=client_id,
                series=form.series.data,
                number=form.number.data,
                issued_by=form.issued_by.data,
                issued_date=form.issued_date.data
            )
            db.session.add(passport)
        db.session.commit()
        return redirect(url_for('client_list') if is_admin(1) else url_for('index'))

    return render_template('passports/form.html', form=form, client=client)


# ========== CRUD ДЛЯ ДОГОВОРІВ ==========
@app.route('/contracts/<int:client_id>/')
def contract_list(client_id):
    current_client = Client.query.get_or_404(client_id)
    session['last_page'] = request.path

    if current_client.role == 'admin':
        contracts = Contract.query.all()
    else:
        contracts = Contract.query.filter_by(client_id=client_id).all()

    response = make_response(render_template('contracts/list.html', contracts=contracts, current_client=current_client))
    contract_ids = [c.id for c in contracts[:5]]
    response.set_cookie('last_viewed_contracts', json.dumps(contract_ids), max_age=3600)

    return response


@app.route('/contracts/create/<int:client_id>/', methods=['GET', 'POST'])
def contract_create(client_id):
    current_client = Client.query.get_or_404(client_id)
    form = ContractForm()

    if form.validate_on_submit():
        contract = Contract(
            client_id=form.client_id.data if current_client.role == 'admin' else client_id,
            contract_type=form.contract_type.data,
            sum_insured=float(form.sum_insured.data),
            monthly_premium=float(form.monthly_premium.data),
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            is_active=form.is_active.data == 'True'
        )
        db.session.add(contract)
        db.session.commit()

        # Додаємо вибрані продукти (багато-до-багатьох)
        if form.products.data and form.products.data != 0:
            product = InsuranceProduct.query.get(form.products.data)
            if product:
                contract.products.append(product)
                db.session.commit()

        return redirect(
            url_for('contract_list', client_id=form.client_id.data if current_client.role == 'admin' else client_id))

    if current_client.role != 'admin':
        form.client_id.data = client_id
        form.client_id.render_kw = {'disabled': True}

    return render_template('contracts/form.html', form=form, current_client=current_client)


@app.route('/contracts/edit/<int:id>/<int:client_id>/', methods=['GET', 'POST'])
def contract_edit(id, client_id):
    current_client = Client.query.get_or_404(client_id)
    contract = Contract.query.get_or_404(id)

    if current_client.role != 'admin' and contract.client_id != client_id:
        return render_template('access_denied.html', message='Ви можете редагувати тільки свої договори')

    form = ContractForm(obj=contract)

    # Для редагування: показуємо поточні продукти
    if request.method == 'GET' and contract.products:
        form.products.data = contract.products[0].id if contract.products else 0

    if form.validate_on_submit():
        if current_client.role == 'admin':
            contract.client_id = form.client_id.data

        contract.contract_type = form.contract_type.data
        contract.sum_insured = float(form.sum_insured.data)
        contract.monthly_premium = float(form.monthly_premium.data)
        contract.start_date = form.start_date.data
        contract.end_date = form.end_date.data
        contract.is_active = form.is_active.data == 'True'

        # Оновлюємо продукти
        contract.products.clear()
        if form.products.data and form.products.data != 0:
            product = InsuranceProduct.query.get(form.products.data)
            if product:
                contract.products.append(product)

        db.session.commit()
        return redirect(url_for('contract_list', client_id=contract.client_id))

    if current_client.role != 'admin':
        form.client_id.render_kw = {'disabled': True}

    return render_template('contracts/form.html', form=form, current_client=current_client)
@app.route('/contracts/delete/<int:id>/<int:client_id>/')
def contract_delete(id, client_id):
    current_client = Client.query.get_or_404(client_id)
    contract = Contract.query.get_or_404(id)

    if not is_admin(client_id) and contract.client_id != client_id:
        return render_template('access_denied.html', message='Ви можете видаляти тільки свої договори')

    db.session.delete(contract)
    db.session.commit()
    return redirect(url_for('contract_list', client_id=client_id))


# ========== CRUD ДЛЯ ПРОДУКТІВ (БАГАТО-ДО-БАГАТЬОХ) ==========
@app.route('/products/')
def product_list():
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    products = InsuranceProduct.query.all()
    return render_template('products/list.html', products=products)


@app.route('/products/create/', methods=['GET', 'POST'])
def product_create():
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    form = InsuranceProductForm()
    if form.validate_on_submit():
        product = InsuranceProduct(
            name=form.name.data,
            description=form.description.data,
            base_price=float(form.base_price.data),
            risk_level=form.risk_level.data
        )
        db.session.add(product)
        db.session.commit()
        return redirect(url_for('product_list'))
    return render_template('products/form.html', form=form, title='Додати продукт')


@app.route('/products/edit/<int:id>/', methods=['GET', 'POST'])
def product_edit(id):
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    product = InsuranceProduct.query.get_or_404(id)
    form = InsuranceProductForm(obj=product)
    if form.validate_on_submit():
        product.name = form.name.data
        product.description = form.description.data
        product.base_price = float(form.base_price.data)
        product.risk_level = form.risk_level.data
        db.session.commit()
        return redirect(url_for('product_list'))
    return render_template('products/form.html', form=form, title='Редагувати продукт')


@app.route('/products/delete/<int:id>/')
def product_delete(id):
    if not is_admin(1):
        return render_template('access_denied.html', message='Тільки для адміністратора')
    product = InsuranceProduct.query.get_or_404(id)
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for('product_list'))


# ========== РУЧНА МІГРАЦІЯ (ДЛЯ БАЗОВОГО РІВНЯ) ==========
@app.route('/migrate/manual/')
def manual_migrate():
    if not is_admin(1):
        return 'Доступ заборонено'

    import sqlite3
    conn = sqlite3.connect('instance/insurance.db')
    cursor = conn.cursor()

    try:
        cursor.execute("ALTER TABLE clients ADD COLUMN updated_at DATETIME")
        conn.commit()
        result = '✅ Ручна міграція: колонка "updated_at" додана до таблиці clients'
    except sqlite3.OperationalError as e:
        if 'duplicate column name' in str(e):
            result = 'ℹ️ Колонка "updated_at" вже існує'
        else:
            result = f'❌ Помилка: {e}'
    finally:
        conn.close()

    return result


# ========== ДОДАВАННЯ ТЕСТОВИХ ДАНИХ ==========
def init_db():
    with app.app_context():
        if Client.query.count() == 0:
            admin = Client(id=1, name='Адмін', birth_date=date(1990, 1, 1), phone='1234567890', email='admin@test.com',
                           role='admin')
            client2 = Client(id=2, name='Володя', birth_date=date(1995, 5, 5), phone='1234567891', email='vol@test.com',
                             role='client')
            client3 = Client(id=3, name='Олесь', birth_date=date(2000, 10, 10), phone='1234567892',
                             email='oles@test.com', role='client')
            db.session.add_all([admin, client2, client3])
            db.session.commit()
            print('✅ Тестові клієнти додані')

        if InsuranceProduct.query.count() == 0:
            products = [
                InsuranceProduct(name='Розширене покриття', description='Додаткове покриття операцій', base_price=200,
                                 risk_level='medium'),
                InsuranceProduct(name='Страхування від COVID-19', description='Захист від коронавірусу', base_price=150,
                                 risk_level='high'),
                InsuranceProduct(name='Допомога при травмах', description='Виплати при переломах', base_price=100,
                                 risk_level='low'),
            ]
            db.session.add_all(products)
            db.session.commit()
            print('✅ Тестові продукти додані')


# ========== ЗАПУСК ==========
if __name__ == '__main__':
    init_db()
    app.run(debug=True)