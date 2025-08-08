from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, current_user, login_required
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from sqlalchemy import or_

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///bookstore.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Модели базы данных
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    rentals = db.relationship('Rental', backref='user', lazy=True)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    purchase_price = db.Column(db.Float)  # Цена для покупки
    can_rent = db.Column(db.Boolean, default=True)
    can_purchase = db.Column(db.Boolean, default=False)
    is_available = db.Column(db.Boolean, default=True)
    rentals = db.relationship('Rental', backref='book', lazy=True)

class Rental(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    start_date = db.Column(db.DateTime, default=datetime.utcnow)
    end_date = db.Column(db.DateTime)
    return_date = db.Column(db.DateTime)
    rental_type = db.Column(db.String(20))  # 2_weeks, 1_month, 3_months, purchase
    is_returned = db.Column(db.Boolean, default=False)

# Инициализация базы данных
with app.app_context():
    db.create_all()
    # Создаем тестового админа если его нет
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            email='admin@example.com',
            password=generate_password_hash('admin123'),
            is_admin=True
        )
        db.session.add(admin)
        # Добавляем тестовые книги
        if Book.query.count() == 0:
            books = [
                Book(title='Война и мир', author='Лев Толстой', category='Классика', year=1869,
                     price=50, purchase_price=500, can_rent=True, can_purchase=True),
                Book(title='Преступление и наказание', author='Фёдор Достоевский', category='Классика',
                     year=1866, price=40, purchase_price=450, can_rent=True, can_purchase=True),
                Book(title='1984', author='Джордж Оруэлл', category='Антиутопия', year=1949,
                     price=60, purchase_price=600, can_rent=True, can_purchase=False),
                Book(title='Мастер и Маргарита', author='Михаил Булгаков', category='Роман',
                     year=1967, price=55, purchase_price=550, can_rent=True, can_purchase=True)
            ]
            db.session.add_all(books)
        db.session.commit()

# Контекстные процессоры для фильтров
@app.context_processor
def inject_categories():
    categories = db.session.query(Book.category).distinct().all()
    return dict(categories=[c[0] for c in categories if c[0]])

@app.context_processor
def inject_authors():
    authors = db.session.query(Book.author).distinct().all()
    return dict(authors=[a[0] for a in authors if a[0]])

@app.context_processor
def inject_years():
    years = db.session.query(Book.year).distinct().order_by(Book.year.desc()).all()
    return dict(years=[y[0] for y in years if y[0]])

# Система аутентификации
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Маршруты
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))

    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        if User.query.filter(or_(User.username == username, User.email == email)).first():
            flash('Пользователь с таким именем или email уже существует', 'error')
            return redirect(url_for('register'))

        new_user = User(
            username=username,
            email=email,
            password=generate_password_hash(password),
            is_admin=False
        )

        db.session.add(new_user)
        db.session.commit()

        flash('Регистрация прошла успешно. Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))

    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password, request.form['password']):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('home'))
        flash('Неверные учетные данные', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route('/books')
def book_list():
    search = request.args.get('search')
    category = request.args.get('category')
    author = request.args.get('author')
    year = request.args.get('year')

    query = Book.query

    if search:
        query = query.filter(or_(
            Book.title.ilike(f'%{search}%'),
            Book.author.ilike(f'%{search}%')
        ))
    if category:
        query = query.filter_by(category=category)
    if author:
        query = query.filter_by(author=author)
    if year:
        query = query.filter_by(year=year)

    books = query.order_by(Book.title).all()
    return render_template('books.html', books=books)

@app.route('/rent/<int:book_id>', methods=['POST'])
@login_required
def rent_book(book_id):
    book = Book.query.get_or_404(book_id)
    if not book.is_available:
        flash('Книга уже арендована или продана', 'error')
        return redirect(url_for('book_list'))

    action_type = request.form.get('action_type')

    if action_type == 'rent':
        rental_type = request.form.get('rental_type')
        if rental_type not in ['2_weeks', '1_month', '3_months']:
            flash('Неверный тип аренды', 'error')
            return redirect(url_for('book_list'))

        if not book.can_rent:
            flash('Эта книга не доступна для аренды', 'error')
            return redirect(url_for('book_list'))

        # Вычисляем дату возврата
        if rental_type == '2_weeks':
            end_date = datetime.utcnow() + timedelta(weeks=2)
        elif rental_type == '1_month':
            end_date = datetime.utcnow() + timedelta(days=30)
        else:
            end_date = datetime.utcnow() + timedelta(days=90)

        # Создаем запись об аренде
        rental = Rental(
            user_id=current_user.id,
            book_id=book.id,
            end_date=end_date,
            rental_type=rental_type
        )

        # Обновляем статус книги
        book.is_available = False

        db.session.add(rental)
        db.session.commit()

        flash(f'Книга "{book.title}" успешно арендована до {end_date.strftime("%d.%m.%Y")}', 'success')

    elif action_type == 'purchase':
        if not book.can_purchase:
            flash('Эта книга не доступна для покупки', 'error')
            return redirect(url_for('book_list'))

        # Создаем запись о покупке
        rental = Rental(
            user_id=current_user.id,
            book_id=book.id,
            end_date=datetime.utcnow(),
            rental_type='purchase'
        )

        # Обновляем статус книги
        book.is_available = False

        db.session.add(rental)
        db.session.commit()

        flash(f'Книга "{book.title}" успешно куплена!', 'success')

    else:
        flash('Неверный тип действия', 'error')

    return redirect(url_for('book_list'))

@app.route('/profile')
@login_required
def profile():
    rentals = Rental.query.filter_by(user_id=current_user.id).order_by(Rental.start_date.desc()).all()
    return render_template('profile.html', rentals=rentals)

@app.route('/return_book/<int:rental_id>', methods=['POST'])
@login_required
def return_book(rental_id):
    rental = Rental.query.get_or_404(rental_id)
    if rental.user_id != current_user.id and not current_user.is_admin:
        flash('У вас нет прав для этого действия', 'error')
        return redirect(url_for('home'))

    if rental.is_returned:
        flash('Эта книга уже возвращена', 'error')
        return redirect(url_for('profile' if not current_user.is_admin else 'admin_panel'))

    book = Book.query.get(rental.book_id)
    book.is_available = True
    rental.is_returned = True
    rental.return_date = datetime.utcnow()

    db.session.commit()

    flash(f'Книга "{book.title}" успешно возвращена', 'success')
    return redirect(url_for('profile' if not current_user.is_admin else 'admin_panel'))

# Админ-панель
@app.route('/admin')
@login_required
def admin_panel():
    if not current_user.is_admin:
        flash('Доступ запрещен', 'error')
        return redirect(url_for('home'))

    books = Book.query.order_by(Book.title).all()
    rentals = Rental.query.order_by(Rental.end_date).all()
    users = User.query.all()
    return render_template('admin.html',
                           books=books,
                           rentals=rentals,
                           users=users,
                           datetime=datetime)  # Добавляем datetime в контекст
@app.route('/admin/add_book', methods=['GET', 'POST'])
@login_required
def add_book():
    if not current_user.is_admin:
        flash('Доступ запрещен', 'error')
        return redirect(url_for('home'))

    if request.method == 'POST':
        try:
            book = Book(
                title=request.form['title'],
                author=request.form['author'],
                category=request.form['category'],
                year=int(request.form['year']),
                price=float(request.form['price']),
                purchase_price=float(request.form.get('purchase_price', 0)),
                can_rent='can_rent' in request.form,
                can_purchase='can_purchase' in request.form,
                is_available='is_available' in request.form
            )
            db.session.add(book)
            db.session.commit()
            flash('Книга успешно добавлена', 'success')
            return redirect(url_for('admin_panel'))
        except ValueError:
            flash('Ошибка в данных. Проверьте правильность ввода', 'error')

    return render_template('add_book.html')

@app.route('/admin/update_book/<int:book_id>', methods=['GET', 'POST'])
@login_required
def update_book(book_id):
    if not current_user.is_admin:
        flash('Доступ запрещен', 'error')
        return redirect(url_for('home'))

    book = Book.query.get_or_404(book_id)

    if request.method == 'POST':
        try:
            book.title = request.form['title']
            book.author = request.form['author']
            book.category = request.form['category']
            book.year = int(request.form['year'])
            book.price = float(request.form['price'])
            book.purchase_price = float(request.form.get('purchase_price', 0))
            book.can_rent = 'can_rent' in request.form
            book.can_purchase = 'can_purchase' in request.form
            book.is_available = 'is_available' in request.form
            db.session.commit()
            flash('Книга успешно обновлена', 'success')
            return redirect(url_for('admin_panel'))
        except ValueError:
            flash('Ошибка в данных. Проверьте правильность ввода', 'error')

    return render_template('update_book.html', book=book)

@app.route('/admin/delete_book/<int:book_id>', methods=['POST'])
@login_required
def delete_book(book_id):
    if not current_user.is_admin:
        flash('Доступ запрещен', 'error')
        return redirect(url_for('home'))

    book = Book.query.get_or_404(book_id)
    db.session.delete(book)
    db.session.commit()
    flash('Книга успешно удалена', 'success')
    return redirect(url_for('admin_panel'))

if __name__ == '__main__':
    app.run(debug=True)