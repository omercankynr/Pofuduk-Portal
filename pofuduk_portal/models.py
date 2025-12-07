from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

# --- FİRMA TABLOSU ---
class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


# --- SİPARİŞ TABLOSU ---
class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"))

    order_date = db.Column(db.Date, nullable=False)
    termin_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    status = db.Column(db.String(50), default="Bekleme aşamasında")

    # ✔ DOĞRU ve TEK notes alanı
    notes = db.Column(db.Text)

    company = db.relationship("Company", backref="orders")


# --- SİPARİŞ ÜRÜNLERİ ---
class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"))

    product_type = db.Column(db.String(100), nullable=False)
    model_name = db.Column(db.String(100), nullable=False)
    size = db.Column(db.String(50), nullable=False)
    fabric_color = db.Column(db.String(50), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

    order = db.relationship("Order", backref="items")
