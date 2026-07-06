==============================================
  DOCBOOK - Flask Doctor Appointment System
==============================================

HOW TO RUN LOCALLY:
-------------------
Windows:
  run_local.bat

Mac/Linux:
  chmod +x run_local.sh
  ./run_local.sh

MANUAL SETUP:
  pip install -r requirements.txt
  python app.py

FIRST TIME SETUP - LOAD SAMPLE DATA:
  Visit: http://localhost:5000/seed
  This creates: admin account + 5 specialties + 5 sample doctors

ADMIN LOGIN:
  URL:      http://localhost:5000/admin
  Username: admin
  Password: admin123

FEATURES:
  - Browse doctors by specialty
  - Doctor detail with booking form
  - Booking cart (book multiple doctors)
  - Payment page with UPI QR upload
  - Profile with appointment history
  
ADMIN FEATURES (full CRUD):
  - Add / Edit / Deactivate doctors with photo upload
  - Add / Delete specialties
  - Update appointment status (Pending → Paid → Confirmed → Completed)
  - View and delete users

ADDING A DOCTOR (Admin):
  1. Login as admin → go to /admin
  2. Under Specialties section → Add specialty first
  3. Under Doctors section → Click "+ Add Doctor"
  4. Fill name, specialty, fee, photo etc. → Save

DEPLOY TO RENDER:
  - Build command: pip install -r requirements.txt
  - Start command: gunicorn app:app
  - Set env var: SECRET_KEY=your-random-key
  - Visit /seed after deploy to load initial data
