import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, make_response
from config import Config
from models import db, User, RentTransaction, Expense
from forms import RentForm, ExpenseForm, UserForm
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func
from functools import wraps
import pandas as pd
import io
from num2words import num2words

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

def admin_or_editor_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or (current_user.role != 'admin' and current_user.role != 'editor'):
            flash('You do not have permission to access this page.')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

def admin_only_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('You do not have permission to access this page.')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def generate_invoice_no():
    today = datetime.date.today()
    today_str = today.strftime('%Y%m%d')
    last_invoice = RentTransaction.query.filter(RentTransaction.invoice_no.like(f'CBRC-{today_str}-%')).order_by(RentTransaction.invoice_no.desc()).first()
    if last_invoice:
        last_serial = int(last_invoice.invoice_no.split('-')[-1])
        new_serial = last_serial + 1
    else:
        new_serial = 1
    return f'CBRC-{today_str}-{new_serial:04d}'

@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('home.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route('/dashboard')
@login_required
def dashboard():
    today = datetime.date.today()
    start_of_week = today - datetime.timedelta(days=today.weekday())
    start_of_month = today.replace(day=1)

    # Rent totals
    total_rent_today = db.session.query(func.sum(RentTransaction.total_pay)).filter(RentTransaction.date == today, RentTransaction.is_deleted == False).scalar() or 0
    total_rent_week = db.session.query(func.sum(RentTransaction.total_pay)).filter(RentTransaction.date >= start_of_week, RentTransaction.is_deleted == False).scalar() or 0
    total_rent_month = db.session.query(func.sum(RentTransaction.total_pay)).filter(RentTransaction.date >= start_of_month, RentTransaction.is_deleted == False).scalar() or 0
    total_rent_all_time = db.session.query(func.sum(RentTransaction.total_pay)).filter(RentTransaction.is_deleted == False).scalar() or 0

    # Expense totals
    total_expense_today = db.session.query(func.sum(Expense.amount)).filter(Expense.date == today, Expense.is_deleted == False).scalar() or 0
    total_expense_week = db.session.query(func.sum(Expense.amount)).filter(Expense.date >= start_of_week, Expense.is_deleted == False).scalar() or 0
    total_expense_month = db.session.query(func.sum(Expense.amount)).filter(Expense.date >= start_of_month, Expense.is_deleted == False).scalar() or 0
    total_expense_all_time = db.session.query(func.sum(Expense.amount)).filter(Expense.is_deleted == False).scalar() or 0

    return render_template('dashboard.html', 
                           total_rent_today=total_rent_today, 
                           total_rent_week=total_rent_week, 
                           total_rent_month=total_rent_month, 
                           total_rent_all_time=total_rent_all_time,
                           total_expense_today=total_expense_today,
                           total_expense_week=total_expense_week,
                           total_expense_month=total_expense_month,
                           total_expense_all_time=total_expense_all_time
                           )

@app.route('/rents')
@login_required
def list_rents():
    query = RentTransaction.query
    search_query = request.args.get('q')
    if search_query:
        query = query.filter(
            RentTransaction.invoice_no.contains(search_query) |
            RentTransaction.renter_name.contains(search_query) |
            RentTransaction.mobile.contains(search_query) |
            RentTransaction.rent_for.contains(search_query)
        )
    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(RentTransaction.date.desc()).paginate(page=page, per_page=10)
    return render_template('rents/list.html', pagination=pagination)

@app.route('/rents/new', methods=['GET', 'POST'])
@login_required
@admin_or_editor_required
def new_rent():
    form = RentForm()
    if form.validate_on_submit():
        new_rent = RentTransaction(
            invoice_no=generate_invoice_no(),
            date=form.date.data,
            rent_for=form.rent_for.data,
            renter_name=form.renter_name.data,
            mobile=form.mobile.data,
            rent_start_date=form.rent_start_date.data,
            rent_end_date=form.rent_end_date.data,
            payment_type=form.payment_type.data,
            amount=form.amount.data,
            discount=form.discount.data,
            total_pay=form.amount.data - form.discount.data,
            notes=form.notes.data,
            created_by=current_user.id
        )
        db.session.add(new_rent)
        db.session.commit()
        flash('Rent transaction created successfully')
        return redirect(url_for('list_rents'))
    return render_template('rents/form.html', form=form)

@app.route('/rents/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_or_editor_required
def edit_rent(id):
    rent = RentTransaction.query.get_or_404(id)
    form = RentForm(obj=rent)
    if form.validate_on_submit():
        rent.date = form.date.data
        rent.rent_for = form.rent_for.data
        rent.renter_name = form.renter_name.data
        rent.mobile = form.mobile.data
        rent.rent_start_date = form.rent_start_date.data
        rent.rent_end_date = form.rent_end_date.data
        rent.payment_type = form.payment_type.data
        rent.amount = form.amount.data
        rent.discount = form.discount.data
        rent.total_pay = form.amount.data - form.discount.data
        rent.notes = form.notes.data
        rent.is_edited = True
        rent.edited_at = datetime.datetime.utcnow()
        rent.edited_by = current_user.id
        db.session.commit()
        flash('Rent transaction updated successfully')
        return redirect(url_for('list_rents'))
    return render_template('rents/form.html', form=form, rent=rent)

@app.route('/rents/<int:id>/delete', methods=['POST'])
@login_required
@admin_or_editor_required
def delete_rent(id):
    rent = RentTransaction.query.get_or_404(id)
    rent.is_deleted = True
    rent.deleted_at = datetime.datetime.utcnow()
    rent.deleted_by = current_user.id
    db.session.commit()
    flash('Rent transaction deleted successfully')
    return redirect(url_for('list_rents'))

@app.route('/rents/<int:id>/restore', methods=['POST'])
@login_required
@admin_or_editor_required
def restore_rent(id):
    rent = RentTransaction.query.get_or_404(id)
    rent.is_deleted = False
    rent.deleted_at = None
    rent.deleted_by = None
    db.session.commit()
    flash('Rent transaction restored successfully')
    return redirect(url_for('list_rents'))

from num2words import num2words

@app.route('/rents/<int:id>/invoice')
@login_required
def invoice(id):
    rent = RentTransaction.query.get_or_404(id)
    amount_in_words = num2words(rent.total_pay, lang='en_IN').title() + ' Only'
    return render_template('rents/invoice_print.html', rent=rent, amount_in_words=amount_in_words)

@app.route('/expenses')
@login_required
def list_expenses():
    query = Expense.query
    search_query = request.args.get('q')
    if search_query:
        query = query.filter(
            Expense.title.contains(search_query) |
            Expense.category.contains(search_query)
        )
    page = request.args.get('page', 1, type=int)
    
    # Initialize pagination to None, though paginate() should always return an object
    pagination = None 
    try:
        pagination = query.order_by(Expense.date.desc()).paginate(page=page, per_page=10)
    except Exception as e:
        # Log the error or handle it appropriately
        print(f"Error during pagination for expenses: {e}")
        # Create a dummy pagination object to avoid UndefinedError in template
        from flask_sqlalchemy import Pagination
        pagination = Pagination(query, page, per_page=10, total=0, items=[])

    return render_template('expenses/list.html', pagination=pagination)

@app.route('/expenses/new', methods=['GET', 'POST'])
@login_required
@admin_or_editor_required
def new_expense():
    form = ExpenseForm()
    if form.validate_on_submit():
        new_expense = Expense(
            date=form.date.data,
            title=form.title.data,
            category=form.category.data,
            amount=form.amount.data,
            notes=form.notes.data,
            created_by=current_user.id
        )
        db.session.add(new_expense)
        db.session.commit()
        flash('Expense created successfully')
        return redirect(url_for('list_expenses'))
    return render_template('expenses/form.html', form=form)

@app.route('/expenses/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_or_editor_required
def edit_expense(id):
    expense = Expense.query.get_or_404(id)
    form = ExpenseForm(obj=expense)
    if form.validate_on_submit():
        expense.date = form.date.data
        expense.title = form.title.data
        expense.category = form.category.data
        expense.amount = form.amount.data
        expense.notes = form.notes.data
        db.session.commit()
        flash('Expense updated successfully')
        return redirect(url_for('list_expenses'))
    return render_template('expenses/form.html', form=form, expense=expense)



@app.route('/expenses/<int:id>/delete', methods=['POST'])
@login_required
@admin_or_editor_required
def delete_expense(id):
    expense = Expense.query.get_or_404(id)
    expense.is_deleted = True
    expense.deleted_at = datetime.datetime.utcnow()
    expense.deleted_by = current_user.id
    db.session.commit()
    flash('Expense deleted successfully')
    return redirect(url_for('list_expenses'))

@app.route('/expenses/<int:id>/restore', methods=['POST'])
@login_required
@admin_or_editor_required
def restore_expense(id):
    expense = Expense.query.get_or_404(id)
    expense.is_deleted = False
    expense.deleted_at = None
    expense.deleted_by = None
    db.session.commit()
    flash('Expense restored successfully')
    return redirect(url_for('list_expenses'))

@app.route('/expenses/<int:id>/invoice')
@login_required
def expense_invoice(id):
    expense = Expense.query.get_or_404(id)
    amount_in_words = num2words(expense.amount, lang='en_IN').title() + ' Only'
    return render_template('expenses/invoice_print.html', expense=expense, amount_in_words=amount_in_words)

@app.route('/reports', methods=['GET', 'POST'])
@login_required
def reports():
    page = request.args.get('page', 1, type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    report_type = request.args.get('report_type', 'rent')

    query = None
    total_amount = 0
    pagination = None

    if start_date and end_date:
        start_date_obj = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date_obj = datetime.datetime.strptime(end_date, '%Y-%m-%d').date()
        if report_type == 'rent':
            query = RentTransaction.query.filter(RentTransaction.date.between(start_date_obj, end_date_obj))
            total_amount = query.with_entities(func.sum(RentTransaction.amount)).scalar() or 0
        else:
            query = Expense.query.filter(Expense.date.between(start_date_obj, end_date_obj), Expense.is_deleted == False)
            total_amount = query.with_entities(func.sum(Expense.amount)).scalar() or 0

        pagination = query.paginate(page=page, per_page=10)

    return render_template('reports.html', pagination=pagination, start_date=start_date, end_date=end_date, report_type=report_type, total_amount=total_amount)

@app.route('/reports/print_all', methods=['GET'])
@login_required
def print_all_reports():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    report_type = request.args.get('report_type', 'rent')

    items = []
    total_amount = 0

    if start_date and end_date:
        start_date_obj = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date_obj = datetime.datetime.strptime(end_date, '%Y-%m-%d').date()

        if report_type == 'rent':
            query = RentTransaction.query.filter(RentTransaction.date.between(start_date_obj, end_date_obj), RentTransaction.is_deleted == False)
            items = query.order_by(RentTransaction.date.asc()).all()
            total_amount = db.session.query(func.sum(RentTransaction.amount)).filter(RentTransaction.date.between(start_date_obj, end_date_obj), RentTransaction.is_deleted == False).scalar() or 0
        else:
            query = Expense.query.filter(Expense.date.between(start_date_obj, end_date_obj), Expense.is_deleted == False)
            items = query.order_by(Expense.date.asc()).all()
            total_amount = db.session.query(func.sum(Expense.amount)).filter(Expense.date.between(start_date_obj, end_date_obj), Expense.is_deleted == False).scalar() or 0
    
    return render_template('reports_print_all.html', items=items, start_date=start_date, end_date=end_date, report_type=report_type, total_amount=total_amount)

@app.route('/users')
@login_required
@admin_or_editor_required
def list_users():
    users = User.query.all()
    return render_template('users/list.html', users=users)

@app.route('/users/new', methods=['GET', 'POST'])
@login_required
@admin_only_required
def new_user():
    form = UserForm()
    if form.validate_on_submit():
        hashed_password = generate_password_hash(form.password.data, method='pbkdf2:sha256')
        new_user = User(username=form.username.data, password_hash=hashed_password, role=form.role.data)
        db.session.add(new_user)
        db.session.commit()
        flash('New user created successfully')
        return redirect(url_for('list_users'))
    return render_template('users/form.html', form=form)

@app.route('/users/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_or_editor_required
def edit_user(id):
    user = User.query.get_or_404(id)
    form = UserForm(obj=user)
    if form.validate_on_submit():
        # Prevent admin from changing their own role or deleting themselves
        if current_user.id == user.id and form.role.data != current_user.role:
            flash('You cannot change your own role.', 'danger')
            return redirect(url_for('list_users'))
        
        # Only admin can set role to 'admin'
        if form.role.data == 'admin' and current_user.role != 'admin':
            flash('Only an admin can assign the admin role.', 'danger')
            return redirect(url_for('list_users'))

        user.username = form.username.data
        user.role = form.role.data
        if form.password.data: # Only update password if provided
            user.password_hash = generate_password_hash(form.password.data, method='pbkdf2:sha256')
        db.session.commit()
        flash('User updated successfully', 'success')
        return redirect(url_for('list_users'))
    return render_template('users/form.html', form=form, user=user)

@app.route('/users/<int:id>/delete', methods=['POST'])
@login_required
@admin_or_editor_required
def delete_user(id):
    user = User.query.get_or_404(id)
    if current_user.id == user.id:
        flash('You cannot delete yourself.', 'danger')
        return redirect(url_for('list_users'))
    
    db.session.delete(user)
    db.session.commit()
    flash('User deleted successfully', 'success')
    return redirect(url_for('list_users'))

@app.route('/reports/export', methods=['POST'])
@login_required
def export_reports():
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    report_type = request.form.get('report_type')
    export_format = request.form.get('export_format')

    start_date = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
    end_date = datetime.datetime.strptime(end_date, '%Y-%m-%d').date()

    if report_type == 'rent':
        query = RentTransaction.query.filter(RentTransaction.date.between(start_date, end_date))
    else:
        query = Expense.query.filter(Expense.date.between(start_date, end_date))

    df = pd.read_sql(query.statement, db.engine)

    if export_format == 'csv':
        output = io.StringIO()
        df.to_csv(output, index=False)
        response = make_response(output.getvalue())
        response.headers["Content-Disposition"] = f"attachment; filename={report_type}_report.csv"
        response.headers["Content-type"] = "text/csv"
    else:
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Report')
        response = make_response(output.getvalue())
        response.headers["Content-Disposition"] = f"attachment; filename={report_type}_report.xlsx"
        response.headers["Content-type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    return response

def create_initial_users():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin_password = generate_password_hash('admin')
        admin_user = User(username='admin', password_hash=admin_password, role='admin')
        db.session.add(admin_user)

    if not User.query.filter_by(username='viewer').first():
        viewer_password = generate_password_hash('viewer')
        viewer_user = User(username='viewer', password_hash=viewer_password, role='viewer')
        db.session.add(viewer_user)
    
    db.session.commit()

def seed_data():
    today = datetime.date.today()
    if RentTransaction.query.count() == 0:
        # Sample Rents
        rent1 = RentTransaction(invoice_no=f'CBRC-{today.strftime("%Y%m%d")}-0001', date=today, rent_for='Room 101', renter_name='John Doe', mobile='1234567890', rent_start_date=today, rent_end_date=today + datetime.timedelta(days=1), payment_type='Cash', amount=1000, discount=100, total_pay=900, created_by=1)
        rent2 = RentTransaction(invoice_no=f'CBRC-{today.strftime("%Y%m%d")}-0002', date=today, rent_for='Room 102', renter_name='Jane Smith', mobile='0987654321', rent_start_date=today, rent_end_date=today + datetime.timedelta(days=2), payment_type='Card', amount=2000, discount=0, total_pay=2000, created_by=1)
        db.session.add_all([rent1, rent2])

    if Expense.query.count() == 0:
        # Sample Expenses
        expense1 = Expense(date=today, title='Groceries', category='Food', amount=500, created_by=1)
        expense2 = Expense(date=today, title='Cleaning Supplies', category='Housekeeping', amount=200, created_by=1)
        db.session.add_all([expense1, expense2])

    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        create_initial_users()
        seed_data()
    app.run(debug=True, host='0.0.0.0')
