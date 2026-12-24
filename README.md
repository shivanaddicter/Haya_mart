# HAYA MART — Full Stack E-Commerce Platform

A production-ready, full-stack e-commerce web application built with **Python Flask**, **SQLAlchemy ORM**, **XAMPP MySQL**, **Bootstrap 5**, **Vanilla JavaScript**, **Chart.js**, and **Razorpay** in a **White, Rose, Royal Blue & Crimson Red** design theme.

---

## Key Features

### Customer Storefront
- **Dynamic Homepage**: Hero showcase, product categories, featured products, trending products, new arrivals, active coupon banners, verified customer reviews, and newsletter signup.
- **Catalog & Product Details**: Search by keyword/SKU/brand, filter by category, collection tag, and stock availability, sort by price/rating/discount, write verified purchase reviews, and toggle wishlist items.
- **Authentication & Profile**: Registration, login, logout, password hashing (`Werkzeug`), forgot/reset password tokens, profile updates, and multi-address shipping management.
- **Persistent Shopping Cart**: Database-backed `cart` & `cart_items`, quantity updates, item removal, live subtotal/shipping/GST calculation, and promotional coupon validation.
- **Checkout & Razorpay Integration**: Saved or new shipping addresses, Cash on Delivery (COD), Razorpay payment initialization, strict HMAC-SHA256 signature verification, order tracking stepper, eligible order cancellation (with automatic stock restoration), and printable/downloadable tax invoices.

### Admin Dashboard (`/admin`)
- **Analytics & KPIs**: Total revenue, orders, customers, catalog products, low-stock alerts, and **Chart.js** visualizations (monthly revenue line chart, category revenue doughnut chart, order status bar chart).
- **Product & Category CRUD**: Add/edit/delete/archive products, upload product images, inline stock updates, and category management.
- **Order Management**: Filter orders by status, update fulfillment status (`Pending`, `Confirmed`, `Processing`, `Shipped`, `Delivered`, `Cancelled`), and handle cancellations with restocking.
- **Customer & Coupon Management**: View customer profiles/order history, suspend/activate accounts, and create/edit/delete discount coupons with minimum order amounts and expiry dates.

### AI Shopping Assistant (Google Gemini API + Ollama + LangChain + ChromaDB)
- **Floating Chat Assistant**: Accessible on every page in the **White, Rose, Royal Blue & Crimson Red** theme.
- **Model Training & RAG Pipeline**: Trains and indexes all active MySQL products, active coupons, store FAQs, and curated Q&A patterns (`app/ai/training_data.json`) using `RecursiveCharacterTextSplitter`, **Gemini `text-embedding-004`** (or SentenceTransformers/local fallback), and **ChromaDB** (`instance/chroma_db`), verifying live prices, discounts, coupons, and stock directly against XAMPP MySQL.
- **LLM Providers**: Uses **Google Gemini (`gemini-2.5-flash`)** when `GEMINI_API_KEY` is set in `.env`, with **Ollama (`llama3.2`)** and grounded RAG fallbacks.
- **Train Model Command**: Run `flask --app run.py train-ai` or click **Train AI Model** in `/admin/products` (`POST /api/ai/train`).
- **Security**: Prompt-injection and SQL-injection guardrails, per-minute rate limiting, CSRF protection, admin-only `/api/ai/train` & `/api/ai/reindex`, and strict customer-specific order authorization.
- **API Endpoints**: `POST /api/ai/chat`, `POST /api/ai/train`, `POST /api/ai/reindex`, `GET /api/ai/health`.

---

## Project Structure

```text
haya_mart/
├── app/
│   ├── __init__.py
│   ├── extensions.py
│   ├── forms.py
│   ├── models.py
│   ├── seed.py
│   ├── utils.py
│   ├── routes/
│   │   ├── admin.py
│   │   ├── auth.py
│   │   ├── cart.py
│   │   ├── main.py
│   │   ├── orders.py
│   │   └── products.py
│   ├── static/
│   │   ├── css/style.css
│   │   ├── js/main.js
│   │   └── images/
│   └── templates/
│       ├── admin/
│       ├── errors/
│       ├── partials/
│       └── *.html
├── database/
│   └── schema.sql
├── tests/
│   └── test_app.py
├── config.py
├── run.py
├── requirements.txt
├── .env.example
└── README.md
```

---

## MySQL Database Setup

1. Open **XAMPP Control Panel** and start **MySQL** (runs on `127.0.0.1:3306`, default user `root` with blank password).
2. Create the database and all 13 tables using phpMyAdmin or the provided schema script:

```sql
mysql -u root -p < database/schema.sql
```

Tables created: `users`, `admin`, `categories`, `products`, `coupons`, `cart`, `cart_items`, `addresses`, `orders`, `order_items`, `payments`, `reviews`, `wishlist`.

---

## Installation & Running Locally

1. **Navigate to the project directory**:
   ```bash
   cd haya_mart
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   source .venv/bin/activate
   ```

3. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Copy `.env.example` to `.env` and update your MySQL credentials, `SECRET_KEY`, and Razorpay keys:
   ```bash
   cp .env.example .env
   ```

   Example `.env`:
   ```ini
   FLASK_ENV=development
   SECRET_KEY=replace-with-strong-random-secret
   DATABASE_URL=mysql+pymysql://root:your_mysql_password@localhost:3306/haya_mart?charset=utf8mb4
   RAZORPAY_KEY_ID=rzp_test_your_key_id
   RAZORPAY_KEY_SECRET=your_razorpay_key_secret
   ```

5. **Initialize tables & seed sample data**:
   ```bash
   flask --app run.py init-db
   ```
   *(Running `python run.py` also automatically creates missing tables and seeds initial records if the database is empty.)*

6. **Start the Flask server**:
   ```bash
   python run.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

---

## Default Seeded Accounts & Coupons

- **Customer Login** (`/login`):
  - Email: `customer@hayamart.com`
  - Password: `Customer@123`
- **Admin Login** (`/admin/login`):
  - Username: `admin` (or `admin@hayamart.com`)
  - Password: `Admin@12345`
- **Sample Coupons**: `HAYA10` (10% off ₹999+), `VIP15` (15% off ₹1,999+), `ELECTRIC20` (20% off ₹4,999+).

---

## Running Automated Tests

```bash
pytest -v
```

