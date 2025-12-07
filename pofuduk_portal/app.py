from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    send_file,
    Response,
)
from datetime import datetime, date, timedelta
import os
import io
import csv
from functools import wraps

# ❗ SADECE BU IMPORT OLMALI
from models import db, Company, Order, OrderItem

app = Flask(__name__)

# === AYARLAR ===
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///pofuduk_portal.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.secret_key = "pofuduk-yatak-super-gizli"

db.init_app(app)


# Admin giriş bilgileri
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "pofuduk123"

# --- Model ve Ölçü Listeleri ---
MODEL_LIST = [
    "REFLEX", "MATRIX", "BROOKLYN", "KLIMAX", "MATRIX EXTRA", "ALDERAN",
    "MEDICLEAN", "CAPELLA", "BLUE NIGHT", "OXFORD", "SERENITY",
    "LUREX VISCO", "COOLMAX", "HAPPINESS VISCO", "HILLBURN", "GENETICS",
    "ROYAL LATEX", "LUCIANO", "CALIFORNIA", "ORLANDO", "VICTORIA",
    "BABY YATAK", "SOFABED", "TWINBED", "KATLANIR SOMYA",
]

SIZE_LIST = [
    "90*190", "90*200", "100*200", "120*200", "140*190",
    "150*200", "160*200", "180*200", "200*200",
]


# ============================
#        DB INIT
# ============================
@app.before_request
def ensure_tables():
    if not getattr(app, "_tables_checked", False):
        with app.app_context():
            db.create_all()
        app._tables_checked = True


# ============================
#       GİRİŞ KONTROL
# ============================

def is_admin():
    return session.get("role") == "admin"


def is_company():
    return session.get("role") == "company"


def login_required_admin(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not is_admin():
            flash("Admin girişi yapılmalı.", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def login_required_company(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not is_company():
            flash("Firma girişi yapılmalı.", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


# ============================
#            LOGIN
# ============================

@app.route("/login", methods=["GET", "POST"])
def login():
    role = request.args.get("role", "company")

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        # Admin giriş
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["role"] = "admin"
            session["company_id"] = None
            session["company_name"] = None
            flash("Admin olarak giriş yapıldı.", "success")
            return redirect(url_for("admin_panel"))

        # Firma giriş
        company = Company.query.filter_by(username=username).first()
        if company and company.check_password(password) and company.is_active:
            session["role"] = "company"
            session["company_id"] = company.id
            session["company_name"] = company.name
            flash("Firma girişi başarılı.", "success")
            return redirect(url_for("company_panel"))

        flash("Kullanıcı adı veya şifre hatalı.", "danger")

    return render_template("login.html", role=role)


# ============================
#        FİRMA PANELİ
# ============================

@app.route("/panel")
@login_required_company
def company_panel():
    company_id = session.get("company_id")

    # Firma kendi siparişlerini Order tablosundan almalı
    orders = (
        Order.query
        .filter_by(company_id=company_id)
        .order_by(Order.order_date.desc())
        .all()
    )

    return render_template(
        "company_panel.html",
        company=Company.query.get(company_id),
        orders=orders
    )


# ============================
#        GENEL ROUTES
# ============================

@app.route("/")
def home():
    if is_admin():
        return redirect(url_for("admin_panel"))
    if is_company():
        return redirect(url_for("company_panel"))
    return redirect(url_for("login"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Çıkış yapıldı.", "info")
    return redirect(url_for("login"))


# ============================
#     ŞİFREMİ UNUTTUM
# ============================

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        username = request.form.get("username")
        company = Company.query.filter_by(username=username).first()

        if not company:
            flash("Bu kullanıcı adıyla kayıtlı firma bulunamadı.", "danger")
            return redirect(url_for("forgot_password"))

        new_pass = "pofuduk" + datetime.now().strftime("%H%M")
        company.set_password(new_pass)
        db.session.commit()

        flash(f"Yeni şifreniz: {new_pass}", "success")
        return redirect(url_for("login"))

    return render_template("forgot_password.html")


# ============================
#          AYARLAR
# ============================

@app.route("/settings")
@login_required_company
def settings():
    company = Company.query.get(session["company_id"])
    return render_template(
        "settings.html",
        current_email=company.email or ""
    )


@app.route("/settings/email", methods=["POST"])
@login_required_company
def update_email():
    company = Company.query.get(session["company_id"])
    new_email = request.form.get("email", "").strip()

    if not new_email:
        flash("E-mail boş olamaz.", "danger")
        return redirect(url_for("settings"))

    existing = (
        Company.query
        .filter(Company.email == new_email, Company.id != company.id)
        .first()
    )
    if existing:
        flash("Bu e-mail zaten başka bir firmaya kayıtlı.", "danger")
        return redirect(url_for("settings"))

    company.email = new_email
    db.session.commit()
    flash("E-mail adresiniz güncellendi.", "success")
    return redirect(url_for("settings"))


@app.route("/settings/password", methods=["POST"])
@login_required_company
def change_password():
    company = Company.query.get(session["company_id"])

    old_password = request.form.get("old_password")
    new_password = request.form.get("new_password")
    new_password2 = request.form.get("new_password2")

    if not company.check_password(old_password):
        flash("Mevcut şifreniz yanlış.", "danger")
        return redirect(url_for("settings"))

    if new_password != new_password2:
        flash("Yeni şifreler birbiriyle uyuşmuyor.", "danger")
        return redirect(url_for("settings"))

    if len(new_password) < 6:
        flash("Şifre en az 6 karakter olmalıdır.", "danger")
        return redirect(url_for("settings"))

    company.set_password(new_password)
    db.session.commit()
    flash("Şifreniz başarıyla değiştirildi.", "success")
    return redirect(url_for("settings"))

# ============================
#       YENİ SİPARİŞ
# ============================

@app.route("/panel/new", methods=["GET", "POST"])
@login_required_company
def new_order():
    if request.method == "POST":

        # NOT alanını güvenle al
        notes_value = request.form.get("notes")
        if notes_value is None:
            notes_value = ""
        notes_value = notes_value.strip()

        # Siparişi oluştur
        order = Order(
            company_id=session["company_id"],
            order_date=datetime.today().date(),
            termin_date=datetime.today().date() + timedelta(days=15),
            notes=notes_value,
            status="Bekleme aşamasında"
        )

        db.session.add(order)
        db.session.flush()  # order.id oluşsun

        # Ürün satırlarını al
        index = 0
        while True:
            product_type = request.form.get(f"product_type_{index}")
            if not product_type:
                break

            item = OrderItem(
                order_id=order.id,
                product_type=product_type,
                model_name=request.form.get(f"model_name_{index}"),
                size=request.form.get(f"size_{index}"),
                fabric_color=request.form.get(f"fabric_color_{index}"),
                quantity=int(request.form.get(f"quantity_{index}", 0) or 0)
            )

            db.session.add(item)
            index += 1

        db.session.commit()

        flash("Sipariş başarıyla oluşturuldu!", "success")
        return redirect(url_for("company_panel"))

    return render_template(
        "new_order.html",
        model_list=MODEL_LIST,
        size_list=SIZE_LIST,
        today=datetime.today().strftime("%d.%m.%Y"),
        termin=(datetime.today() + timedelta(days=15)).strftime("%d.%m.%Y"),
    )

# ================================================
#               FİRMA AKTİF / PASİF
# ================================================
@app.route("/admin/company/<int:company_id>/toggle", methods=["POST"])
@login_required_admin
def toggle_company(company_id):
    company = Company.query.get_or_404(company_id)

    # Durumu tersine çevir
    company.is_active = not company.is_active
    db.session.commit()

    if company.is_active:
        flash(f"{company.name} aktif edildi.", "success")
    else:
        flash(f"{company.name} pasif hale getirildi.", "warning")

    return redirect(url_for("admin_panel"))



# ================================================
#                   ADMIN PANELİ
# ================================================
@app.route("/admin")
@login_required_admin
def admin_panel():
    status_filter = request.args.get("status", "hepsi")
    company_id = request.args.get("company_id", "hepsi")
    model = request.args.get("model", "hepsi")
    size = request.args.get("size", "hepsi")

    date_from_str = request.args.get("date_from")
    date_to_str = request.args.get("date_to")

    query = (
        Order.query
        .outerjoin(OrderItem)
        .order_by(Order.created_at.desc())
    )

    if company_id != "hepsi":
        query = query.filter(Order.company_id == int(company_id))

    if status_filter != "hepsi":
        query = query.filter(Order.status == status_filter)

    if model != "hepsi":
        query = query.filter(OrderItem.model_name == model)

    if size != "hepsi":
        query = query.filter(OrderItem.size == size)

    if date_from_str:
        try:
            date_from = datetime.strptime(date_from_str, "%Y-%m-%d").date()
            query = query.filter(Order.order_date >= date_from)
        except:
            pass

    if date_to_str:
        try:
            date_to = datetime.strptime(date_to_str, "%Y-%m-%d").date()
            query = query.filter(Order.order_date <= date_to)
        except:
            pass

    orders = query.group_by(Order.id).all()

    companies = Company.query.order_by(Company.name.asc()).all()

    return render_template(
        "admin_panel.html",
        orders=orders,
        companies=companies,
        status_filter=status_filter,
        company_id=company_id,
        model=model,
        size=size,
        model_list=MODEL_LIST,
        size_list=SIZE_LIST,
        date_from=date_from_str or "",
        date_to=date_to_str or ""
    )

# ======================================================
#            ADMIN — YENİ FİRMA EKLEME
# ======================================================

@app.route("/admin/company/new", methods=["GET", "POST"])
@login_required_admin
def new_company():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not username or not password or not email:
            flash("Tüm alanları doldurmanız gerekmektedir.", "danger")
            return redirect(url_for("new_company"))

        existing_user = Company.query.filter_by(username=username).first()
        if existing_user:
            flash("Bu kullanıcı adı zaten kayıtlı.", "danger")
            return redirect(url_for("new_company"))

        existing_mail = Company.query.filter_by(email=email).first()
        if existing_mail:
            flash("Bu email zaten başka bir firmaya kayıtlı.", "danger")
            return redirect(url_for("new_company"))

        company = Company(
            name=name,
            username=username,
            email=email
        )
        company.set_password(password)

        db.session.add(company)
        db.session.commit()

        flash("Yeni firma başarıyla eklendi.", "success")
        return redirect(url_for("admin_panel"))

    return render_template("new_company.html")


# ========================================================
#               ADMİN — DURUM GÜNCELLEME
# ========================================================

@app.route("/admin/order/<int:order_id>/status", methods=["POST"])
@login_required_admin
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get("status")

    VALID_STATUSES = [
        "Bekleme aşamasında",
        "Üretim aşamasında",
        "Teslim edildi"
    ]

    if new_status not in VALID_STATUSES:
        flash("Geçersiz durum seçimi!", "danger")
        return redirect(url_for("admin_panel"))

    order.status = new_status
    db.session.commit()

    flash("Durum başarıyla güncellendi.", "success")
    return redirect(url_for("admin_panel"))


# ========================================================
#               ADMİN — EXCEL (CSV) ÇIKTI
# ========================================================

@app.route("/admin/export")
@login_required_admin
def export_orders():
    status_filter = request.args.get("status", "hepsi")
    company_id = request.args.get("company_id", "hepsi")
    model = request.args.get("model", "hepsi")
    size = request.args.get("size", "hepsi")
    date_from_str = request.args.get("date_from")
    date_to_str = request.args.get("date_to")

    query = (
        Order.query
        .outerjoin(OrderItem)
        .order_by(Order.created_at.desc())
    )

    if company_id != "hepsi":
        query = query.filter(Order.company_id == int(company_id))

    if status_filter != "hepsi":
        query = query.filter(Order.status == status_filter)

    if model != "hepsi":
        query = query.filter(OrderItem.model_name == model)

    if size != "hepsi":
        query = query.filter(OrderItem.size == size)

    if date_from_str:
        try:
            df = datetime.strptime(date_from_str, "%Y-%m-%d").date()
            query = query.filter(Order.order_date >= df)
        except:
            pass

    if date_to_str:
        try:
            dt = datetime.strptime(date_to_str, "%Y-%m-%d").date()
            query = query.filter(Order.order_date <= dt)
        except:
            pass

    orders = query.distinct().all()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")

    writer.writerow([
        "Sipariş ID", "Firma", "Sipariş Tarihi", "Termin",
        "Ürün", "Model", "Ölçü", "Kumaş", "Adet", "Durum", "Not"
    ])

    for o in orders:
        for item in o.items:
            writer.writerow([
                o.id,
                o.company.name if o.company else "",
                o.order_date.strftime("%d.%m.%Y"),
                o.termin_date.strftime("%d.%m.%Y"),
                item.product_type,
                item.model_name,
                item.size,
                item.fabric_color,
                item.quantity,
                o.status,
                (o.notes or "").replace("\n", " ")
            ])

    csv_data = output.getvalue().encode("utf-8-sig")
    output.close()

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=siparisler.csv"}
    )



# ============================================
#          PDF OLUŞTURMA (A5)
# ============================================

@app.route("/admin/order/<int:order_id>/pdf")
@login_required_admin
def order_pdf(order_id):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
    from reportlab.lib.pagesizes import A5
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.pdfbase import ttfonts
    from reportlab.pdfbase import pdfmetrics

    order = Order.query.get_or_404(order_id)

    buffer = io.BytesIO()

    # Font
    font_path = os.path.join("static", "fonts", "DejaVuSans.ttf")
    pdfmetrics.registerFont(ttfonts.TTFont("DejaVu", font_path))

    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    normal.fontName = "DejaVu"
    normal.fontSize = 10

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A5,
        leftMargin=15,
        rightMargin=15,
        topMargin=15,
        bottomMargin=15,
    )

    elements = []

    # Başlık
    header = Table(
        [["ÜRETİM SİPARİŞ FORMU"]],
        colWidths=[380]
    )
    header.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0A1437")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTSIZE", (0, 0), (-1, -1), 14),
        ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    elements.append(header)

    elements.append(Spacer(1, 5))
    elements.append(Paragraph(f"<b>{order.company.name.upper()}</b>", normal))
    elements.append(Spacer(1, 8))

    # Bölüm oluşturan fonksiyon
    def create_section(title, data):
        section_title = Table(
            [[title]],
            colWidths=[380]
        )
        section_title.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0A1437")),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(section_title)

        content = Table(
            data,
            colWidths=[120, 260]
        )
        content.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 1, colors.black),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
        ]))
        elements.append(content)
        elements.append(Spacer(1, 8))

    # SİPARİŞ BİLGİLERİ
    create_section("SİPARİŞ BİLGİLERİ", [
        ["Sipariş ID", str(order.id)],
        ["Firma", order.company.name],
        ["Çalışan", getattr(order, "employee_name", "-")],
    ])

    # TARİHLER
    create_section("TARİHLER", [
        ["Sipariş Tarihi", order.order_date.strftime("%d.%m.%Y")],
        ["Termin Tarihi", order.termin_date.strftime("%d.%m.%Y")],
    ])

    # ----------------------------
    #  YENİ: ÜRÜNLER TABLOSU
    # ----------------------------
    product_rows = [["Ürün Tipi", "Model", "Ölçü", "Kumaş", "Adet"]]

    for item in order.items:
        product_rows.append([
            item.product_type,
            item.model_name,
            item.size,
            item.fabric_color,
            str(item.quantity)
        ])

    product_table = Table(product_rows, colWidths=[70, 90, 60, 60, 40])
    product_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A1437")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ALIGN", (0, 1), (-1, -1), "CENTER"),
    ]))

    elements.append(product_table)
    elements.append(Spacer(1, 8))

    # NOT
    create_section("NOT / AÇIKLAMA", [
        ["Not", order.notes or "-"],
    ])

    # PDF oluştur
    doc.build(elements)
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=f"siparis_{order.id}.pdf"
    )


# ============================================
#             UYGULAMA BAŞLAT
# ============================================

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000, debug=True)
