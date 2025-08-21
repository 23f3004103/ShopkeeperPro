#!/bin/bash
# Simple deployment script for ShopkeeperPro

echo "===================="
echo "ShopkeeperPro Setup"
echo "===================="

# Create required directories
mkdir -p instance logs uploads backups

# Install dependencies (if using pip)
if command -v pip &> /dev/null; then
    echo "Installing Python dependencies..."
    pip install -r requirements.txt 2>/dev/null || echo "requirements.txt not found, dependencies should be installed manually"
fi

# Initialize database
echo "Setting up database..."
python startup.py setup

echo "===================="
echo "Starting Application"
echo "===================="
echo "Access the application at: http://localhost:5000"
echo "Default login: owner / owner@123"
echo "===================="

# Start the application
if command -v gunicorn &> /dev/null; then
    echo "Starting with Gunicorn (Production)..."
    gunicorn -c gunicorn_config.py app:app
else
    echo "Starting with Flask development server..."
    python startup.py
fi