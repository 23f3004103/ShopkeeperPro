"""
WSGI configuration for PythonAnywhere deployment.
"""
import os
import sys

# Add project directory to path
project_home = '/home/yourusername/shopkeeper'  # Update with your actual path
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Load environment variables
from dotenv import load_dotenv
load_dotenv(os.path.join(project_home, '.env'))

from app import create_app

application = create_app()

if __name__ == "__main__":
    application.run()
