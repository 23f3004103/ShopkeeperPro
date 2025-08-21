from shop import create_app, db
from shop.models import User
import os

app = create_app()

def init_db():
    """Initialize database and create default user"""
    with app.app_context():
        db.create_all()
        
        # Create owner user if not exists
        if not User.query.filter_by(username="owner").first():
            from werkzeug.security import generate_password_hash
            user = User()
            user.username = "owner"
            user.role = "owner"
            user.email = "owner@shop.local"
            user.full_name = "Shop Owner"
            user.password_hash = generate_password_hash("Owner@123")
            user.is_active = True
            db.session.add(user)
            db.session.commit()
            print("Owner user created: owner / Owner@123")
        
        print("Database initialized successfully.")

if __name__ == "__main__":
    # Initialize database on first run
    if not os.path.exists("instance/shop.db"):
        init_db()
    
    app.run(host="0.0.0.0", port=5000, debug=True)
