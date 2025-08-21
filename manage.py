import click
import os
import shutil
from datetime import datetime
from flask.cli import with_appcontext
from app import create_app, db
from shop.models import User, Item, Customer, Supplier
from werkzeug.security import generate_password_hash
import csv

app = create_app()

@app.cli.command("db-init")
def db_init():
    """Initialize database and create default owner user."""
    db.create_all()
    
    # Create owner user if not exists
    if not User.query.filter_by(username="owner").first():
        pw = "Owner@123"
        user = User()
        user.username = "owner"
        user.role = "owner"
        user.email = "owner@shop.local"
        user.full_name = "Shop Owner"
        user.password_hash = generate_password_hash(pw)
        user.is_active = True
        db.session.add(user)
        db.session.commit()
        click.echo(f"Owner user created: owner / {pw}")
    
    click.echo("Database initialized successfully.")

@app.cli.command("import-sample-data")
def import_sample_data():
    """Import sample data from CSV file."""
    csv_file = "data.csv"
    if not os.path.exists(csv_file):
        click.echo("Sample data file not found.")
        return
    
    with open(csv_file, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        count = 0
        for row in reader:
            sku = row.get("sku", "").strip()
            if not sku:
                continue
            
            item = Item.query.filter_by(sku=sku).first()
            if not item:
                item = Item()
                item.sku = sku
                db.session.add(item)
            
            item.name = row.get("name", "").strip()
            item.category = row.get("category") or None
            item.unit = row.get("unit", "pcs")
            item.cost_price = float(row.get("cost_price") or 0)
            item.sale_price = float(row.get("sale_price") or 0)
            item.tax_rate = float(row.get("tax_rate") or 0)
            item.stock_qty = float(row.get("stock_qty") or 0)
            item.min_qty = float(row.get("min_qty") or 0)
            item.supplier = row.get("supplier") or None
            item.notes = row.get("notes") or None
            
            exp = (row.get("expiry_date") or "").strip()
            if exp:
                try:
                    from datetime import date
                    item.expiry_date = date.fromisoformat(exp)
                except:
                    pass
            
            count += 1
    
    db.session.commit()
    click.echo(f"Imported {count} items from {csv_file}")

@app.cli.command("backup-db")
def backup_db():
    """Create a database backup."""
    from config import Config
    backup_folder = Config.BACKUP_FOLDER
    if not os.path.exists(backup_folder):
        os.makedirs(backup_folder)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"backup_{timestamp}.db"
    backup_path = os.path.join(backup_folder, backup_file)
    
    # For SQLite, copy the file
    db_path = app.config['SQLALCHEMY_DATABASE_URI'].replace('sqlite:///', '')
    if os.path.exists(db_path):
        shutil.copy2(db_path, backup_path)
        click.echo(f"Database backed up to: {backup_path}")
    else:
        click.echo("Database file not found.")

@app.cli.command("create-user")
@click.argument("username")
@click.argument("password")
@click.option("--email", default="")
@click.option("--role", default="clerk")
@click.option("--full-name", default="")
def create_user(username, password, email, role, full_name):
    """Create a new user."""
    if User.query.filter_by(username=username).first():
        click.echo("User already exists.")
        return
    
    user = User()
    user.username = username
    user.password_hash = generate_password_hash(password)
    user.email = email or f"{username}@shop.local"
    user.role = role
    user.full_name = full_name or username.title()
    user.is_active = True
    db.session.add(user)
    db.session.commit()
    click.echo(f"User created: {username}")

@app.cli.command("recalc-alerts")
def recalc_alerts():
    """Recalculate all alerts."""
    from shop.alerts import recalc_alerts_all
    with app.app_context():
        recalc_alerts_all()
        click.echo("Alerts recalculated.")

if __name__ == "__main__":
    app.run()
