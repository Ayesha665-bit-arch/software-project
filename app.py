import os
import math
from datetime import datetime, date, timedelta
import calendar
import csv
import io
import random
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, g, flash, jsonify, send_file, make_response
from database import db
from models import User, SolarSystem, Reading, Goal, Alert

app = Flask(__name__)
app.config['SECRET_KEY'] = 'solar-monitoring-super-secret-key-98765'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///solar_monitoring.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Create tables in DB
with app.app_context():
    db.create_all()

# --- Decorators and Middleware ---

@app.before_request
def load_logged_in_user():
    user_id = session.get('user_id')
    if user_id is None:
        g.user = None
    else:
        g.user = db.session.get(User, user_id)

def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for('login'))
        return view(**kwargs)
    return wrapped_view

def onboarding_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for('login'))
        if not g.user.is_onboarded:
            return redirect(url_for('onboarding'))
        return view(**kwargs)
    return wrapped_view

# Context processor to expose unread alerts count
@app.context_processor
def inject_alerts_info():
    if g.user:
        unread_count = g.user.alerts.filter_by(is_read=False).count()
        return {'unread_alerts_count': unread_count}
    return {'unread_alerts_count': 0}

# --- Auxiliary Helper Functions ---

def create_alert(user_id, alert_type, title, message):
    """Helper to generate a new system alert/notification for a user."""
    # Check if duplicate alert was already generated today to prevent spam
    today_start = datetime.combine(date.today(), datetime.min.time())
    duplicate = Alert.query.filter(
        Alert.user_id == user_id,
        Alert.type == alert_type,
        Alert.title == title,
        Alert.created_at >= today_start
    ).first()
    
    if not duplicate:
        alert = Alert(user_id=user_id, type=alert_type, title=title, message=message)
        db.session.add(alert)
        db.session.commit()
        return alert
    return None

def check_and_trigger_alerts(user, changed_date):
    """Evaluates daily reading thresholds and goals to generate notifications."""
    if not user or not user.solar_system:
        return
        
    system = user.solar_system
    
    # 1. Monthly Goal Check
    month_str = changed_date.strftime("%Y-%m")
    goal = user.goals.filter_by(month_year=month_str).first()
    if goal:
        # Sum production for the month
        start_date = date(changed_date.year, changed_date.month, 1)
        _, last_day = calendar.monthrange(changed_date.year, changed_date.month)
        end_date = date(changed_date.year, changed_date.month, last_day)
        
        monthly_prod = db.session.query(db.func.sum(Reading.production_kwh)).filter(
            Reading.user_id == user.id,
            Reading.date >= start_date,
            Reading.date <= end_date
        ).scalar() or 0.0
        
        # Check progress thresholds
        pct = (monthly_prod / goal.production_goal_kwh) * 100
        month_name = changed_date.strftime("%B %Y")
        
        if pct >= 100:
            create_alert(
                user.id,
                'goal_reached',
                'Monthly Production Goal Achieved! 🏆',
                f"Fantastic! Your system generated {monthly_prod:.1f} kWh in {month_name}, surpassing your target of {goal.production_goal_kwh:.1f} kWh."
            )
        elif pct >= 80:
            create_alert(
                user.id,
                'info',
                'Approaching Monthly Goal (80%) 📈',
                f"You are close! System has produced {monthly_prod:.1f} kWh of your {goal.production_goal_kwh:.1f} kWh target for {month_name} ({pct:.1f}%)."
            )
        elif pct >= 50:
            create_alert(
                user.id,
                'info',
                'Halfway to Monthly Goal! ☀️',
                f"Your system has generated {monthly_prod:.1f} kWh, passing 50% of your monthly goal ({goal.production_goal_kwh:.1f} kWh)."
            )

    # 2. Low Production Check
    # Expected daily yield is approximately: Capacity (kW) * 3.5 peak sun hours.
    # Below 20% of expected yield signifies an anomaly or heavily overcast day.
    reading = user.readings.filter_by(date=changed_date).first()
    if reading:
        expected_daily_yield = system.capacity_kw * 3.5
        threshold = expected_daily_yield * 0.20
        
        if reading.production_kwh < threshold and expected_daily_yield > 0:
            create_alert(
                user.id,
                'low_production',
                'Low Daily Solar Production Warning ⚠️',
                f"On {changed_date.strftime('%Y-%m-%d')}, your system generated only {reading.production_kwh:.1f} kWh, which is below 20% of your expected daily yield ({expected_daily_yield:.1f} kWh). Check for shading or heavy clouds."
            )

# --- Routes: Public/Auth ---

@app.route('/')
def index():
    if g.user:
        if not g.user.is_onboarded:
            return redirect(url_for('onboarding'))
        return redirect(url_for('dashboard'))
    return render_template('landing.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if g.user:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if not email or not password:
            flash('All fields are required.', 'error')
            return render_template('signup.html')
            
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('signup.html')
            
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email address is already registered.', 'error')
            return render_template('signup.html')
            
        # Create user
        new_user = User(email=email)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        
        session['user_id'] = new_user.id
        flash('Account created successfully! Let\'s set up your solar profile.', 'success')
        return redirect(url_for('onboarding'))
        
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if g.user:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            flash('Logged in successfully.', 'success')
            if not user.is_onboarded:
                return redirect(url_for('onboarding'))
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

# --- Route: Onboarding ---

@app.route('/onboarding', methods=['GET', 'POST'])
@login_required
def onboarding():
    if g.user.is_onboarded:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        system_name = request.form.get('system_name')
        panels_count = int(request.form.get('panels_count') or 0)
        capacity_kw = float(request.form.get('capacity_kw') or 0.0)
        installation_date_str = request.form.get('installation_date')
        location = request.form.get('location')
        tariff_rate = float(request.form.get('tariff_rate') or 0.0)
        system_cost = float(request.form.get('system_cost') or 0.0)
        has_battery = request.form.get('has_battery') == 'true'
        battery_capacity_kwh = float(request.form.get('battery_capacity_kwh') or 0.0) if has_battery else 0.0
        
        # Validations
        if not system_name or not installation_date_str or not location:
            flash('Please fill in all details.', 'error')
            return render_template('onboarding.html')
            
        try:
            installation_date = datetime.strptime(installation_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid installation date format.', 'error')
            return render_template('onboarding.html')
            
        # Create Solar System profile
        system = SolarSystem(
            user_id=g.user.id,
            system_name=system_name,
            panels_count=panels_count,
            capacity_kw=capacity_kw,
            installation_date=installation_date,
            location=location,
            tariff_rate=tariff_rate,
            system_cost=system_cost,
            has_battery=has_battery,
            battery_capacity_kwh=battery_capacity_kwh
        )
        db.session.add(system)
        
        # Mark user onboarded
        g.user.is_onboarded = True
        db.session.commit()
        
        # Add default welcome alert
        create_alert(
            g.user.id,
            'info',
            'Welcome Onboard! ☀️',
            f"Successfully configured system '{system_name}' ({capacity_kw} kW). You can now manually log readings, configure goals, or upload inverter logs."
        )
        
        # Create default monthly goal based on capacity (approx 120 hrs of sun equivalent)
        default_goal = capacity_kw * 120
        month_str = date.today().strftime("%Y-%m")
        goal = Goal(user_id=g.user.id, month_year=month_str, production_goal_kwh=default_goal)
        db.session.add(goal)
        db.session.commit()
        
        flash('Onboarding complete! Welcome to your dashboard.', 'success')
        return redirect(url_for('dashboard'))
        
    return render_template('onboarding.html')

# --- Route: Dashboard ---

@app.route('/dashboard')
@onboarding_required
def dashboard():
    today = date.today()
    # Fetch today's reading if exists
    today_reading = g.user.readings.filter_by(date=today).first()
    
    # Calculate month progress towards goal
    month_str = today.strftime("%Y-%m")
    goal = g.user.goals.filter_by(month_year=month_str).first()
    
    # Total monthly production
    start_date = date(today.year, today.month, 1)
    _, last_day = calendar.monthrange(today.year, today.month)
    end_date = date(today.year, today.month, last_day)
    
    monthly_prod = db.session.query(db.func.sum(Reading.production_kwh)).filter(
        Reading.user_id == g.user.id,
        Reading.date >= start_date,
        Reading.date <= end_date
    ).scalar() or 0.0
    
    goal_val = goal.production_goal_kwh if goal else 0.0
    goal_pct = min((monthly_prod / goal_val * 100), 100.0) if goal_val > 0 else 0.0
    
    # Cumulative stats
    total_prod = db.session.query(db.func.sum(Reading.production_kwh)).filter(
        Reading.user_id == g.user.id
    ).scalar() or 0.0
    
    recent_alerts = g.user.alerts.order_by(Alert.created_at.desc()).limit(3).all()
    
    return render_template(
        'dashboard.html',
        today_reading=today_reading,
        monthly_prod=monthly_prod,
        goal_val=goal_val,
        goal_pct=goal_pct,
        total_prod=total_prod,
        recent_alerts=recent_alerts,
        system=g.user.solar_system,
        date_today=today
    )

@app.route('/api/dashboard/live')
@onboarding_required
def dashboard_live():
    """Generates simulated live power metrics based on time of day and system capacity."""
    system = g.user.solar_system
    capacity = system.capacity_kw
    
    # Allow overriding simulated hour for testing via query parameter, otherwise use current clock hour
    hour_override = request.args.get('hour')
    if hour_override is not None:
        try:
            hour = int(hour_override)
        except ValueError:
            hour = datetime.now().hour
    else:
        hour = datetime.now().hour
        
    # Model solar production curve (simple bell curve centered at 13:00)
    # Peak solar output is roughly 85% of peak capacity under optimal weather conditions
    if 6 <= hour <= 18:
        # Normalized position in solar day (0 to 1)
        t = (hour - 6) / 12
        sine_factor = math.sin(t * math.pi)
        weather_noise = random.uniform(0.85, 1.05)
        solar_power = capacity * 0.85 * sine_factor * weather_noise
        solar_power = max(0.0, round(solar_power, 2))
    else:
        solar_power = 0.0
        
    # Household load base logic: active spikes in morning/evening, quiet during mid-day and deep night
    # Range: 0.4 kW to 4.5 kW
    base_load = 0.5
    if 7 <= hour <= 9:
        base_load = 1.8 # breakfast spike
    elif 17 <= hour <= 21:
        base_load = 2.5 # evening cooking/entertainment spike
    elif 23 <= hour or hour <= 5:
        base_load = 0.3 # overnight standby load
        
    home_power = base_load + random.uniform(-0.15, 0.4)
    home_power = max(0.2, round(home_power, 2))
    
    # Retrieve or initialize battery charge state in session
    battery_charge_pct = session.get('battery_charge_pct', 55.0)
    
    battery_power = 0.0
    grid_power = 0.0
    
    # Initialize flow indicators
    flow_solar_home = solar_power > 0
    flow_solar_battery = False
    flow_solar_grid = False
    flow_battery_home = False
    flow_grid_home = False
    flow_home_battery = False
    
    if solar_power >= home_power:
        # Excess generation
        excess = solar_power - home_power
        
        if system.has_battery and battery_charge_pct < 100.0:
            # Charge battery first. Charge limit: 3 kW max charge speed
            charge_rate = min(excess, 3.0)
            battery_power = charge_rate  # positive means charging
            
            # Update battery state (assume interval step represents small charge accumulation)
            battery_charge_pct += (charge_rate * 0.05)
            battery_charge_pct = min(100.0, round(battery_charge_pct, 2))
            
            remaining_excess = excess - charge_rate
            flow_solar_battery = True
        else:
            remaining_excess = excess
            
        if remaining_excess > 0.01:
            grid_power = remaining_excess # Exporting to grid (positive)
            flow_solar_grid = True
            
    else:
        # Deficit generation
        deficit = home_power - solar_power
        
        if system.has_battery and battery_charge_pct > 10.0:
            # Discharge battery. Discharge limit: 3 kW max discharge speed
            discharge_rate = min(deficit, 3.0)
            battery_power = -discharge_rate # negative means discharging
            
            # Update battery state
            battery_charge_pct -= (discharge_rate * 0.05)
            battery_charge_pct = max(10.0, round(battery_charge_pct, 2))
            
            remaining_deficit = deficit - discharge_rate
            flow_battery_home = True
        else:
            remaining_deficit = deficit
            
        if remaining_deficit > 0.01:
            grid_power = -remaining_deficit # Importing from grid (negative)
            flow_grid_home = True
            
    session['battery_charge_pct'] = battery_charge_pct
    
    return jsonify({
        'solar_power_kw': solar_power,
        'home_power_kw': home_power,
        'battery_charge_pct': round(battery_charge_pct, 1),
        'battery_power_kw': round(battery_power, 2),
        'grid_power_kw': round(grid_power, 2),
        'has_battery': system.has_battery,
        'battery_capacity_kwh': system.battery_capacity_kwh,
        'flows': {
            'solar_home': flow_solar_home,
            'solar_battery': flow_solar_battery,
            'solar_grid': flow_solar_grid,
            'battery_home': flow_battery_home,
            'grid_home': flow_grid_home,
            'home_battery': flow_home_battery
        }
    })

# --- Route: Manual logs & CSV import ---

@app.route('/readings', methods=['GET'])
@onboarding_required
def readings():
    # Sort readings descending
    user_readings = g.user.readings.order_by(Reading.date.desc()).all()
    return render_template('log_reading.html', readings=user_readings)

@app.route('/readings/add', methods=['POST'])
@onboarding_required
def add_reading():
    date_str = request.form.get('date')
    production = float(request.form.get('production_kwh') or 0.0)
    consumption = float(request.form.get('consumption_kwh') or 0.0)
    export_val = float(request.form.get('export_kwh') or 0.0)
    import_val = float(request.form.get('import_kwh') or 0.0)
    battery_charge = float(request.form.get('battery_charge_kwh') or 0.0)
    battery_discharge = float(request.form.get('battery_discharge_kwh') or 0.0)
    
    if not date_str:
        flash('Date is required.', 'error')
        return redirect(url_for('readings'))
        
    try:
        log_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(url_for('readings'))
        
    # Insert or update
    reading = g.user.readings.filter_by(date=log_date).first()
    if reading:
        reading.production_kwh = production
        reading.consumption_kwh = consumption
        reading.export_kwh = export_val
        reading.import_kwh = import_val
        reading.battery_charge_kwh = battery_charge
        reading.battery_discharge_kwh = battery_discharge
        action = 'updated'
    else:
        reading = Reading(
            user_id=g.user.id,
            date=log_date,
            production_kwh=production,
            consumption_kwh=consumption,
            export_kwh=export_val,
            import_kwh=import_val,
            battery_charge_kwh=battery_charge,
            battery_discharge_kwh=battery_discharge
        )
        db.session.add(reading)
        action = 'logged'
        
    db.session.commit()
    
    # Trigger system threshold audit (low production / goals check)
    check_and_trigger_alerts(g.user, log_date)
    
    flash(f"Reading successfully {action} for {date_str}.", 'success')
    return redirect(url_for('readings'))

@app.route('/readings/upload', methods=['POST'])
@onboarding_required
def upload_csv():
    if 'file' not in request.files:
        flash('No file uploaded.', 'error')
        return redirect(url_for('readings'))
        
    file = request.files['file']
    if file.filename == '':
        flash('No file selected.', 'error')
        return redirect(url_for('readings'))
        
    if not file.filename.endswith('.csv'):
        flash('Only CSV exports are supported.', 'error')
        return redirect(url_for('readings'))
        
    try:
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_reader = csv.DictReader(stream)
        
        if csv_reader.fieldnames is None:
            flash('CSV file appears to be empty or unreadable.', 'error')
            return redirect(url_for('readings'))

        # Standardize matching keys to support raw exports from various inverters
        # Map headers
        date_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['date', 'time', 'timestamp']), None)
        prod_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['production', 'production_kwh', 'generation', 'solar']), None)
        cons_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['consumption', 'consumption_kwh', 'load', 'home']), None)
        exp_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['export', 'export_kwh', 'grid_export', 'grid_out']), None)
        imp_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['import', 'import_kwh', 'grid_import', 'grid_in']), None)
        charge_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['battery_charge', 'charge', 'battery_charge_kwh']), None)
        discharge_key = next((orig for orig in csv_reader.fieldnames if orig.strip().lower() in ['battery_discharge', 'discharge', 'battery_discharge_kwh']), None)
        
        if not date_key or not prod_key or not cons_key:
            flash('Invalid CSV headers. Must include Date, Production, and Consumption fields.', 'error')
            return redirect(url_for('readings'))
            
        success_count = 0
        error_count = 0
        
        for row in csv_reader:
            try:
                date_val_raw = row[date_key].strip()
                # Try parsing standard formats
                log_date = None
                for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d-%m-%Y', '%Y/%m/%d'):
                    try:
                        log_date = datetime.strptime(date_val_raw, fmt).date()
                        break
                    except ValueError:
                        continue
                        
                if not log_date:
                    error_count += 1
                    continue
                    
                prod = float(row[prod_key] or 0.0)
                cons = float(row[cons_key] or 0.0)
                exp = float(row[exp_key] or 0.0) if exp_key else 0.0
                imp = float(row[imp_key] or 0.0) if imp_key else 0.0
                b_charge = float(row[charge_key] or 0.0) if charge_key else 0.0
                b_discharge = float(row[discharge_key] or 0.0) if discharge_key else 0.0
                
                # Check for existing
                reading = g.user.readings.filter_by(date=log_date).first()
                if reading:
                    reading.production_kwh = prod
                    reading.consumption_kwh = cons
                    reading.export_kwh = exp
                    reading.import_kwh = imp
                    reading.battery_charge_kwh = b_charge
                    reading.battery_discharge_kwh = b_discharge
                else:
                    reading = Reading(
                        user_id=g.user.id,
                        date=log_date,
                        production_kwh=prod,
                        consumption_kwh=cons,
                        export_kwh=exp,
                        import_kwh=imp,
                        battery_charge_kwh=b_charge,
                        battery_discharge_kwh=b_discharge
                    )
                    db.session.add(reading)
                    
                success_count += 1
                db.session.commit() # commit each row or batch
                
                # Check metrics & notify
                check_and_trigger_alerts(g.user, log_date)
                
            except Exception:
                error_count += 1
                continue
                
        flash(f"CSV import complete. {success_count} logs updated/inserted. Errors: {error_count}", 'success')
        
    except Exception as e:
        flash(f"Error reading CSV file: {str(e)}", 'error')
        
    return redirect(url_for('readings'))

@app.route('/readings/template')
@onboarding_required
def download_template():
    """Generates a downloadable sample CSV template for user inverter logs."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Production', 'Consumption', 'Export', 'Import', 'Battery_Charge', 'Battery_Discharge'])
    
    # 5 sample rows of data
    start = date.today() - timedelta(days=5)
    for i in range(5):
        curr = start + timedelta(days=i)
        writer.writerow([
            curr.strftime('%Y-%m-%d'),
            round(random.uniform(15, 30), 2),
            round(random.uniform(10, 20), 2),
            round(random.uniform(5, 15), 2),
            round(random.uniform(2, 8), 2),
            round(random.uniform(0, 5), 2),
            round(random.uniform(0, 5), 2)
        ])
        
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=solar_monitoring_template.csv"
    response.headers["Content-type"] = "text/csv"
    return response

# --- Route: Analytics API & Views ---

@app.route('/analytics')
@onboarding_required
def analytics():
    # Peak day stats
    best_day = g.user.readings.order_by(Reading.production_kwh.desc()).first()
    
    # Compute seasonal aggregations
    readings = g.user.readings.all()
    seasons = {'Spring': [], 'Summer': [], 'Autumn': [], 'Winter': []}
    
    for r in readings:
        m = r.date.month
        if m in (3, 4, 5):
            seasons['Spring'].append(r.production_kwh)
        elif m in (6, 7, 8):
            seasons['Summer'].append(r.production_kwh)
        elif m in (9, 10, 11):
            seasons['Autumn'].append(r.production_kwh)
        else:
            seasons['Winter'].append(r.production_kwh)
            
    seasonal_averages = {}
    for season, values in seasons.items():
        if values:
            seasonal_averages[season] = round(sum(values) / len(values), 2)
        else:
            seasonal_averages[season] = 0.0
            
    return render_template(
        'analytics.html',
        best_day=best_day,
        seasonal_averages=seasonal_averages
    )

@app.route('/api/analytics/data')
@onboarding_required
def analytics_data():
    time_range = request.args.get('range', 'daily') # daily, weekly, monthly, yearly
    
    if time_range == 'daily':
        # Return last 30 readings
        readings = g.user.readings.order_by(Reading.date.asc()).limit(30).all()
        labels = [r.date.strftime('%Y-%m-%d') for r in readings]
        prod_data = [r.production_kwh for r in readings]
        cons_data = [r.consumption_kwh for r in readings]
        export_data = [r.export_kwh for r in readings]
        import_data = [r.import_kwh for r in readings]
        
    elif time_range == 'weekly':
        # Aggregate weekly logs (last 8 weeks)
        today = date.today()
        labels = []
        prod_data = []
        cons_data = []
        export_data = []
        import_data = []
        
        for w in range(7, -1, -1):
            start = today - timedelta(days=today.weekday() + w*7)
            end = start + timedelta(days=6)
            
            week_logs = g.user.readings.filter(Reading.date >= start, Reading.date <= end).all()
            
            labels.append(f"Wk {start.strftime('%V')}")
            prod_data.append(round(sum(r.production_kwh for r in week_logs), 1))
            cons_data.append(round(sum(r.consumption_kwh for r in week_logs), 1))
            export_data.append(round(sum(r.export_kwh for r in week_logs), 1))
            import_data.append(round(sum(r.import_kwh for r in week_logs), 1))
            
    elif time_range == 'monthly':
        # Group by month for the current calendar year
        this_year = date.today().year
        labels = [calendar.month_abbr[m] for m in range(1, 13)]
        prod_data = [0.0] * 12
        cons_data = [0.0] * 12
        export_data = [0.0] * 12
        import_data = [0.0] * 12
        
        year_logs = [r for r in g.user.readings.all() if r.date.year == this_year]
        for r in year_logs:
            idx = r.date.month - 1
            prod_data[idx] += r.production_kwh
            cons_data[idx] += r.consumption_kwh
            export_data[idx] += r.export_kwh
            import_data[idx] += r.import_kwh
            
        prod_data = [round(x, 1) for x in prod_data]
        cons_data = [round(x, 1) for x in cons_data]
        export_data = [round(x, 1) for x in export_data]
        import_data = [round(x, 1) for x in import_data]
        
    else: # yearly
        # Group by last 5 years
        this_year = date.today().year
        labels = [str(y) for y in range(this_year - 4, this_year + 1)]
        prod_data = [0.0] * 5
        cons_data = [0.0] * 5
        export_data = [0.0] * 5
        import_data = [0.0] * 5
        
        all_logs = g.user.readings.all()
        for r in all_logs:
            yr = r.date.year
            if str(yr) in labels:
                idx = labels.index(str(yr))
                prod_data[idx] += r.production_kwh
                cons_data[idx] += r.consumption_kwh
                export_data[idx] += r.export_kwh
                import_data[idx] += r.import_kwh
                
        prod_data = [round(x, 1) for x in prod_data]
        cons_data = [round(x, 1) for x in cons_data]
        export_data = [round(x, 1) for x in export_data]
        import_data = [round(x, 1) for x in import_data]
        
    return jsonify({
        'labels': labels,
        'production': prod_data,
        'consumption': cons_data,
        'export': export_data,
        'import': import_data
    })

# --- Route: Savings & Payback ---

@app.route('/savings')
@onboarding_required
def savings():
    system = g.user.solar_system
    tariff = system.tariff_rate
    cost = system.system_cost
    
    # Readings sum
    readings = g.user.readings.all()
    total_prod = sum(r.production_kwh for r in readings)
    total_export = sum(r.export_kwh for r in readings)
    
    # Savings calculation: 
    # Direct Offset Savings (Offset = Production - Export) valued at standard tariff rate
    # Feed-in Credit (Export valued at 50% of tariff rate)
    offset_kwh = total_prod - total_export
    offset_savings = offset_kwh * tariff
    export_credit = total_export * (tariff * 0.5)
    total_savings = offset_savings + export_credit
    
    # Payback progress
    pct_recovered = min((total_savings / cost * 100), 100.0) if cost > 0 else 0.0
    remaining_balance = max(0.0, cost - total_savings)
    
    # Payback speed calculation (based on average monthly savings)
    earliest_date = db.session.query(db.func.min(Reading.date)).filter(Reading.user_id == g.user.id).scalar()
    if earliest_date and len(readings) > 0:
        # SQLite returns dates as strings — parse to date object before arithmetic
        if isinstance(earliest_date, str):
            earliest_date = datetime.strptime(earliest_date, '%Y-%m-%d').date()
        span_days = (date.today() - earliest_date).days or 1
        avg_savings_per_day = total_savings / span_days
        avg_monthly_savings = avg_savings_per_day * 30.4
        
        if avg_savings_per_day > 0:
            remaining_days = remaining_balance / avg_savings_per_day
            years = int(remaining_days // 365)
            months = int((remaining_days % 365) // 30.4)
            payback_time_msg = f"{years}y {months}m remaining" if years > 0 or months > 0 else "0m remaining"
        else:
            payback_time_msg = "N/A (no savings yet)"
    else:
        avg_monthly_savings = 0.0
        payback_time_msg = "Pending data..."
        
    # Carbon offset logic: 0.409 kg of CO2 offset per kWh generated
    co2_offset_kg = total_prod * 0.409
    
    return render_template(
        'savings.html',
        total_prod=total_prod,
        total_savings=total_savings,
        pct_recovered=pct_recovered,
        remaining_balance=remaining_balance,
        payback_time_msg=payback_time_msg,
        avg_monthly_savings=avg_monthly_savings,
        co2_offset_kg=co2_offset_kg,
        system=system
    )

# --- Route: Goals & Alerts Log ---

@app.route('/alerts', methods=['GET'])
@onboarding_required
def alerts():
    user_alerts = g.user.alerts.order_by(Alert.created_at.desc()).all()
    
    # Grab current month's target
    month_str = date.today().strftime("%Y-%m")
    current_goal = g.user.goals.filter_by(month_year=month_str).first()
    
    return render_template('alerts.html', alerts=user_alerts, current_goal=current_goal)

@app.route('/alerts/read', methods=['POST'])
@login_required
def mark_read():
    alert_id = request.form.get('id')
    if alert_id:
        alert = g.user.alerts.filter_by(id=alert_id).first()
        if alert:
            alert.is_read = True
            db.session.commit()
    else:
        # Mark all as read
        unread = g.user.alerts.filter_by(is_read=False).all()
        for a in unread:
            a.is_read = True
        db.session.commit()
        
    return jsonify({'status': 'success'})

@app.route('/alerts/goal/set', methods=['POST'])
@onboarding_required
def set_goal():
    month_str = request.form.get('month') # YYYY-MM
    target = float(request.form.get('production_goal_kwh') or 0.0)
    
    if not month_str or target <= 0:
        flash('Invalid goal inputs.', 'error')
        return redirect(url_for('alerts'))
        
    goal = g.user.goals.filter_by(month_year=month_str).first()
    if goal:
        goal.production_goal_kwh = target
    else:
        goal = Goal(user_id=g.user.id, month_year=month_str, production_goal_kwh=target)
        db.session.add(goal)
        
    db.session.commit()
    
    # Audit monthly production immediately with new goal
    try:
        target_date = datetime.strptime(month_str + "-01", "%Y-%m-%d").date()
    except ValueError:
        target_date = date.today()
    check_and_trigger_alerts(g.user, target_date)
    
    flash(f"Monthly production target set for {month_str}.", 'success')
    return redirect(url_for('alerts'))

# --- Route: Account Settings ---

@app.route('/settings', methods=['GET', 'POST'])
@onboarding_required
def settings():
    system = g.user.solar_system
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        # 1. Update system profile details
        if action == 'system_profile':
            system.system_name = request.form.get('system_name')
            system.panels_count = int(request.form.get('panels_count') or 0)
            system.capacity_kw = float(request.form.get('capacity_kw') or 0.0)
            system.location = request.form.get('location')
            system.tariff_rate = float(request.form.get('tariff_rate') or 0.0)
            system.system_cost = float(request.form.get('system_cost') or 0.0)
            
            system.has_battery = request.form.get('has_battery') == 'true'
            system.battery_capacity_kwh = float(request.form.get('battery_capacity_kwh') or 0.0) if system.has_battery else 0.0
            
            db.session.commit()
            flash('Solar profile details updated successfully.', 'success')
            return redirect(url_for('settings'))
            
        # 2. Update login details
        elif action == 'credentials':
            email = request.form.get('email', '').strip().lower()
            old_password = request.form.get('old_password')
            new_password = request.form.get('new_password')
            
            if email and email != g.user.email:
                # Check duplicate
                dup = User.query.filter_by(email=email).first()
                if dup:
                    flash('Email address is already in use by another account.', 'error')
                    return redirect(url_for('settings'))
                g.user.email = email
                db.session.commit()
                flash('Email updated successfully.', 'success')
                
            if old_password and new_password:
                if g.user.check_password(old_password):
                    g.user.set_password(new_password)
                    db.session.commit()
                    flash('Password changed successfully.', 'success')
                else:
                    flash('Incorrect old password.', 'error')
                    
            return redirect(url_for('settings'))
            
    return render_template('settings.html', system=system)

@app.route('/settings/export')
@onboarding_required
def export_data():
    """Generates and downloads a custom CSV containing all historical data for the user."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Production (kWh)', 'Consumption (kWh)', 'Export (kWh)', 'Import (kWh)', 'Battery Charge (kWh)', 'Battery Discharge (kWh)'])
    
    readings = g.user.readings.order_by(Reading.date.asc()).all()
    for r in readings:
        writer.writerow([
            r.date.strftime('%Y-%m-%d'),
            r.production_kwh,
            r.consumption_kwh,
            r.export_kwh,
            r.import_kwh,
            r.battery_charge_kwh,
            r.battery_discharge_kwh
        ])
        
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = f"attachment; filename=solar_data_export_{date.today().strftime('%Y%m%d')}.csv"
    response.headers["Content-type"] = "text/csv"
    return response

@app.route('/settings/delete', methods=['POST'])
@onboarding_required
def delete_account():
    password = request.form.get('password')
    if not g.user.check_password(password):
        flash('Verification failed: Incorrect password.', 'error')
        return redirect(url_for('settings'))
        
    # Cascade delete is configured on SQLAlchemy relationships
    db.session.delete(g.user)
    db.session.commit()
    
    # Flash must come BEFORE session.clear() or the message is lost
    flash('Your account and all associated solar data have been permanently deleted.', 'info')
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
