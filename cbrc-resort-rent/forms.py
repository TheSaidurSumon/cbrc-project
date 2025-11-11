from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField, DateField, FloatField, SelectField, PasswordField
from wtforms.validators import DataRequired, Length, Optional

class RentForm(FlaskForm):
    date = DateField('Date', validators=[DataRequired()])
    rent_for = StringField('Rent For', validators=[DataRequired(), Length(max=120)])
    renter_name = StringField('Renter Name', validators=[DataRequired(), Length(max=120)])
    mobile = StringField('Mobile', validators=[Length(max=20)])
    rent_start_date = DateField('Rent Start Date', validators=[Optional()])
    rent_end_date = DateField('Rent End Date', validators=[Optional()])
    payment_type = SelectField('Payment Type', choices=['Cash', 'Card', 'Online'], validators=[DataRequired()])
    amount = FloatField('Amount', validators=[DataRequired()])
    discount = FloatField('Discount', default=0.0)
    total_pay = FloatField('Total Pay', default=0.0)
    total_due = FloatField('Total Due', default=0.0)
    notes = TextAreaField('Notes')
    submit = SubmitField('Submit')

class ExpenseForm(FlaskForm):
    date = DateField('Date', validators=[DataRequired()])
    title = StringField('Title', validators=[DataRequired(), Length(max=200)])
    category = StringField('Category', validators=[Length(max=100)])
    amount = FloatField('Amount', validators=[DataRequired()])
    notes = TextAreaField('Notes')
    submit = SubmitField('Submit')

class UserForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(max=80)])
    password = PasswordField('Password', validators=[Optional()])
    role = SelectField('Role', choices=['admin', 'editor', 'viewer'], validators=[DataRequired()])
    submit = SubmitField('Submit')
