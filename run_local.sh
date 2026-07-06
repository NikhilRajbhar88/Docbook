#!/bin/bash
echo "Setting up Doctor Appointments..."
pip install -r requirements.txt
echo "Starting app..."
echo "Visit http://localhost:5000/seed first to load sample data"
python app.py
