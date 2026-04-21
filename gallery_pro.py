import streamlit as st
import os
import sqlite3
import pandas as pd
import datetime
import bcrypt
import qrcode
import shutil
import zipfile
import urllib.parse
from io import BytesIO
from PIL import Image
import random
import math

# ------------------------ إعدادات الألوان ------------------------
PRIMARY_COLOR = "#8e44ad"   # اللون الأساسي (بنفسجي غامق)
SECONDARY_COLOR = "#9b59b6" # لون ثانوي (بنفسجي فاتح)
DANGER_COLOR = "#e74c3c"    # اللون الأحمر للخصم
SUCCESS_COLOR = "#27ae60"   # اللون الأخضر للإجمالي

st.set_page_config(page_title="Antiq Khana - نظام إدارة التحف", page_icon="🏛️", layout="wide")

# ------------------------ CSS محسن ------------------------
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@300;400;500;700&display=swap');
html, body, [class*="css"] {{ font-family: 'Tajawal', sans-serif; }}
.main {{ background: linear-gradient(135deg, #f5f7fa 0%, #e9ecef 100%); }}
.stButton > button {{
    background: linear-gradient(90deg, {PRIMARY_COLOR}, {SECONDARY_COLOR});
    color: white; border: none; border-radius: 8px;
    padding: 0.5rem 1rem; font-weight: 500;
    transition: all 0.3s ease;
}}
.stButton > button:hover {{
    transform: translateY(-2px);
    box-shadow: 0 5px 15px rgba(0,0,0,0.2);
}}
.css-1d391kg {{ background: linear-gradient(180deg, #2c3e50, #1a252f); }}
.brand-title {{
    text-align: center; padding: 1rem;
    background: linear-gradient(135deg, {PRIMARY_COLOR}, {DANGER_COLOR});
    border-radius: 12px; color: white; margin-bottom: 1.5rem;
    font-size: 1.8rem; font-weight: bold;
}}
.discount-text {{
    color: {DANGER_COLOR};
    font-weight: bold;
    font-size: 1.1rem;
}}
.total-text {{
    color: {SUCCESS_COLOR};
    font-weight: bold;
    font-size: 1.1rem;
}}
.invoice-table th {{
    background-color: {PRIMARY_COLOR};
    color: white;
}}
</style>
""", unsafe_allow_html=True)

# ------------------------ الثوابت ------------------------
DB_NAME = 'gallery_pro.db'
IMG_FOLDER = "images"
THUMB_FOLDER = "thumbnails"
BACKUP_FOLDER = "backups"
os.makedirs(IMG_FOLDER, exist_ok=True)
os.makedirs(THUMB_FOLDER, exist_ok=True)
os.makedirs(BACKUP_FOLDER, exist_ok=True)
ITEMS_PER_PAGE = 24

# ------------------------ دوال قاعدة البيانات ------------------------
def upgrade_database():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(antiques)")
        existing = [col[1] for col in cursor.fetchall()]
        for col in ['description','thumb_path','date_added','code','category','note','sold','sold_date','invoice_id']:
            if col not in existing:
                conn.execute(f"ALTER TABLE antiques ADD COLUMN {col} TEXT")
        conn.execute("UPDATE antiques SET price=0.0 WHERE price IS NULL")
        conn.execute("UPDATE antiques SET sold='0' WHERE sold IS NULL")
        conn.execute('''CREATE TABLE IF NOT EXISTS sales (
            invoice_id TEXT PRIMARY KEY, customer_name TEXT, customer_phone TEXT,
            customer_address TEXT, item_id TEXT, item_name TEXT, price REAL,
            discount REAL, total REAL, sale_date TEXT, status TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT,
            address TEXT, first_purchase TEXT
        )''')

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS antiques (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, code TEXT, category TEXT,
            note TEXT, description TEXT, price REAL, image_path TEXT,
            thumb_path TEXT, country TEXT, date_added TEXT, sold TEXT DEFAULT '0',
            sold_date TEXT, invoice_id TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, role TEXT NOT NULL
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, action TEXT,
            item_id TEXT, timestamp TEXT
        )''')
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username='admin'")
        if not cur.fetchone():
            hashed = bcrypt.hashpw("admin123".encode(), bcrypt.gensalt())
            conn.execute("INSERT INTO users (username, password, role) VALUES (?,?,?)",
                         ("admin", hashed, "admin"))
    upgrade_database()

def log_action(username, action, item_id=""):
    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.execute("INSERT INTO logs (username, action, item_id, timestamp) VALUES (?,?,?,?)",
                         (username, action, item_id, datetime.datetime.now().isoformat()))
    except:
        pass

def save_image_with_thumbnail(uploaded_file, item_id):
    img = Image.open(uploaded_file)
    if img.mode in ("RGBA","P"): img = img.convert("RGB")
    orig = os.path.join(IMG_FOLDER, f"{item_id}.jpg")
    img.save(orig, "JPEG", quality=85)
    thumb = img.copy()
    thumb.thumbnail((300,300))
    thumb_path = os.path.join(THUMB_FOLDER, f"{item_id}.jpg")
    thumb.save(thumb_path, "JPEG", quality=70)
    return orig, thumb_path

def get_qr(data):
    qr = qrcode.make(data)
    buf = BytesIO()
    qr.save(buf, format="PNG")
    return buf.getvalue()

def create_backup():
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_zip = os.path.join(BACKUP_FOLDER, f"backup_{ts}.zip")
    with zipfile.ZipFile(backup_zip, 'w') as zipf:
        if os.path.exists(DB_NAME): zipf.write(DB_NAME)
        for folder in [IMG_FOLDER, THUMB_FOLDER]:
            for root, _, files in os.walk(folder):
                for file in files:
                    zipf.write(os.path.join(root, file))
    return backup_zip

def reset_database_data():
    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.execute("DELETE FROM antiques")
            conn.execute("DELETE FROM sales")
            conn.execute("DELETE FROM customers")
            conn.execute("DELETE FROM logs")
        for folder in [IMG_FOLDER, THUMB_FOLDER]:
            if os.path.exists(folder):
                shutil.rmtree(folder)
            os.makedirs(folder, exist_ok=True)
        log_action(st.session_state.get("username","system"), "تصفير قاعدة البيانات")
        return True
    except Exception as e:
        st.error(f"خطأ في التصفير: {e}")
        return False

def ai_suggest_price(name, category, country, current_price):
    if current_price is None:
        current_price = 0.0
    country_str = country if country is not None else ""
    category_str = category if category is not None else ""
    name_str = name if name is not None else ""
    multiplier = 1.1
    if country_str.lower() in ['france','italy','egypt','china']:
        multiplier = 1.2
    if category_str.lower() in ['نادر','rare','vip']:
        multiplier += 0.3
    if "نادر" in name_str or "قديم" in name_str:
        multiplier += 0.2
    return round(current_price * multiplier, 2)

def ai_generate_description(name, category, country):
    name_str = name if name is not None else "القطعة"
    category_str = category if category is not None else "فنية"
    country_str = country if country is not None else "غير محدد"
    templates = [
        f"قطعة {category_str} رائعة من {country_str}، تحمل اسم '{name_str}'، تتميز بجودة عالية وتفاصيل دقيقة.",
        f"تحفة {category_str} نادرة من {country_str}، '{name_str}' قطعة فريدة لهواة التحف.",
        f"مقتنى {category_str} ثمين من {country_str}، '{name_str}' بحالة ممتازة ومناسب للمجموعات الخاصة."
    ]
    return random.choice(templates)

def generate_invoice_id():
    today = datetime.datetime.now().strftime("%Y%m%d")
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.cursor()
        cur.execute("SELECT MAX(CAST(SUBSTR(invoice_id, -4) AS INTEGER)) FROM sales WHERE invoice_id LIKE ?", (f"INV-{today}-%",))
        res = cur.fetchone()[0]
        next_seq = 1 if res is None else res + 1
    return f"INV-{today}-{next_seq:04d}"

def create_html_invoice(inv):
    # فاتورة HTML بالشكل المطلوب: القطعة - السعر - الخصم (أحمر) - الصافي
    return f"""
    <!DOCTYPE html><html dir="rtl"><head><meta charset="UTF-8"><title>فاتورة {inv['invoice_id']}</title>
    <style>
        body{{font-family:'Segoe UI',Tahoma,Arial,sans-serif;background:#f5f5f5;padding:20px;}}
        .invoice{{max-width:800px;margin:auto;background:white;border-radius:10px;box-shadow:0 0 15px rgba(0,0,0,0.1);padding:20px;}}
        .header{{text-align:center;border-bottom:2px solid {PRIMARY_COLOR};padding-bottom:10px;margin-bottom:20px;}}
        .header h1{{color:{PRIMARY_COLOR};margin:0;}}
        .info{{background:#f9f9f9;padding:10px;border-radius:8px;margin-bottom:20px;}}
        .info table{{width:100%;}}
        .info td{{padding:8px;}}
        .info td:first-child{{font-weight:bold;width:30%;}}
        .items table{{width:100%;border-collapse:collapse;margin-top:20px;}}
        .items th,.items td{{border:1px solid #ddd;padding:10px;text-align:center;}}
        .items th{{background:{PRIMARY_COLOR};color:white;font-size:16px;}}
        .discount{{color:{DANGER_COLOR};font-weight:bold;}}
        .net{{color:{SUCCESS_COLOR};font-weight:bold;}}
        .total{{text-align:left;font-size:18px;font-weight:bold;margin-top:20px;padding-top:10px;border-top:2px solid {PRIMARY_COLOR};}}
        .footer{{text-align:center;font-size:12px;color:#777;margin-top:30px;}}
    </style></head>
    <body>
    <div class="invoice">
        <div class="header"><h1>🏛️ Antiq Khana</h1><p>فاتورة بيع رسمية</p></div>
        <div class="info">
            <table>
                <tr><td style="font-weight:bold;">رقم الفاتورة:</td><td>{inv['invoice_id']}</td></tr>
                <tr><td style="font-weight:bold;">التاريخ:</td><td>{inv['sale_date']}</td></tr>
                <tr><td style="font-weight:bold;">اسم العميل:</td><td>{inv['customer_name']}</td></tr>
                <tr><td style="font-weight:bold;">الهاتف:</td><td>{inv['customer_phone']}</td></tr>
                <tr><td style="font-weight:bold;">العنوان:</td><td>{inv['customer_address']}</td></tr>
            </table>
        </div>
        <div class="items">
            <table>
                <thead>
                    <tr><th>القطعة</th><th>السعر</th><th>الخصم</th><th>الصافي بعد الخصم</th></tr>
                </thead>
                <tbody>
                    <tr><td>{inv['item_name']}</td><td>{inv['price']:.2f} $</td>
                    <td class="discount">{inv['discount']:.2f} $</td>
                    <td class="net">{inv['total']:.2f} $</td></tr>
                </tbody>
            </table>
        </div>
        <div class="total">الإجمالي النهائي: {inv['total']:.2f} دولار</div>
        <div class="footer">شكراً لثقتكم - مع تحيات Antiq Khana</div>
    </div></body></html>
    """.encode('utf-8')

def sell_item(item_id, customer_name, customer_phone, customer_address, discount=0):
    with sqlite3.connect(DB_NAME) as conn:
        df = pd.read_sql("SELECT * FROM antiques WHERE id=? AND sold='0'", conn, params=(item_id,))
        if df.empty:
            return False, "القطعة غير موجودة أو سبق بيعها", 0, None
        item = df.iloc[0]
        price = item['price']
        total = price - discount
        inv_id = generate_invoice_id()
        sale_date = datetime.datetime.now().isoformat()
        conn.execute("""INSERT INTO sales (invoice_id, customer_name, customer_phone, customer_address, 
                         item_id, item_name, price, discount, total, sale_date, status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                     (inv_id, customer_name, customer_phone, customer_address,
                      item_id, item['name'], price, discount, total, sale_date, 'completed'))
        conn.execute("UPDATE antiques SET sold='1', sold_date=?, invoice_id=? WHERE id=?", 
                     (sale_date, inv_id, item_id))
        conn.execute("INSERT OR IGNORE INTO customers (name, phone, address, first_purchase) VALUES (?,?,?,?)",
                     (customer_name, customer_phone, customer_address, sale_date))
    log_action(st.session_state.get("username","system"), f"بيع قطعة {item_id} - فاتورة {inv_id}")
    return True, inv_id, total, item

def get_external_search_links(item_name, item_code=None, category=None):
    query_parts = [item_name, "antique"]
    if item_code:
        query_parts.append(item_code)
    if category:
        query_parts.append(category)
    query = " ".join(query_parts)
    encoded_query = urllib.parse.quote_plus(query)
    google_url = f"https://www.google.com/search?q={encoded_query}"
    ebay_url = f"https://www.ebay.com/sch/i.html?_nkw={encoded_query}"
    amazon_url = f"https://www.amazon.com/s?k={encoded_query}"
    return google_url, ebay_url, amazon_url

# ------------------------ حالة الجلسة ------------------------
if "auth" not in st.session_state:
    st.session_state.auth = False
    st.session_state.username = ""
    st.session_state.role = ""
    st.session_state.selected_item_id = None
    st.session_state.page = "main"
    st.session_state.show_change_pwd = False
    st.session_state.show_reset_confirm = False
    st.session_state.gallery_page = 0

def go_to_details(iid):
    st.session_state.selected_item_id = iid
    st.session_state.page = "details"
    st.rerun()

def go_back_to_main():
    st.session_state.selected_item_id = None
    st.session_state.page = "main"
    st.rerun()

def change_password():
    with st.sidebar.form("change_pwd"):
        old = st.text_input("كلمة المرور الحالية", type="password")
        new = st.text_input("كلمة المرور الجديدة", type="password")
        conf = st.text_input("تأكيد كلمة المرور", type="password")
        if st.form_submit_button("تغيير"):
            if new != conf:
                st.sidebar.error("كلمتا المرور غير متطابقتين")
            else:
                with sqlite3.connect(DB_NAME) as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT password FROM users WHERE username=?", (st.session_state.username,))
                    row = cur.fetchone()
                    if row and bcrypt.checkpw(old.encode(), row[0]):
                        hashed = bcrypt.hashpw(new.encode(), bcrypt.gensalt())
                        conn.execute("UPDATE users SET password=? WHERE username=?", (hashed, st.session_state.username))
                        log_action(st.session_state.username, "تغيير كلمة المرور")
                        st.sidebar.success("تم تغيير كلمة المرور بنجاح")
                    else:
                        st.sidebar.error("كلمة المرور الحالية غير صحيحة")

# ------------------------ صفحات التطبيق ------------------------
def show_gallery():
    st.markdown('<div class="brand-title">🏛️ Antiq Khana | معرض التحف</div>', unsafe_allow_html=True)
    st.header("🖼️ معرض المقتنيات")
    with sqlite3.connect(DB_NAME) as conn:
        show_sold = st.checkbox("عرض القطع المباعة", value=False)
        if show_sold:
            df = pd.read_sql("SELECT * FROM antiques", conn)
        else:
            df = pd.read_sql("SELECT * FROM antiques WHERE sold='0'", conn)
    if df.empty:
        st.info("لا توجد قطع متاحة")
        return
    col1, col2, col3 = st.columns(3)
    with col1: search = st.text_input("🔍 بحث بالاسم أو الكود")
    with col2:
        cats = df['category'].dropna().unique()
        cat_filter = st.multiselect("🏷️ تصفية حسب التصنيف", cats)
    with col3: sort_by = st.selectbox("📊 ترتيب حسب", ["السعر (تصاعدي)", "السعر (تنازلي)", "الأحدث"])
    query = "SELECT * FROM antiques WHERE 1=1"
    params = []
    if not show_sold: query += " AND sold='0'"
    if search:
        query += " AND (name LIKE ? OR code LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if cat_filter:
        placeholders = ','.join('?'*len(cat_filter))
        query += f" AND category IN ({placeholders})"
        params.extend(cat_filter)
    if sort_by == "السعر (تصاعدي)": query += " ORDER BY price ASC"
    elif sort_by == "السعر (تنازلي)": query += " ORDER BY price DESC"
    elif sort_by == "الأحدث": query += " ORDER BY date_added DESC"
    with sqlite3.connect(DB_NAME) as conn:
        filtered_df = pd.read_sql(query, conn, params=params)
    total_items = len(filtered_df)
    total_pages = math.ceil(total_items / ITEMS_PER_PAGE) if total_items > 0 else 1
    page = st.session_state.gallery_page
    if page < 0: page = 0
    if page >= total_pages: page = total_pages - 1
    start_idx = page * ITEMS_PER_PAGE
    end_idx = min(start_idx + ITEMS_PER_PAGE, total_items)
    if total_items == 0:
        st.warning("لا توجد نتائج مطابقة")
        return
    col_prev, col_info, col_next = st.columns([1,2,1])
    with col_prev:
        if st.button("⬅️ السابق", disabled=(page==0)):
            st.session_state.gallery_page = page - 1
            st.rerun()
    with col_info:
        st.write(f"الصفحة {page+1} من {total_pages} (إجمالي {total_items} قطعة)")
    with col_next:
        if st.button("التالي ➡️", disabled=(page+1>=total_pages)):
            st.session_state.gallery_page = page + 1
            st.rerun()
    page_df = filtered_df.iloc[start_idx:end_idx]
    cols = st.columns(3)
    for idx, (_, row) in enumerate(page_df.iterrows()):
        with cols[idx % 3]:
            with st.container(border=True):
                thumb = row['thumb_path'] if row['thumb_path'] and os.path.exists(row['thumb_path']) else row['image_path']
                if thumb and os.path.exists(thumb):
                    st.image(thumb, use_container_width=True)
                else:
                    st.image("https://via.placeholder.com/300?text=No+Image", use_container_width=True)
                st.subheader(row['name'])
                price_val = row['price'] if row['price'] is not None else 0.0
                st.write(f"💰 ${price_val:.2f} | 🏷️ {row['category'] or 'عام'}")
                if row['code']: st.caption(f"📦 {row['code']}")
                if row['sold']=='1': st.error("❌ تم بيعها")
                if st.button(f"📖 تفاصيل {row['name']}", key=f"det_{row['id']}_{idx}"):
                    go_to_details(row['id'])

def show_details():
    if not st.session_state.selected_item_id:
        go_back_to_main(); return
    with sqlite3.connect(DB_NAME) as conn:
        df = pd.read_sql("SELECT * FROM antiques WHERE id=?", conn, params=(st.session_state.selected_item_id,))
    if df.empty:
        st.error("الصنف غير موجود"); go_back_to_main(); return
    row = df.iloc[0]
    st.title(f"📌 تفاصيل: {row['name']}")
    col1, col2 = st.columns([1,1])
    with col1:
        if row['image_path'] and os.path.exists(row['image_path']): st.image(row['image_path'], use_container_width=True)
        else: st.image("https://via.placeholder.com/500?text=No+Image")
        st.image(get_qr(f"ID:{row['id']}\nName:{row['name']}"), width=150)
    with col2:
        st.write(f"**ID:** {row['id']}")
        st.write(f"**الاسم:** {row['name']}")
        st.write(f"**الكود:** {row['code'] or 'غير محدد'}")
        st.write(f"**التصنيف:** {row['category'] or 'عام'}")
        st.write(f"**البلد:** {row['country'] or 'غير محدد'}")
        st.write(f"**السعر:** ${row['price']:.2f}")
        st.write(f"**الحالة:** {'✅ متاحة' if row['sold']=='0' else '❌ مباعة'}")
        if row['sold']=='1': st.write(f"**تاريخ البيع:** {row['sold_date']} | **الفاتورة:** {row['invoice_id']}")
        st.write("**ملاحظة:**", row['note'] or "لا توجد")
        st.write("**الوصف:**", row['description'] or "لا يوجد")
        st.markdown("---")
        st.subheader("🔍 بحث خارجي عن القطعة")
        google_url, ebay_url, amazon_url = get_external_search_links(row['name'], row['code'], row['category'])
        col_btn1, col_btn2, col_btn3 = st.columns(3)
        with col_btn1: st.link_button("🌐 بحث في Google", google_url, use_container_width=True)
        with col_btn2: st.link_button("🛒 بحث في eBay", ebay_url, use_container_width=True)
        with col_btn3: st.link_button("📦 بحث في Amazon", amazon_url, use_container_width=True)
        st.markdown("---")
        with st.expander("✏️ تعديل القطعة"):
            with st.form(f"edit_{row['id']}"):
                new_name = st.text_input("الاسم", row['name'])
                new_code = st.text_input("الكود", row['code'] or "")
                new_cat = st.text_input("التصنيف", row['category'] or "")
                new_note = st.text_area("ملاحظة", row['note'] or "")
                new_price = st.number_input("السعر", float(row['price'] or 0.0), step=0.5)
                new_country = st.text_input("البلد", row['country'] or "")
                new_desc = st.text_area("الوصف", row['description'] or "")
                new_img = st.file_uploader("تغيير الصورة", type=['jpg','png','jpeg'])
                if st.form_submit_button("💾 حفظ"):
                    orig, thumb = row['image_path'], row['thumb_path']
                    if new_img: orig, thumb = save_image_with_thumbnail(new_img, row['id'])
                    with sqlite3.connect(DB_NAME) as conn2:
                        conn2.execute("""UPDATE antiques SET name=?, code=?, category=?, note=?, price=?, country=?, description=?, image_path=?, thumb_path=? WHERE id=?""",
                                     (new_name, new_code, new_cat, new_note, new_price, new_country, new_desc, orig, thumb, row['id']))
                    log_action(st.session_state.username, f"تعديل {row['id']}")
                    st.success("تم الحفظ"); st.rerun()
        if st.button("✨ اقتراح AI"):
            with st.spinner("جاري تحليل البيانات..."):
                np = ai_suggest_price(row['name'], row['category'], row['country'], row['price'])
                nd = ai_generate_description(row['name'], row['category'], row['country'])
                st.info(f"**السعر المقترح:** ${np:.2f}\n\n**الوصف المقترح:** {nd}")
                if st.button("تطبيق الاقتراح"):
                    with sqlite3.connect(DB_NAME) as conn2:
                        conn2.execute("UPDATE antiques SET price=?, description=? WHERE id=?", (np, nd, row['id']))
                    st.success("تم تحديث القطعة بنجاح"); st.rerun()
    if st.button("🔙 العودة"): go_back_to_main()

def show_add_item():
    with st.form("add_item"):
        col1, col2 = st.columns(2)
        with col1:
            iid = st.text_input("المعرف (ID) *")
            name = st.text_input("الاسم (Item) *")
            code = st.text_input("الكود (Code)")
            cat = st.text_input("التصنيف (Category)")
        with col2:
            price = st.number_input("السعر (Price)", 0.0, step=0.5)
            country = st.text_input("البلد")
            note = st.text_area("ملاحظة (Note)")
            desc = st.text_area("وصف إضافي (Description)")
            img = st.file_uploader("الصورة *", type=['jpg','png','jpeg'])
        if st.form_submit_button("💾 حفظ"):
            if iid and name and img:
                orig, thumb = save_image_with_thumbnail(img, iid)
                now = datetime.datetime.now().isoformat()
                with sqlite3.connect(DB_NAME) as conn:
                    conn.execute("INSERT INTO antiques (id,name,code,category,note,description,price,image_path,thumb_path,country,date_added,sold) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                 (iid, name, code, cat, note, desc, price, orig, thumb, country, now, '0'))
                log_action(st.session_state.username, f"إضافة {iid}")
                st.success("تمت الإضافة"); st.rerun()
            else: st.error("يرجى تعبئة المعرف والاسم ورفع صورة")

def show_manage_users():
    if st.session_state.role != "admin": st.error("للمدير فقط"); return
    st.header("👥 إدارة المستخدمين")
    with st.form("new_user"):
        uname = st.text_input("اسم المستخدم")
        pwd = st.text_input("كلمة السر", type="password")
        role = st.selectbox("الصلاحية", ["viewer","editor","admin"])
        if st.form_submit_button("➕ إضافة"):
            if uname and pwd:
                hashed = bcrypt.hashpw(pwd.encode(), bcrypt.gensalt())
                try:
                    with sqlite3.connect(DB_NAME) as conn:
                        conn.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)", (uname, hashed, role))
                    log_action(st.session_state.username, f"إضافة مستخدم {uname}")
                    st.success("تمت الإضافة")
                except: st.error("اسم المستخدم موجود")
            else: st.error("املأ الحقول")
    with sqlite3.connect(DB_NAME) as conn:
        users_df = pd.read_sql("SELECT id, username, role FROM users", conn)
    st.dataframe(users_df, use_container_width=True)

def show_logs():
    st.header("📜 سجل العمليات")
    with sqlite3.connect(DB_NAME) as conn:
        logs_df = pd.read_sql("SELECT * FROM logs ORDER BY timestamp DESC LIMIT 200", conn)
    st.dataframe(logs_df, use_container_width=True)

def show_stats():
    st.header("📊 الإحصائيات")
    with sqlite3.connect(DB_NAME) as conn:
        df = pd.read_sql("SELECT * FROM antiques", conn)
        sales = pd.read_sql("SELECT * FROM sales", conn)
    if not df.empty:
        c1,c2,c3 = st.columns(3)
        c1.metric("عدد المقتنيات", len(df))
        c2.metric("المباعة", len(df[df['sold']=='1']))
        c3.metric("المتاحة", len(df[df['sold']=='0']))
        if not sales.empty: st.metric("إجمالي الإيرادات", f"${sales['total'].sum():.2f}")
        st.subheader("التوزيع حسب التصنيف")
        st.bar_chart(df['category'].value_counts())
    else: st.info("لا توجد بيانات")

def show_backup():
    st.header("💾 النسخ الاحتياطي")
    if st.button("🔄 إنشاء نسخة"):
        path = create_backup()
        with open(path, "rb") as f: st.download_button("📥 تحميل", f, file_name=os.path.basename(path))
    up = st.file_uploader("رفع نسخة ZIP", type=['zip'])
    if up and st.button("⚠️ استعادة"):
        with zipfile.ZipFile(up, 'r') as zf:
            zf.extractall("temp_restore")
            if os.path.exists("temp_restore/gallery_pro.db"): shutil.copy("temp_restore/gallery_pro.db", DB_NAME)
            for fld in [IMG_FOLDER, THUMB_FOLDER]:
                if os.path.exists(f"temp_restore/{fld}"):
                    shutil.rmtree(fld)
                    shutil.copytree(f"temp_restore/{fld}", fld)
        shutil.rmtree("temp_restore")
        st.success("تمت الاستعادة، أعد تشغيل التطبيق"); st.rerun()

def show_import_export():
    st.header("📂 استيراد/تصدير Excel")
    tab1, tab2 = st.tabs(["📥 استيراد", "📤 تصدير"])
    with tab1:
        f = st.file_uploader("اختر ملف Excel", type=['xlsx','xls'])
        if st.button("بدء الاستيراد") and f:
            try:
                df = pd.read_excel(f, dtype=str)
                df.columns = df.columns.str.strip().str.lower()
                required = ['id', 'item', 'code', 'price', 'category', 'note']
                if all(c in df.columns for c in required):
                    df.rename(columns={'item':'name'}, inplace=True)
                    df['price'] = pd.to_numeric(df['price'], errors='coerce').fillna(0.0)
                    for col in ['description', 'image_path', 'thumb_path', 'country', 'sold_date', 'invoice_id']:
                        if col not in df.columns:
                            df[col] = None
                    if 'sold' not in df.columns:
                        df['sold'] = '0'
                    if 'date_added' not in df.columns:
                        df['date_added'] = datetime.datetime.now().isoformat()
                    before = len(df)
                    df = df[df['id'].notna()]
                    after = len(df)
                    if before != after:
                        st.warning(f"تمت إزالة {before - after} صفاً لعدم وجود معرف (id).")
                    df['id'] = df['id'].astype(str)
                    cols_14 = ['id','name','code','category','note','description','price','image_path','thumb_path','country','date_added','sold','sold_date','invoice_id']
                    for col in cols_14:
                        if col not in df.columns:
                            df[col] = None
                    inserted = 0
                    with sqlite3.connect(DB_NAME) as conn:
                        cur = conn.cursor()
                        for _, row in df.iterrows():
                            try:
                                cur.execute("""
                                    INSERT OR IGNORE INTO antiques 
                                    (id, name, code, category, note, description, price, image_path, thumb_path, country, date_added, sold, sold_date, invoice_id)
                                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                """, (row['id'], row['name'], row['code'], row['category'], row['note'], row['description'],
                                      row['price'], row['image_path'], row['thumb_path'], row['country'], row['date_added'],
                                      row['sold'], row['sold_date'], row['invoice_id']))
                                inserted += 1
                            except Exception as e:
                                st.warning(f"خطأ في إدراج {row['id']}: {e}")
                        conn.commit()
                    st.success(f"✅ تم استيراد {inserted} قطعة جديدة بنجاح!")
                else:
                    st.error(f"الأعمدة المطلوبة: {', '.join(required)}")
            except Exception as e:
                st.error(f"خطأ في القراءة: {e}")
    with tab2:
        with sqlite3.connect(DB_NAME) as conn:
            out = pd.read_sql("SELECT id, name AS Item, code AS Code, price AS Price, category AS Category, note AS Note, country, sold FROM antiques", conn)
        if not out.empty:
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine='openpyxl') as writer: out.to_excel(writer, index=False)
            st.download_button("⬇️ تحميل Excel", buf.getvalue(), file_name=f"export_{datetime.datetime.now().strftime('%Y%m%d')}.xlsx")

def show_sales_invoice():
    st.header("🧾 فاتورة بيع جديدة")
    with sqlite3.connect(DB_NAME) as conn:
        avail = pd.read_sql("SELECT id,name,code,price,category FROM antiques WHERE sold='0'", conn)
    if avail.empty:
        st.warning("لا توجد قطع متاحة للبيع حالياً.")
        return
    with st.form("invoice_form"):
        st.subheader("بيانات القطعة")
        opt = {f"{r['id']} - {r['name']} (${r['price']})": r['id'] for _, r in avail.iterrows()}
        sel = st.selectbox("اختر القطعة", list(opt.keys()))
        iid = opt[sel]
        price = avail[avail['id']==iid]['price'].values[0]
        disc = st.number_input("الخصم ($)", 0.0, float(price), step=1.0, format="%.2f")
        total = price - disc
        # عرض تفاصيل القطعة بالشكل المطلوب
        st.write(f"**اسم القطعة:** {avail[avail['id']==iid]['name'].values[0]}")
        st.write(f"**السعر:** ${price:.2f}")
        st.markdown(f"**الخصم:** <span class='discount-text'>${disc:.2f}</span>", unsafe_allow_html=True)
        st.markdown(f"**الصافي بعد الخصم:** <span class='total-text'>${total:.2f}</span>", unsafe_allow_html=True)
        st.subheader("بيانات العميل")
        cust_name = st.text_input("الاسم الكامل *")
        cust_phone = st.text_input("رقم الهاتف *")
        cust_addr = st.text_area("العنوان")
        col_preview, col_sell = st.columns(2)
        with col_preview:
            preview = st.form_submit_button("👁️ معاينة الفاتورة")
        with col_sell:
            sell = st.form_submit_button("🏷️ إصدار الفاتورة وبيع القطعة")
    # معاينة
    if 'preview' in locals() and preview:
        if not cust_name or not cust_phone:
            st.error("يرجى إدخال اسم العميل ورقم الهاتف للمعاينة")
        else:
            inv_preview = {
                'invoice_id': "معاينة",
                'sale_date': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'customer_name': cust_name,
                'customer_phone': cust_phone,
                'customer_address': cust_addr,
                'item_name': avail[avail['id']==iid]['name'].values[0],
                'price': price,
                'discount': disc,
                'total': total
            }
            html = create_html_invoice(inv_preview)
            st.subheader("📄 معاينة الفاتورة")
            st.components.v1.html(html.decode('utf-8'), height=600, scrolling=True)
    # بيع
    if 'sell' in locals() and sell:
        if not cust_name or not cust_phone:
            st.error("يرجى إدخال اسم العميل ورقم الهاتف")
        else:
            ok, inv_id, tot, it = sell_item(iid, cust_name, cust_phone, cust_addr, disc)
            if ok:
                st.success(f"تم البيع! رقم الفاتورة: {inv_id}")
                inv_data = {
                    'invoice_id': inv_id,
                    'sale_date': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    'customer_name': cust_name,
                    'customer_phone': cust_phone,
                    'customer_address': cust_addr,
                    'item_name': it['name'],
                    'price': price,
                    'discount': disc,
                    'total': tot
                }
                html = create_html_invoice(inv_data)
                st.download_button("📄 تحميل الفاتورة (HTML)", data=html, file_name=f"{inv_id}.html", mime="text/html")
                with st.expander("عرض الفاتورة النهائية"):
                    st.components.v1.html(html.decode('utf-8'), height=500, scrolling=True)
            else:
                st.error(ok)

def show_sales_list():
    st.header("📋 قائمة الفواتير")
    with sqlite3.connect(DB_NAME) as conn:
        sales = pd.read_sql("SELECT * FROM sales ORDER BY sale_date DESC", conn)
    if sales.empty:
        st.info("لا توجد مبيعات مسجلة")
    else:
        st.dataframe(sales, use_container_width=True)
        if st.button("📥 تصدير المبيعات إلى Excel"):
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine='openpyxl') as writer:
                sales.to_excel(writer, index=False)
            st.download_button("تحميل ملف Excel", data=buf.getvalue(), file_name=f"sales_{datetime.datetime.now().strftime('%Y%m%d')}.xlsx")

# ------------------------ تسجيل الدخول ------------------------
if not st.session_state.auth:
    st.title("🏛️ Antiq Khana")
    st.subheader("دخول النظام")
    un = st.text_input("اسم المستخدم")
    pw = st.text_input("كلمة السر", type="password")
    if st.button("دخول"):
        init_db()
        with sqlite3.connect(DB_NAME) as conn:
            cur = conn.cursor()
            cur.execute("SELECT password, role FROM users WHERE username=?", (un,))
            row = cur.fetchone()
            if row and bcrypt.checkpw(pw.encode(), row[0]):
                st.session_state.auth = True
                st.session_state.username = un
                st.session_state.role = row[1]
                log_action(un, "تسجيل دخول")
                st.rerun()
            else: st.error("بيانات غير صحيحة")
    st.stop()

# ------------------------ القائمة الجانبية ------------------------
st.sidebar.markdown(f"**مرحباً {st.session_state.username}**")
if st.sidebar.button("🔐 تغيير كلمة المرور"):
    st.session_state.show_change_pwd = not st.session_state.get("show_change_pwd", False)
if st.session_state.get("show_change_pwd", False):
    change_password()
    if st.sidebar.button("إخفاء"):
        st.session_state.show_change_pwd = False
        st.rerun()

if st.session_state.role == "admin":
    st.sidebar.divider()
    st.sidebar.subheader("🧹 أدوات المدير")
    if st.sidebar.button("🗑️ تصفير قاعدة البيانات", key="reset_btn"):
        st.session_state.show_reset_confirm = True
    if st.session_state.get("show_reset_confirm", False):
        confirm = st.sidebar.text_input("اكتب 'نعم' للتأكيد:")
        col1, col2 = st.sidebar.columns(2)
        with col1:
            if st.button("تأكيد", key="confirm_reset_btn"):
                if confirm == "نعم":
                    if reset_database_data():
                        st.sidebar.success("✅ تم تصفير قاعدة البيانات بنجاح!")
                        st.session_state.show_reset_confirm = False
                        st.rerun()
                    else:
                        st.sidebar.error("❌ حدث خطأ أثناء التصفير")
                else:
                    st.sidebar.error("❌ اكتب 'نعم' بالضبط")
        with col2:
            if st.button("إلغاء", key="cancel_reset_btn"):
                st.session_state.show_reset_confirm = False
                st.rerun()

if st.session_state.page == "details":
    show_details()
else:
    role = st.session_state.role
    menu = ["المعرض 🖼️", "فاتورة مبيعات 🧾", "قائمة الفواتير 📋"]
    if role in ["admin","editor"]:
        menu.append("إضافة صنف ✨")
    if role == "admin":
        menu.extend(["إدارة المستخدمين 👥", "سجل العمليات 📜"])
    menu.extend(["إحصائيات 📊", "النسخ الاحتياطي 💾", "استيراد/تصدير 📂"])
    choice = st.sidebar.radio("القائمة الرئيسية", menu)
    if choice == "المعرض 🖼️": show_gallery()
    elif choice == "فاتورة مبيعات 🧾": show_sales_invoice()
    elif choice == "قائمة الفواتير 📋": show_sales_list()
    elif choice == "إضافة صنف ✨": show_add_item()
    elif choice == "إدارة المستخدمين 👥": show_manage_users()
    elif choice == "سجل العمليات 📜": show_logs()
    elif choice == "إحصائيات 📊": show_stats()
    elif choice == "النسخ الاحتياطي 💾": show_backup()
    elif choice == "استيراد/تصدير 📂": show_import_export()

if __name__ == "__main__":
    init_db()