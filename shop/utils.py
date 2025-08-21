import os
import shutil
import logging
from datetime import datetime, date
from decimal import Decimal
from flask import current_app, url_for
from flask_mail import Message
from . import mail, db
from .models import SystemSetting, AuditLog
import json
import csv
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import qrcode
from PIL import Image

def format_currency(amount, currency_symbol=None):
    """Format amount as currency"""
    if currency_symbol is None:
        currency_symbol = SystemSetting.get_setting('currency_symbol', 'Rs')
    
    if amount is None:
        amount = 0
    
    try:
        amount = float(amount)
        return f"{currency_symbol} {amount:,.2f}"
    except (ValueError, TypeError):
        return f"{currency_symbol} 0.00"

def format_date(date_obj, format_str=None):
    """Format date according to system settings"""
    if date_obj is None:
        return ""
    
    if format_str is None:
        format_str = SystemSetting.get_setting('date_format', '%Y-%m-%d')
    
    if isinstance(date_obj, str):
        return date_obj
    
    try:
        return date_obj.strftime(format_str)
    except AttributeError:
        return str(date_obj)

def get_shop_info():
    """Get shop information from settings"""
    return {
        'name': SystemSetting.get_setting('shop_name', 'My Shop'),
        'address': SystemSetting.get_setting('shop_address', ''),
        'phone': SystemSetting.get_setting('shop_phone', ''),
        'email': SystemSetting.get_setting('shop_email', ''),
        'tax_number': SystemSetting.get_setting('tax_number', '')
    }

def send_notification_email(subject, body, recipients, html_body=None):
    """Send notification email"""
    try:
        if not recipients:
            return False
        
        if isinstance(recipients, str):
            recipients = [recipients]
        
        msg = Message(
            subject=subject,
            recipients=recipients,
            body=body,
            html=html_body
        )
        
        mail.send(msg)
        return True
    
    except Exception as e:
        current_app.logger.error(f"Failed to send email: {str(e)}")
        return False

def create_backup(backup_name=None, include_uploads=True):
    """Create a database backup"""
    try:
        backup_folder = current_app.config.get('BACKUP_FOLDER', 'backups')
        if not os.path.exists(backup_folder):
            os.makedirs(backup_folder)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if not backup_name:
            backup_name = f"backup_{timestamp}"
        
        # For SQLite database
        db_uri = current_app.config['SQLALCHEMY_DATABASE_URI']
        if db_uri.startswith('sqlite:///'):
            db_path = db_uri.replace('sqlite:///', '')
            backup_file = os.path.join(backup_folder, f"{backup_name}.db")
            
            if os.path.exists(db_path):
                shutil.copy2(db_path, backup_file)
                
                # Create info file
                info_file = os.path.join(backup_folder, f"{backup_name}_info.json")
                with open(info_file, 'w') as f:
                    json.dump({
                        'created_at': timestamp,
                        'database_type': 'sqlite',
                        'app_version': '1.0',
                        'includes_uploads': include_uploads
                    }, f, indent=2)
                
                return backup_file
        
        return None
    
    except Exception as e:
        current_app.logger.error(f"Backup failed: {str(e)}")
        return None

def restore_backup(backup_file):
    """Restore database from backup"""
    try:
        db_uri = current_app.config['SQLALCHEMY_DATABASE_URI']
        if db_uri.startswith('sqlite:///'):
            db_path = db_uri.replace('sqlite:///', '')
            
            # Create backup of current database
            current_backup = f"{db_path}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            shutil.copy2(db_path, current_backup)
            
            # Restore from backup
            shutil.copy2(backup_file, db_path)
            
            return True
    
    except Exception as e:
        current_app.logger.error(f"Restore failed: {str(e)}")
        return False

def log_activity(user_id, action, details=None, ip_address=None):
    """Log user activity"""
    try:
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            new_values=json.dumps(details) if details else None,
            ip_address=ip_address
        )
        db.session.add(audit_log)
        db.session.commit()
    except Exception as e:
        current_app.logger.error(f"Failed to log activity: {str(e)}")

def generate_receipt_pdf(sale):
    """Generate PDF receipt for a sale"""
    try:
        # Create PDF buffer
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        
        # Get styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#2c3e50'),
            alignment=1  # Center
        )
        
        # Build content
        content = []
        
        # Shop info
        shop_info = get_shop_info()
        content.append(Paragraph(shop_info['name'], title_style))
        if shop_info['address']:
            content.append(Paragraph(shop_info['address'], styles['Normal']))
        if shop_info['phone']:
            content.append(Paragraph(f"Phone: {shop_info['phone']}", styles['Normal']))
        
        content.append(Spacer(1, 20))
        
        # Invoice details
        content.append(Paragraph(f"<b>RECEIPT</b>", styles['Heading2']))
        content.append(Paragraph(f"Invoice No: {sale.invoice_no}", styles['Normal']))
        content.append(Paragraph(f"Date: {format_date(sale.created_at)}", styles['Normal']))
        content.append(Paragraph(f"Customer: {sale.customer_name or 'Walk-in'}", styles['Normal']))
        content.append(Paragraph(f"Payment: {sale.payment_method.title()}", styles['Normal']))
        
        content.append(Spacer(1, 20))
        
        # Items table
        table_data = [['Item', 'Qty', 'Price', 'Total']]
        for item in sale.items:
            table_data.append([
                item.item.name,
                str(item.qty),
                format_currency(item.unit_price),
                format_currency(item.line_total)
            ])
        
        # Add totals
        table_data.extend([
            ['', '', 'Subtotal:', format_currency(sale.subtotal)],
            ['', '', 'Tax:', format_currency(sale.tax)],
            ['', '', 'Discount:', format_currency(sale.discount)],
            ['', '', 'Total:', format_currency(sale.total)]
        ])
        
        if sale.payment_method == 'cash':
            table_data.extend([
                ['', '', 'Paid:', format_currency(sale.paid_amount)],
                ['', '', 'Change:', format_currency(sale.change_due)]
            ])
        
        table = Table(table_data, colWidths=[3*inch, 1*inch, 1.5*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        content.append(table)
        
        # QR Code
        content.append(Spacer(1, 20))
        qr_data = sale.generate_qr_code()
        if qr_data:
            content.append(Paragraph("Scan for receipt verification:", styles['Normal']))
        
        # Footer
        content.append(Spacer(1, 30))
        content.append(Paragraph("Thank you for your business!", styles['Normal']))
        
        # Build PDF
        doc.build(content)
        buffer.seek(0)
        
        return buffer
    
    except Exception as e:
        current_app.logger.error(f"PDF generation failed: {str(e)}")
        return None

def generate_barcode_labels(items, format='standard'):
    """Generate barcode labels for items"""
    try:
        from reportlab.graphics.barcode import code128
        from reportlab.lib.units import mm
        
        buffer = io.BytesIO()
        
        if format == 'standard':
            # Standard label format (2x1 inch)
            pagesize = (2*inch, 1*inch)
        else:
            # Small label format (1.5x0.75 inch)
            pagesize = (1.5*inch, 0.75*inch)
        
        doc = SimpleDocTemplate(buffer, pagesize=pagesize, topMargin=2*mm, bottomMargin=2*mm)
        content = []
        
        for item in items:
            # Item name
            content.append(Paragraph(item.name[:20], getSampleStyleSheet()['Normal']))
            
            # Barcode
            if item.barcode:
                barcode = code128.Code128(item.barcode, barWidth=0.8*mm, barHeight=8*mm)
                content.append(barcode)
            
            # SKU and price
            content.append(Paragraph(f"SKU: {item.sku}", getSampleStyleSheet()['Small']))
            content.append(Paragraph(f"Price: {format_currency(item.sale_price)}", getSampleStyleSheet()['Small']))
        
        doc.build(content)
        buffer.seek(0)
        
        return buffer
    
    except Exception as e:
        current_app.logger.error(f"Barcode generation failed: {str(e)}")
        return None

def calculate_tax(amount, tax_rate):
    """Calculate tax amount"""
    try:
        amount = Decimal(str(amount))
        tax_rate = Decimal(str(tax_rate))
        return amount * (tax_rate / Decimal('100'))
    except (ValueError, TypeError):
        return Decimal('0')

def validate_email(email):
    """Validate email address"""
    import re
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def sanitize_filename(filename):
    """Sanitize filename for safe file operations"""
    import re
    # Remove special characters and spaces
    filename = re.sub(r'[^\w\s-]', '', filename)
    filename = re.sub(r'[-\s]+', '-', filename)
    return filename.strip('-')

def get_file_size(file_path):
    """Get file size in human readable format"""
    try:
        size = os.path.getsize(file_path)
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    except OSError:
        return "Unknown"

def export_to_excel(data, headers, filename):
    """Export data to Excel format using CSV (for simplicity)"""
    try:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        
        # Write headers
        writer.writerow(headers)
        
        # Write data
        for row in data:
            writer.writerow(row)
        
        buffer.seek(0)
        return buffer
    
    except Exception as e:
        current_app.logger.error(f"Excel export failed: {str(e)}")
        return None

def generate_qr_code(data, size=10):
    """Generate QR code for given data"""
    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=size,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Convert to base64 for web display
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        import base64
        return base64.b64encode(buffer.getvalue()).decode()
    
    except Exception as e:
        current_app.logger.error(f"QR code generation failed: {str(e)}")
        return None

def clean_old_files(directory, days_old=30):
    """Clean old files from directory"""
    try:
        cutoff_time = datetime.now().timestamp() - (days_old * 24 * 60 * 60)
        
        for filename in os.listdir(directory):
            file_path = os.path.join(directory, filename)
            if os.path.isfile(file_path):
                if os.path.getmtime(file_path) < cutoff_time:
                    os.remove(file_path)
                    current_app.logger.info(f"Cleaned old file: {filename}")
    
    except Exception as e:
        current_app.logger.error(f"File cleanup failed: {str(e)}")

def get_system_stats():
    """Get system statistics"""
    try:
        from .models import Item, Sale, Customer, User
        
        stats = {
            'total_items': Item.query.filter_by(is_active=True).count(),
            'total_customers': Customer.query.filter_by(is_active=True).count(),
            'total_users': User.query.filter_by(is_active=True).count(),
            'total_sales': Sale.query.filter_by(status='completed').count(),
            'database_size': get_database_size(),
            'app_version': '1.0'
        }
        
        return stats
    
    except Exception as e:
        current_app.logger.error(f"Failed to get system stats: {str(e)}")
        return {}

def get_database_size():
    """Get database file size"""
    try:
        db_uri = current_app.config['SQLALCHEMY_DATABASE_URI']
        if db_uri.startswith('sqlite:///'):
            db_path = db_uri.replace('sqlite:///', '')
            if os.path.exists(db_path):
                return get_file_size(db_path)
        return "Unknown"
    except Exception:
        return "Unknown"
