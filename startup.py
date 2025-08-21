#!/usr/bin/env python3
"""
ShopkeeperPro - Simple startup script for easy deployment
"""
import os
import sys
from app import app, init_db

def setup_app():
    """Setup the application for first run"""
    print("Setting up ShopkeeperPro...")
    
    # Create required directories
    directories = ['instance', 'logs', 'uploads', 'backups']
    for directory in directories:
        if not os.path.exists(directory):
            os.makedirs(directory)
            print(f"Created directory: {directory}")
    
    # Initialize database if it doesn't exist
    if not os.path.exists("instance/shop.db"):
        print("Initializing database...")
        init_db()
    else:
        print("Database already exists.")
    
    print("Setup complete!")

def start_app():
    """Start the application"""
    print("Starting ShopkeeperPro...")
    print("Access the application at: http://localhost:5000")
    print("Default login: owner / Owner@123")
    print("-" * 50)
    
    app.run(host="0.0.0.0", port=5000, debug=False)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "setup":
        setup_app()
    else:
        # Setup automatically if needed
        if not os.path.exists("instance/shop.db"):
            setup_app()
        start_app()