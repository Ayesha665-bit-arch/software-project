from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from database import db

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_onboarded = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    # uselist=False makes it a one-to-one relationship
    solar_system = db.relationship('SolarSystem', backref='user', uselist=False, cascade="all, delete-orphan")
    readings = db.relationship('Reading', backref='user', lazy='dynamic', cascade="all, delete-orphan")
    goals = db.relationship('Goal', backref='user', lazy='dynamic', cascade="all, delete-orphan")
    alerts = db.relationship('Alert', backref='user', lazy='dynamic', cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class SolarSystem(db.Model):
    __tablename__ = 'solar_systems'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    system_name = db.Column(db.String(100), nullable=False)
    panels_count = db.Column(db.Integer, nullable=False)
    capacity_kw = db.Column(db.Float, nullable=False)
    installation_date = db.Column(db.Date, nullable=False)
    location = db.Column(db.String(100), nullable=False)
    tariff_rate = db.Column(db.Float, nullable=False)  # price in $ per kWh
    system_cost = db.Column(db.Float, nullable=False)  # purchase cost for payback calculator
    has_battery = db.Column(db.Boolean, default=False, nullable=False)
    battery_capacity_kwh = db.Column(db.Float, default=0.0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class Reading(db.Model):
    __tablename__ = 'readings'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    production_kwh = db.Column(db.Float, nullable=False)
    consumption_kwh = db.Column(db.Float, nullable=False)
    export_kwh = db.Column(db.Float, nullable=False)
    import_kwh = db.Column(db.Float, nullable=False)
    battery_charge_kwh = db.Column(db.Float, default=0.0, nullable=False)
    battery_discharge_kwh = db.Column(db.Float, default=0.0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint('user_id', 'date', name='_user_date_uc'),)

class Goal(db.Model):
    __tablename__ = 'goals'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    month_year = db.Column(db.String(7), nullable=False)  # Format: "YYYY-MM"
    production_goal_kwh = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint('user_id', 'month_year', name='_user_month_year_uc'),)

class Alert(db.Model):
    __tablename__ = 'alerts'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    type = db.Column(db.String(50), nullable=False)  # 'goal_reached', 'low_production', 'info'
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
