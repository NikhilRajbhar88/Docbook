import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
DOCTOR_FOLDER = os.path.join(UPLOAD_FOLDER, 'doctors')
PAYMENT_FOLDER = os.path.join(UPLOAD_FOLDER, 'payments')
QR_FOLDER = os.path.join(UPLOAD_FOLDER, 'qr')
for folder in [UPLOAD_FOLDER, DOCTOR_FOLDER, PAYMENT_FOLDER, QR_FOLDER]:
    os.makedirs(folder, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'doctor-appointments-secret-2024')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///' + os.path.join(BASE_DIR, 'doctor_appointments.db'))
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
db = SQLAlchemy(app)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ===== MODELS =====
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    appointments = db.relationship('Appointment', backref='user', lazy=True)
    def set_password(self, p): self.password_hash = generate_password_hash(p)
    def check_password(self, p): return check_password_hash(self.password_hash, p)

class Specialty(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, default='')
    doctors = db.relationship('Doctor', backref='specialty', lazy=True)

class Doctor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    specialty_id = db.Column(db.Integer, db.ForeignKey('specialty.id'), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(140), unique=True, nullable=False)
    qualification = db.Column(db.String(255), nullable=False)
    experience_years = db.Column(db.Integer, default=1)
    consultation_fee = db.Column(db.Float, nullable=False)
    discount_percentage = db.Column(db.Integer, default=0)
    available_slots = db.Column(db.Integer, default=10)
    image_filename = db.Column(db.String(255), default='default_doctor.png')
    about = db.Column(db.Text, default='')
    available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    @property
    def final_fee(self):
        if self.discount_percentage > 0:
            return round(self.consultation_fee - (self.consultation_fee * self.discount_percentage / 100), 2)
        return round(self.consultation_fee, 2)

class BookingItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    patient_name = db.Column(db.String(120), nullable=False)
    appointment_date = db.Column(db.String(20), nullable=False)
    time_slot = db.Column(db.String(50), nullable=False)
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='booking_items')
    doctor = db.relationship('Doctor')

class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    payment_screenshot = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), default='Pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('AppointmentItem', backref='appointment', lazy=True, cascade='all, delete-orphan')

class AppointmentItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointment.id'), nullable=False)
    doctor_name = db.Column(db.String(120), nullable=False)
    specialty_name = db.Column(db.String(120), nullable=False)
    patient_name = db.Column(db.String(120), nullable=False)
    appointment_date = db.Column(db.String(20), nullable=False)
    time_slot = db.Column(db.String(50), nullable=False)
    fee = db.Column(db.Float, nullable=False)
    notes = db.Column(db.Text, default='')

# ===== DECORATORS =====
def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if 'user_id' not in session:
            flash('Please login first.', 'error')
            return redirect(url_for('login'))
        return view(*a, **kw)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if 'user_id' not in session or not session.get('is_admin'):
            flash('Admin access required.', 'error')
            return redirect(url_for('index'))
        return view(*a, **kw)
    return wrapped

@app.context_processor
def inject_globals():
    booking_count = 0
    current_user = None
    if 'user_id' in session:
        current_user = User.query.get(session['user_id'])
        booking_count = BookingItem.query.filter_by(user_id=session['user_id']).count()
    specialties = Specialty.query.order_by(Specialty.name).all()
    return dict(current_user=current_user, booking_count=booking_count, nav_specialties=specialties, now=datetime.utcnow().strftime("%Y-%m-%d"))

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ===== PUBLIC ROUTES =====
@app.route('/')
def index():
    query = request.args.get('q', '').strip()
    specialty_id = request.args.get('specialty', '').strip()
    doctors = Doctor.query.filter_by(available=True)
    if query:
        doctors = doctors.filter(db.or_(Doctor.name.ilike(f'%{query}%'), Doctor.qualification.ilike(f'%{query}%'), Doctor.about.ilike(f'%{query}%')))
    if specialty_id.isdigit():
        doctors = doctors.filter_by(specialty_id=int(specialty_id))
    doctors = doctors.order_by(Doctor.created_at.desc()).all()
    specialties = Specialty.query.order_by(Specialty.name).all()
    return render_template('index.html', doctors=doctors, specialties=specialties, query=query, selected_specialty=specialty_id)

@app.route('/doctor/<slug>')
def doctor_detail(slug):
    doctor = Doctor.query.filter_by(slug=slug, available=True).first_or_404()
    return render_template('doctor_detail.html', doctor=doctor)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if not all([full_name, username, email, password, confirm]):
            flash('All fields are required.', 'error')
        elif password != confirm:
            flash('Passwords do not match.', 'error')
        elif User.query.filter((User.username == username) | (User.email == email)).first():
            flash('Username or email already exists.', 'error')
        else:
            u = User(full_name=full_name, username=username, email=email)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            flash('Registration successful. Please login.', 'success')
            return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['is_admin'] = user.is_admin
            flash(f'Welcome back, {user.full_name}!', 'success')
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('index'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    user = User.query.get_or_404(session['user_id'])
    appointments = Appointment.query.filter_by(user_id=user.id).order_by(Appointment.created_at.desc()).all()
    return render_template('profile.html', user=user, appointments=appointments)

# ===== BOOKING ROUTES =====
@app.route('/booking/add/<int:doctor_id>', methods=['POST'])
@login_required
def add_booking(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)
    patient_name = request.form.get('patient_name', '').strip()
    appointment_date = request.form.get('appointment_date', '').strip()
    time_slot = request.form.get('time_slot', '').strip()
    notes = request.form.get('notes', '').strip()
    if not all([patient_name, appointment_date, time_slot]):
        flash('Please fill patient name, date and time slot.', 'error')
        return redirect(url_for('doctor_detail', slug=doctor.slug))
    if doctor.available_slots < 1:
        flash('No slots available for this doctor.', 'error')
        return redirect(url_for('doctor_detail', slug=doctor.slug))
    item = BookingItem(user_id=session['user_id'], doctor_id=doctor.id, patient_name=patient_name, appointment_date=appointment_date, time_slot=time_slot, notes=notes)
    db.session.add(item)
    db.session.commit()
    flash('Doctor added to booking cart.', 'success')
    return redirect(url_for('booking_cart'))

@app.route('/booking')
@login_required
def booking_cart():
    items = BookingItem.query.filter_by(user_id=session['user_id']).order_by(BookingItem.created_at.desc()).all()
    total = round(sum(item.doctor.final_fee for item in items), 2)
    return render_template('booking_cart.html', items=items, total=total)

@app.route('/booking/remove/<int:item_id>')
@login_required
def remove_booking(item_id):
    item = BookingItem.query.filter_by(id=item_id, user_id=session['user_id']).first_or_404()
    db.session.delete(item)
    db.session.commit()
    flash('Booking removed.', 'success')
    return redirect(url_for('booking_cart'))

@app.route('/booking/update/<int:item_id>', methods=['POST'])
@login_required
def update_booking(item_id):
    item = BookingItem.query.filter_by(id=item_id, user_id=session['user_id']).first_or_404()
    item.patient_name = request.form.get('patient_name', item.patient_name).strip()
    item.appointment_date = request.form.get('appointment_date', item.appointment_date).strip()
    item.time_slot = request.form.get('time_slot', item.time_slot).strip()
    item.notes = request.form.get('notes', item.notes).strip()
    db.session.commit()
    flash('Booking updated.', 'success')
    return redirect(url_for('booking_cart'))

@app.route('/appointment/create')
@login_required
def create_appointment():
    items = BookingItem.query.filter_by(user_id=session['user_id']).all()
    if not items:
        flash('Your booking cart is empty.', 'error')
        return redirect(url_for('booking_cart'))
    total = round(sum(item.doctor.final_fee for item in items), 2)
    appt = Appointment(user_id=session['user_id'], total_amount=total, status='Pending')
    db.session.add(appt)
    db.session.flush()
    for item in items:
        db.session.add(AppointmentItem(appointment_id=appt.id, doctor_name=item.doctor.name, specialty_name=item.doctor.specialty.name, patient_name=item.patient_name, appointment_date=item.appointment_date, time_slot=item.time_slot, fee=item.doctor.final_fee, notes=item.notes))
        item.doctor.available_slots = max(0, item.doctor.available_slots - 1)
        db.session.delete(item)
    db.session.commit()
    flash('Appointment created! Please upload payment.', 'success')
    return redirect(url_for('payment_page', appointment_id=appt.id))

@app.route('/payment/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
def payment_page(appointment_id):
    appt = Appointment.query.filter_by(id=appointment_id, user_id=session['user_id']).first_or_404()
    if request.method == 'POST':
        file = request.files.get('payment_screenshot')
        if not file or file.filename == '':
            flash('Please choose a screenshot file.', 'error')
        else:
            filename = secure_filename(f"{datetime.utcnow().timestamp()}_{file.filename}")
            file.save(os.path.join(PAYMENT_FOLDER, filename))
            appt.payment_screenshot = f'payments/{filename}'
            appt.status = 'Paid'
            db.session.commit()
            flash('Payment uploaded! Appointment confirmed.', 'success')
            return redirect(url_for('profile'))
    return render_template('payment.html', appointment=appt)

# ===== ADMIN ROUTES =====
@app.route('/admin')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html',
        specialty_count=Specialty.query.count(),
        doctor_count=Doctor.query.count(),
        appointment_count=Appointment.query.count(),
        users_count=User.query.count(),
        appointments=Appointment.query.order_by(Appointment.created_at.desc()).all(),
        doctors=Doctor.query.order_by(Doctor.created_at.desc()).all(),
        specialties=Specialty.query.order_by(Specialty.name).all(),
        users=User.query.order_by(User.created_at.desc()).all()
    )

@app.route('/admin/appointment/<int:appointment_id>/status', methods=['POST'])
@admin_required
def update_appointment_status(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)
    appt.status = request.form.get('status', appt.status)
    db.session.commit()
    flash('Appointment status updated.', 'success')
    return redirect(url_for('admin_dashboard'))

# ===== ADMIN: SPECIALTY CRUD =====
@app.route('/admin/specialty/add', methods=['POST'])
@admin_required
def add_specialty():
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    if not name:
        flash('Specialty name is required.', 'error')
    elif Specialty.query.filter_by(name=name).first():
        flash('Specialty already exists.', 'error')
    else:
        db.session.add(Specialty(name=name, description=description))
        db.session.commit()
        flash(f'Specialty "{name}" added!', 'success')
    return redirect(url_for('admin_dashboard') + '#specialties')

@app.route('/admin/specialty/delete/<int:sid>', methods=['POST'])
@admin_required
def delete_specialty(sid):
    s = Specialty.query.get_or_404(sid)
    if s.doctors:
        flash('Cannot delete — specialty has doctors assigned. Remove doctors first.', 'error')
    else:
        db.session.delete(s)
        db.session.commit()
        flash('Specialty deleted.', 'success')
    return redirect(url_for('admin_dashboard') + '#specialties')

# ===== ADMIN: DOCTOR CRUD =====
@app.route('/admin/doctor/add', methods=['POST'])
@admin_required
def add_doctor():
    name = request.form.get('name', '').strip()
    specialty_id = request.form.get('specialty_id', '').strip()
    qualification = request.form.get('qualification', '').strip()
    experience_years = int(request.form.get('experience_years', 1))
    consultation_fee = float(request.form.get('consultation_fee', 0))
    discount_percentage = int(request.form.get('discount_percentage', 0))
    available_slots = int(request.form.get('available_slots', 10))
    about = request.form.get('about', '').strip()

    if not all([name, specialty_id, qualification, consultation_fee]):
        flash('Name, specialty, qualification and fee are required.', 'error')
        return redirect(url_for('admin_dashboard') + '#doctors')

    slug = name.lower().replace(' ', '-').replace('.', '').replace(',', '')
    base_slug = slug
    counter = 1
    while Doctor.query.filter_by(slug=slug).first():
        slug = f"{base_slug}-{counter}"
        counter += 1

    image_filename = 'default_doctor.png'
    file = request.files.get('image')
    if file and file.filename and allowed_file(file.filename):
        image_filename = secure_filename(f"{datetime.utcnow().timestamp()}_{file.filename}")
        file.save(os.path.join(DOCTOR_FOLDER, image_filename))

    doctor = Doctor(name=name, specialty_id=int(specialty_id), qualification=qualification,
        experience_years=experience_years, consultation_fee=consultation_fee,
        discount_percentage=discount_percentage, available_slots=available_slots,
        about=about, slug=slug, image_filename=image_filename, available=True)
    db.session.add(doctor)
    db.session.commit()
    flash(f'Dr. {name} added successfully!', 'success')
    return redirect(url_for('admin_dashboard') + '#doctors')

@app.route('/admin/doctor/edit/<int:did>', methods=['POST'])
@admin_required
def edit_doctor(did):
    doctor = Doctor.query.get_or_404(did)
    doctor.name = request.form.get('name', doctor.name).strip()
    doctor.qualification = request.form.get('qualification', doctor.qualification).strip()
    doctor.experience_years = int(request.form.get('experience_years', doctor.experience_years))
    doctor.consultation_fee = float(request.form.get('consultation_fee', doctor.consultation_fee))
    doctor.discount_percentage = int(request.form.get('discount_percentage', doctor.discount_percentage))
    doctor.available_slots = int(request.form.get('available_slots', doctor.available_slots))
    doctor.about = request.form.get('about', doctor.about).strip()
    doctor.available = request.form.get('available') == 'on'
    sid = request.form.get('specialty_id')
    if sid and sid.isdigit():
        doctor.specialty_id = int(sid)
    file = request.files.get('image')
    if file and file.filename and allowed_file(file.filename):
        image_filename = secure_filename(f"{datetime.utcnow().timestamp()}_{file.filename}")
        file.save(os.path.join(DOCTOR_FOLDER, image_filename))
        doctor.image_filename = image_filename
    db.session.commit()
    flash(f'Dr. {doctor.name} updated!', 'success')
    return redirect(url_for('admin_dashboard') + '#doctors')

@app.route('/admin/doctor/delete/<int:did>', methods=['POST'])
@admin_required
def delete_doctor(did):
    doctor = Doctor.query.get_or_404(did)
    doctor.available = False
    db.session.commit()
    flash(f'Dr. {doctor.name} deactivated.', 'success')
    return redirect(url_for('admin_dashboard') + '#doctors')

@app.route('/admin/user/delete/<int:uid>', methods=['POST'])
@admin_required
def delete_user(uid):
    user = User.query.get_or_404(uid)
    if user.is_admin:
        flash('Cannot delete admin account.', 'error')
    else:
        db.session.delete(user)
        db.session.commit()
        flash('User deleted.', 'success')
    return redirect(url_for('admin_dashboard') + '#users')

# ===== SEED =====
@app.route('/seed')
def seed():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(full_name='Admin User', username='admin', email='admin@example.com', is_admin=True)
        admin.set_password('admin123')
        db.session.add(admin)
    if Specialty.query.count() == 0:
        specs = [
            Specialty(name='Cardiology', description='Heart and blood vessel specialists.'),
            Specialty(name='Dermatology', description='Skin, hair and nail care specialists.'),
            Specialty(name='Pediatrics', description='Child health specialists.'),
            Specialty(name='Orthopedics', description='Bone and joint care specialists.'),
            Specialty(name='General Medicine', description='General health consultations.'),
        ]
        db.session.add_all(specs)
        db.session.flush()
        docs = [
            Doctor(specialty_id=specs[0].id, name='Dr. Aisha Mehta', slug='dr-aisha-mehta', qualification='MBBS, MD Cardiology', experience_years=12, consultation_fee=1200, discount_percentage=10, available_slots=8, about='Experienced cardiologist for routine checkups and cardiac wellness.'),
            Doctor(specialty_id=specs[1].id, name='Dr. Rohit Sharma', slug='dr-rohit-sharma', qualification='MBBS, MD Dermatology', experience_years=9, consultation_fee=900, discount_percentage=5, available_slots=6, about='Skin specialist focusing on acne, eczema and long-term skin care.'),
            Doctor(specialty_id=specs[2].id, name='Dr. Neha Kulkarni', slug='dr-neha-kulkarni', qualification='MBBS, DCH', experience_years=11, consultation_fee=800, discount_percentage=0, available_slots=10, about='Child specialist for vaccination, fever and nutrition.'),
            Doctor(specialty_id=specs[3].id, name='Dr. Arjun Patel', slug='dr-arjun-patel', qualification='MBBS, MS Orthopedics', experience_years=14, consultation_fee=1500, discount_percentage=15, available_slots=5, about='Orthopedic surgeon for bone pain and sports injuries.'),
            Doctor(specialty_id=specs[4].id, name='Dr. Priya Singh', slug='dr-priya-singh', qualification='MBBS, MD General Medicine', experience_years=7, consultation_fee=600, discount_percentage=0, available_slots=12, about='General physician for fever, cold, diabetes management and routine checkups.'),
        ]
        db.session.add_all(docs)
    db.session.commit()
    flash('Sample data loaded! Admin: admin / admin123', 'success')
    return redirect(url_for('index'))

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
