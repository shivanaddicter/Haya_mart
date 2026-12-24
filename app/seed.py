"""Database seed data for HAYA MART (40 products across 8 categories, coupons, users, and sample order)."""

import os
from datetime import timedelta
from decimal import Decimal
from app.extensions import db
from app.models import (
    Address,
    Admin,
    Category,
    Coupon,
    Order,
    OrderItem,
    Payment,
    Product,
    Review,
    User,
    utcnow,
)
from app.utils import slugify


def ensure_product_assets(static_folder: str) -> None:
    """Ensure the product image directory exists."""
    products_dir = os.path.join(static_folder, "images", "products")
    os.makedirs(products_dir, exist_ok=True)


def seed_database(app) -> None:
    """Idempotently populate admin, demo customer, 8 categories, 40 products, coupons, and sample order."""
    ensure_product_assets(app.static_folder)

    # 1. Seed default Admin
    admin_email = app.config.get("ADMIN_EMAIL", "admin@hayamart.com")
    admin_username = app.config.get("ADMIN_USERNAME", "admin")
    admin_password = app.config.get("ADMIN_PASSWORD", "Admin@12345")
    if not Admin.query.filter_by(username=admin_username).first():
        admin = Admin(
            username=admin_username,
            email=admin_email,
            full_name="HAYA MART Administrator",
            role="superadmin",
            is_active=True,
        )
        admin.set_password(admin_password)
        db.session.add(admin)

    # 2. Seed Demo Customer
    demo_user = User.query.filter_by(email="customer@hayamart.com").first()
    if not demo_user:
        demo_user = User(
            full_name="Aarav Mehta",
            email="customer@hayamart.com",
            phone="+91 9876543210",
            is_active=True,
        )
        demo_user.set_password("Customer@123")
        db.session.add(demo_user)
        db.session.flush()

        db.session.add(
            Address(
                user_id=demo_user.id,
                label="Home",
                full_name="Aarav Mehta",
                phone="+91 9876543210",
                address_line1="402 Rose Boulevard, Indiranagar",
                address_line2="100 Feet Road",
                city="Bengaluru",
                state="Karnataka",
                postal_code="560038",
                country="India",
                is_default=True,
            )
        )

    # 3. Seed 8 Categories
    category_specs = [
        ("Audio & Acoustics", "bi-headphones", "Studio-grade headphones, earbuds, DACs, and precision microphones."),
        ("Wearables & Tech", "bi-smartwatch", "AMOLED smartwatches, fitness bands, smart rings, and eyewear."),
        ("Workstation & Peripherals", "bi-keyboard", "Mechanical keyboards, ultra-light mice, webcams, and Thunderbolt hubs."),
        ("Smart Living", "bi-lightbulb", "Ambient desk lighting, smart brewers, scales, and air purifiers."),
        ("Urban Apparel & Carry", "bi-bag", "Weatherproof techwear, leather totes, backpacks, and performance footwear."),
        ("Power & Charging", "bi-battery-charging", "GaN fast chargers, MagSafe pads, braided cables, and power banks."),
        ("Mobile & Tablet Accessories", "bi-phone", "Aramid phone cases, tablet folios, and precision stylus pens."),
        ("Camera & Creator Gear", "bi-camera-video", "4K action cameras, carbon tripods, gimbals, and studio ring lights."),
    ]
    categories_map: dict[str, Category] = {}
    for name, icon, desc in category_specs:
        slug = slugify(name)
        cat = Category.query.filter_by(slug=slug).first()
        if not cat:
            cat = Category(name=name, slug=slug, icon=icon, description=desc, is_active=True)
            db.session.add(cat)
            db.session.flush()
        categories_map[name] = cat

    # 4. Seed 40 Products Idempotently by SKU
    products_data = [
        # --- Original 12 Flagships ---
        {
            "category": "Audio & Acoustics",
            "name": "HAYA Pulse ANC Studio Headphones",
            "sku": "HM-AUD-001",
            "brand": "HAYA Audio",
            "short_description": "48dB hybrid active noise cancellation with 60-hour battery and spatial audio.",
            "description": "Engineered with custom 40mm beryllium-coated dynamic drivers, dual-device Bluetooth 5.4 multipoint, USB-C lossless wired mode, and plush memory-foam ear cushions.",
            "price": Decimal("14999.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 32,
            "image_url": "images/products/hm-pulse-anc.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Wearables & Tech",
            "name": "Chronos X1 Titanium Smartwatch",
            "sku": "HM-WRB-002",
            "brand": "HAYA Wear",
            "short_description": "1.5-inch Sapphire AMOLED display, dual-band GPS, and 14-day endurance.",
            "description": "Milled from aerospace-grade Grade 5 titanium with rose-gold crown accents. Tracks HRV, blood oxygen, sleep architecture, and 120+ workout modes.",
            "price": Decimal("18999.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 24,
            "image_url": "images/products/hm-chronos-watch.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "Apex 75 Gasket Mechanical Keyboard",
            "sku": "HM-WRK-003",
            "brand": "HAYA Forge",
            "short_description": "CNC anodized aluminum 75% chassis, hot-swappable tactile switches, tri-mode wireless.",
            "description": "Multi-layer silicone gasket mount with PBT double-shot keycaps in crisp white, rose, and cobalt blue. Supports QMK/VIA remapping and 4000mAh battery.",
            "price": Decimal("9499.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 40,
            "image_url": "images/products/hm-mech-keyboard.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "Dock Matrix 12-in-1 Thunderbolt Hub",
            "sku": "HM-WRK-004",
            "brand": "HAYA Forge",
            "short_description": "Dual 4K60Hz HDMI, 100W PD pass-through, 2.5GbE Ethernet, and SD 4.0 UHS-II.",
            "description": "Turn a single USB-C/Thunderbolt port into a flagship dual-monitor studio with CNC heat-dissipating enclosure and braided cable.",
            "price": Decimal("6499.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 45,
            "image_url": "images/products/hm-ultrabook-hub.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "Noir & Saddle 16\" Tech Leather Tote",
            "sku": "HM-CRY-005",
            "brand": "HAYA Carry",
            "short_description": "Full-grain leather exterior with padded 16-inch laptop sleeve and quick-access organizer.",
            "description": "Designed for daily studio commutes and weekend flights. Includes reinforced stitching, magnetic clasp, and modular cable pouch.",
            "price": Decimal("4999.00"),
            "discount_percentage": Decimal("18.00"),
            "stock": 28,
            "image_url": "images/products/hm-leather-tote.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": False,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "Aero Shell 3L Waterproof Jacket",
            "sku": "HM-APR-006",
            "brand": "HAYA Studio",
            "short_description": "20,000mm breathable storm membrane with articulated sleeves and sealed seams.",
            "description": "Crisp white, royal blue, and rose-red 3-layer shell engineered for sudden downpours without overheating.",
            "price": Decimal("7999.00"),
            "discount_percentage": Decimal("25.00"),
            "stock": 18,
            "image_url": "images/products/hm-minimal-jacket.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Smart Living",
            "name": "Halo Monitor Light Bar Pro",
            "sku": "HM-SMH-007",
            "brand": "HAYA Living",
            "short_description": "Asymmetric anti-glare optics with wireless rotary dimmer and CRI 97+ LEDs.",
            "description": "Eliminates screen reflections while illuminating your desk surface evenly from warm 2700K to crisp 6500K.",
            "price": Decimal("3899.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 55,
            "image_url": "images/products/hm-desk-lamp.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Smart Living",
            "name": "Brew One Precision Espresso Maker",
            "sku": "HM-SMH-008",
            "brand": "HAYA Living",
            "short_description": "15-bar pressure extraction with thermal block heater and steam wand.",
            "description": "Compact countertop espresso brewer delivering rich crema, micro-foam milk texture, and single-degree temperature stability.",
            "price": Decimal("11999.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 15,
            "image_url": "images/products/hm-espresso-brew.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "Viper Zero 8K Magnesium Mouse",
            "sku": "HM-WRK-009",
            "brand": "HAYA Forge",
            "short_description": "49g ultra-light shell, PAW3950 sensor, and 8000Hz wireless polling.",
            "description": "Built for zero-latency tracking and crisp optical micro-switches rated for 90 million clicks in Pearl White, Cobalt & Crimson.",
            "price": Decimal("6999.00"),
            "discount_percentage": Decimal("14.00"),
            "stock": 36,
            "image_url": "images/products/hm-gaming-mouse.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Audio & Acoustics",
            "name": "Sonic Broadcast XLR/USB Mic",
            "sku": "HM-AUD-010",
            "brand": "HAYA Audio",
            "short_description": "Supercardioid dynamic capsule with onboard DSP limiter and mute ring.",
            "description": "Studio broadcast vocals with natural ambient noise rejection over USB-C 24-bit/96kHz or balanced XLR.",
            "price": Decimal("8499.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 22,
            "image_url": "images/products/hm-studio-mic.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "Volt Knit Carbon Runners",
            "sku": "HM-FTW-011",
            "brand": "HAYA Studio",
            "short_description": "Nitrogen-infused midsole with breathable upper for city runs.",
            "description": "Responsive energy return for city sprints and all-day standing desks with high-abrasion outsole.",
            "price": Decimal("5999.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 29,
            "image_url": "images/products/hm-sneaker-volt.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Power & Charging",
            "name": "Titan 140W GaN Power Bank (24,000mAh)",
            "sku": "HM-PWR-012",
            "brand": "HAYA Power",
            "short_description": "Airline-safe 24,000mAh capacity with dual 140W USB-C PD ports.",
            "description": "Fast-charge a 16-inch laptop, tablet, and smartphone simultaneously with intelligent thermal protection.",
            "price": Decimal("5499.00"),
            "discount_percentage": Decimal("16.00"),
            "stock": 50,
            "image_url": "images/products/hm-powerbank-140w.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },

        # --- 28 Additional Real-World Accessory Products (Total = 40) ---
        {
            "category": "Audio & Acoustics",
            "name": "AirPulse True Wireless ANC Earbuds",
            "sku": "HM-AUD-013",
            "brand": "HAYA Audio",
            "short_description": "LDAC hi-res wireless earbuds with 36h charging case and IPX5 sweat resistance.",
            "description": "Custom 11mm coaxial drivers deliver studio clarity in a pocketable rose-accented charging pebble.",
            "price": Decimal("4999.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 60,
            "image_url": "images/products/hm-earbuds-pro.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Audio & Acoustics",
            "name": "BoomBox Mini 360° Bluetooth Speaker",
            "sku": "HM-AUD-014",
            "brand": "HAYA Audio",
            "short_description": "30W omnidirectional sound with IP67 waterproof fabric shell and 18h playtime.",
            "description": "Dual passive bass radiators pump crisp room-filling audio outdoors or on your work desk.",
            "price": Decimal("4299.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 42,
            "image_url": "images/products/hm-bt-speaker.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Audio & Acoustics",
            "name": "HAYA DAC-X2 Balanced Headphone Amp",
            "sku": "HM-AUD-015",
            "brand": "HAYA Audio",
            "short_description": "ESS Sabre 32-bit DAC with 4.4mm balanced and 6.35mm studio headphone outputs.",
            "description": "Drives 600-ohm audiophile headphones effortlessly with ultra-low distortion.",
            "price": Decimal("10999.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 18,
            "image_url": "images/products/hm-dac-amp.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Audio & Acoustics",
            "name": "Reference 4 Studio Monitor Pair",
            "sku": "HM-AUD-016",
            "brand": "HAYA Audio",
            "short_description": "Active 80W Kevlar-cone nearfield studio monitors with Bluetooth 5.3.",
            "description": "Flat acoustic response engineered for music producers, video editors, and hi-fi listeners.",
            "price": Decimal("16499.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 14,
            "image_url": "images/products/hm-studio-monitors.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": False,
        },
        {
            "category": "Wearables & Tech",
            "name": "Stride AMOLED Fitness Band",
            "sku": "HM-WRB-017",
            "brand": "HAYA Wear",
            "short_description": "Featherweight 18g tracker with 21-day battery and continuous SpO2 monitoring.",
            "description": "Tracks daily steps, heart rate zones, and sleep stages without bulky wrist weight.",
            "price": Decimal("2999.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 75,
            "image_url": "images/products/hm-fitness-band.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Wearables & Tech",
            "name": "Aura Smart Titanium Health Ring",
            "sku": "HM-WRB-018",
            "brand": "HAYA Wear",
            "short_description": "Screen-free 24/7 readiness, temperature, and sleep sensor in brushed titanium.",
            "description": "Waterproof to 100m with a 7-day battery and magnetic charging dock.",
            "price": Decimal("13999.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 25,
            "image_url": "images/products/hm-smart-ring.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Wearables & Tech",
            "name": "Vision XR Spatial Display Glasses",
            "sku": "HM-WRB-019",
            "brand": "HAYA Wear",
            "short_description": "130-inch virtual 120Hz Micro-OLED screen via single USB-C cable.",
            "description": "Plug into your laptop, console, or phone for a private cinema experience anywhere.",
            "price": Decimal("24999.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 12,
            "image_url": "images/products/hm-vr-glasses.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "Wool & Vegan Leather Desk Mat XL",
            "sku": "HM-WRK-020",
            "brand": "HAYA Forge",
            "short_description": "900x400mm smooth glide desk pad with stitched edges and anti-slip base.",
            "description": "Frames your keyboard and mouse cleanly while protecting hardwood and glass desks.",
            "price": Decimal("1799.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 90,
            "image_url": "images/products/hm-desk-mat.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "StreamCam 4K Auto-Focus Webcam",
            "sku": "HM-WRK-021",
            "brand": "HAYA Forge",
            "short_description": "Sony STARVIS sensor, 4K30fps HDR video, dual stereo mics, and privacy shutter.",
            "description": "Crisp low-light video calls and streaming with magnetic monitor mount.",
            "price": Decimal("6499.00"),
            "discount_percentage": Decimal("18.00"),
            "stock": 33,
            "image_url": "images/products/hm-webcam-4k.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "AeroRise Aluminum Laptop Stand",
            "sku": "HM-WRK-022",
            "brand": "HAYA Forge",
            "short_description": "Ergonomic 6-angle foldable aluminum riser supporting up to 17-inch laptops.",
            "description": "Elevates your screen to eye level while maximizing airflow underneath.",
            "price": Decimal("2199.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 65,
            "image_url": "images/products/hm-laptop-stand.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": False,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "SwiftDrive 2TB NVMe Portable SSD",
            "sku": "HM-WRK-023",
            "brand": "HAYA Forge",
            "short_description": "2000MB/s USB 3.2 Gen 2x2 aluminum pocket SSD with IP65 rugged shell.",
            "description": "Edit 4K ProRes footage directly off the drive with AES-256 hardware encryption.",
            "price": Decimal("13499.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 30,
            "image_url": "images/products/hm-nvme-ssd.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Workstation & Peripherals",
            "name": "Glide Pro Gas-Spring Monitor Arm",
            "sku": "HM-WRK-024",
            "brand": "HAYA Forge",
            "short_description": "Supports 17\" to 38\" ultrawide monitors up to 12kg with hidden cable routing.",
            "description": "Reclaim desk space with effortless 360-degree tilt, swivel, and height adjustment.",
            "price": Decimal("4499.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 28,
            "image_url": "images/products/hm-monitor-arm.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Power & Charging",
            "name": "VoltGaN 100W 4-Port Wall Charger",
            "sku": "HM-PWR-025",
            "brand": "HAYA Power",
            "short_description": "Compact GaN III charger with 3x USB-C PD and 1x USB-A Quick Charge.",
            "description": "Replaces four bulky bricks—powers your laptop, tablet, phone, and earbuds from one outlet.",
            "price": Decimal("3299.00"),
            "discount_percentage": Decimal("18.00"),
            "stock": 70,
            "image_url": "images/products/hm-gan-charger.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Power & Charging",
            "name": "MagDock 3-in-1 Qi2 Wireless Station",
            "sku": "HM-PWR-026",
            "brand": "HAYA Power",
            "short_description": "15W magnetic fast charging for phone, smartwatch, and wireless earbuds.",
            "description": "Weighted white-and-rose aluminum stand keeps your nightstand clutter-free.",
            "price": Decimal("4599.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 44,
            "image_url": "images/products/hm-magsafe-pad.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Power & Charging",
            "name": "Kevlar-Braided 240W USB-C Cable (2m)",
            "sku": "HM-PWR-027",
            "brand": "HAYA Power",
            "short_description": "E-Marker chip 240W PD 3.1 braided nylon cable tested for 30,000 bends.",
            "description": "Tangle-free everyday charging cable with anodized aluminum strain relief.",
            "price": Decimal("899.00"),
            "discount_percentage": Decimal("10.00"),
            "stock": 140,
            "image_url": "images/products/hm-braided-cable.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": False,
        },
        {
            "category": "Power & Charging",
            "name": "SurgeGuard 65W Desktop Power Strip",
            "sku": "HM-PWR-028",
            "brand": "HAYA Power",
            "short_description": "4 AC surge-protected outlets + 2 USB-C 65W GaN ports with master switch.",
            "description": "Protects studio workstations from voltage spikes while delivering fast USB-C charging.",
            "price": Decimal("2799.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 48,
            "image_url": "images/products/hm-surge-strip.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Mobile & Tablet Accessories",
            "name": "Aramid Armor MagSafe Phone Case",
            "sku": "HM-MOB-029",
            "brand": "HAYA Mobile",
            "short_description": "1.2mm aerospace aramid fiber weave with integrated N52 magnetic ring.",
            "description": "Ultra-slim tactile protection with raised anodized camera bezel.",
            "price": Decimal("1999.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 85,
            "image_url": "images/products/hm-phone-case.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Mobile & Tablet Accessories",
            "name": "Origami Magnetic Tablet Folio Stand",
            "sku": "HM-MOB-030",
            "brand": "HAYA Mobile",
            "short_description": "Multi-angle origami cover with microfiber lining and magnetic stylus clasp.",
            "description": "Switches seamlessly between sketching, typing, and portrait reading angles.",
            "price": Decimal("2499.00"),
            "discount_percentage": Decimal("12.00"),
            "stock": 52,
            "image_url": "images/products/hm-tablet-folio.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": False,
        },
        {
            "category": "Mobile & Tablet Accessories",
            "name": "Precision Tilt Wireless Stylus Pen",
            "sku": "HM-MOB-031",
            "brand": "HAYA Mobile",
            "short_description": "Palm-rejection, tilt shading, magnetic attachment, and 15h USB-C battery.",
            "description": "Pixel-accurate 1.5mm POM nib for digital note-taking and illustration.",
            "price": Decimal("2899.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 40,
            "image_url": "images/products/hm-stylus-pen.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Camera & Creator Gear",
            "name": "Lumina 12\" Bi-Color Studio Ring Light",
            "sku": "HM-CAM-032",
            "brand": "HAYA Creator",
            "short_description": "CRI 96+ 3000K-6500K stepless dimming with extendable tripod and phone holder.",
            "description": "Flattering shadow-free illumination for reels, product photography, and video meetings.",
            "price": Decimal("2699.00"),
            "discount_percentage": Decimal("18.00"),
            "stock": 46,
            "image_url": "images/products/hm-ring-light.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Camera & Creator Gear",
            "name": "Apex Carbon Fiber Travel Tripod",
            "sku": "HM-CAM-033",
            "brand": "HAYA Creator",
            "short_description": "1.1kg 8-layer carbon legs extending to 165cm with 360° Arca-Swiss ball head.",
            "description": "Folds down to 39cm for carry-on backpacks while holding 12kg DSLR rigs rock steady.",
            "price": Decimal("7499.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 20,
            "image_url": "images/products/hm-tripod-carbon.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Camera & Creator Gear",
            "name": "Summit 4K60 Waterproof Action Cam",
            "sku": "HM-CAM-034",
            "brand": "HAYA Creator",
            "short_description": "Dual color screens, horizon-lock stabilization, and 10m waterproof body.",
            "description": "Capture crisp adventure POV footage with HyperSmooth electronic stabilization.",
            "price": Decimal("15999.00"),
            "discount_percentage": Decimal("14.00"),
            "stock": 19,
            "image_url": "images/products/hm-action-cam.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Camera & Creator Gear",
            "name": "SteadyAxis 3-Axis Foldable Gimbal",
            "sku": "HM-CAM-035",
            "brand": "HAYA Creator",
            "short_description": "AI face tracking, built-in extension rod, and 12-hour battery for smartphones.",
            "description": "Pocket-sized motorized stabilizer for cinematic walking shots and timelapses.",
            "price": Decimal("6799.00"),
            "discount_percentage": Decimal("16.00"),
            "stock": 26,
            "image_url": "images/products/hm-gimbal-pro.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "Metro Transit 24L Tech Backpack",
            "sku": "HM-CRY-036",
            "brand": "HAYA Carry",
            "short_description": "Clamshell weatherproof commuter pack with luggage pass-through & RFID pocket.",
            "description": "Breathable contoured back panel with dedicated padded laptop and tablet compartments.",
            "price": Decimal("5499.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 38,
            "image_url": "images/products/hm-backpack-tech.jpg",
            "is_featured": True,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "CrossCity Minimalist EDC Sling Bag",
            "sku": "HM-CRY-037",
            "brand": "HAYA Carry",
            "short_description": "4.5L water-repellent ripstop sling with magnetic buckle and tablet divider.",
            "description": "Keeps camera, power bank, passport, and sunglasses organized on city commutes.",
            "price": Decimal("2599.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 62,
            "image_url": "images/products/hm-sling-bag.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": True,
        },
        {
            "category": "Urban Apparel & Carry",
            "name": "Polarized Titanium Sun Eyewear",
            "sku": "HM-APR-038",
            "brand": "HAYA Studio",
            "short_description": "UV400 anti-reflective polarized lenses with ultra-light titanium hinges.",
            "description": "Eliminates harsh road glare with crisp color contrast and hard travel case.",
            "price": Decimal("3199.00"),
            "discount_percentage": Decimal("18.00"),
            "stock": 44,
            "image_url": "images/products/hm-sunglasses-uv.jpg",
            "is_featured": False,
            "is_trending": False,
            "is_new_arrival": True,
        },
        {
            "category": "Smart Living",
            "name": "PulseFit Smart Body Composition Scale",
            "sku": "HM-SMH-039",
            "brand": "HAYA Living",
            "short_description": "Tempered ITO glass scale measuring 13 body metrics via Bluetooth app sync.",
            "description": "High-precision strain-gauge sensors track weight, BMI, muscle mass, and hydration.",
            "price": Decimal("2399.00"),
            "discount_percentage": Decimal("20.00"),
            "stock": 55,
            "image_url": "images/products/hm-smart-scale.jpg",
            "is_featured": False,
            "is_trending": True,
            "is_new_arrival": False,
        },
        {
            "category": "Smart Living",
            "name": "PureAir True HEPA-13 Desk Purifier",
            "sku": "HM-SMH-040",
            "brand": "HAYA Living",
            "short_description": "360° H13 HEPA + activated carbon filter removing 99.97% dust & allergens.",
            "description": "Whisper-quiet 22dB sleep mode and real-time PM2.5 air quality ring indicator.",
            "price": Decimal("6999.00"),
            "discount_percentage": Decimal("15.00"),
            "stock": 27,
            "image_url": "images/products/hm-air-purifier.jpg",
            "is_featured": True,
            "is_trending": False,
            "is_new_arrival": True,
        },
    ]

    seeded_products: list[Product] = []
    for idx, p in enumerate(products_data, start=1):
        cat = categories_map[p["category"]]
        existing_prod = Product.query.filter_by(sku=p["sku"]).first()
        if existing_prod:
            # Keep image path updated to real-world .jpg
            existing_prod.image_url = p["image_url"]
            existing_prod.category_id = cat.id
            seeded_products.append(existing_prod)
            continue

        base_slug = slugify(p["name"])
        slug = base_slug
        counter = 1
        while Product.query.filter_by(slug=slug).first():
            slug = f"{base_slug}-{counter}"
            counter += 1

        prod = Product(
            category_id=cat.id,
            name=p["name"],
            slug=slug,
            sku=p["sku"],
            brand=p["brand"],
            short_description=p["short_description"],
            description=p["description"],
            price=p["price"],
            discount_percentage=p["discount_percentage"],
            stock=p["stock"],
            image_url=p["image_url"],
            is_featured=p["is_featured"],
            is_trending=p["is_trending"],
            is_new_arrival=p["is_new_arrival"],
            is_active=True,
            rating_avg=Decimal("4.80") if idx % 2 == 0 else Decimal("4.90"),
            review_count=1,
        )
        db.session.add(prod)
        seeded_products.append(prod)
    db.session.flush()

    # Seed initial reviews if none exist
    if Review.query.count() == 0 and demo_user and seeded_products:
        sample_reviews = [
            (0, 5, "Reference-grade clarity and deep ANC", "Blocks out cabin and metro noise effortlessly. Build feels flagship."),
            (1, 5, "Titanium frame looks razor sharp", "Battery easily lasts 12+ days with GPS runs and notifications."),
            (2, 5, "Best gasket feel under 10k", "Zero ping, creamy tactile switches right out of the box."),
            (6, 4, "Zero screen glare at night", "The wireless puck dimmer is super intuitive on my setup."),
            (11, 5, "Powers my laptop at full speed", "Fast 140W charging is genuinely useful during travel."),
        ]
        for prod_idx, rating, title, comment in sample_reviews:
            if prod_idx < len(seeded_products):
                prod = seeded_products[prod_idx]
                db.session.add(
                    Review(
                        product_id=prod.id,
                        user_id=demo_user.id,
                        rating=rating,
                        title=title,
                        comment=comment,
                        is_verified_purchase=True,
                    )
                )
                prod.recalculate_rating()

    # 5. Seed Coupons
    coupon_specs = [
        ("HAYA10", "Welcome offer: 10% off sitewide", Decimal("10.00"), Decimal("999.00"), Decimal("1500.00"), 90, 500),
        ("ELECTRIC20", "Flash Cyber Drop: 20% off orders above ₹4,999", Decimal("20.00"), Decimal("4999.00"), Decimal("3000.00"), 60, 200),
        ("VIP15", "HAYA Insider 15% discount", Decimal("15.00"), Decimal("1999.00"), Decimal("2000.00"), 120, 300),
    ]
    for code, desc, pct, min_amt, max_disc, days, limit in coupon_specs:
        if not Coupon.query.filter_by(code=code).first():
            db.session.add(
                Coupon(
                    code=code,
                    description=desc,
                    discount_percentage=pct,
                    min_order_amount=min_amt,
                    max_discount_amount=max_disc,
                    expiry_date=utcnow() + timedelta(days=days),
                    usage_limit=limit,
                    used_count=0,
                    is_active=True,
                )
            )

    # 6. Seed historical delivered sample order if empty
    if Order.query.count() == 0 and demo_user:
        first_prod = Product.query.order_by(Product.id.asc()).first()
        second_prod = Product.query.order_by(Product.id.desc()).first()
        if first_prod and second_prod:
            sub = first_prod.final_price + second_prod.final_price
            tax = (sub * Decimal("0.18")).quantize(Decimal("0.01"))
            total = sub + tax
            sample_order = Order(
                order_number="HM-20260001",
                user_id=demo_user.id,
                shipping_name=demo_user.full_name,
                shipping_phone=demo_user.phone,
                shipping_email=demo_user.email,
                shipping_address="402 Rose Boulevard, Indiranagar, 100 Feet Road",
                shipping_city="Bengaluru",
                shipping_state="Karnataka",
                shipping_postal_code="560038",
                shipping_country="India",
                subtotal=sub,
                discount_amount=Decimal("0.00"),
                shipping_fee=Decimal("0.00"),
                tax_amount=tax,
                total_amount=total,
                status="Delivered",
                payment_method="RAZORPAY",
                payment_status="Paid",
                created_at=utcnow() - timedelta(days=5),
            )
            db.session.add(sample_order)
            db.session.flush()

            for p in (first_prod, second_prod):
                db.session.add(
                    OrderItem(
                        order_id=sample_order.id,
                        product_id=p.id,
                        product_name=p.name,
                        product_image=p.image_url,
                        unit_price=p.price,
                        discount_percentage=p.discount_percentage,
                        discounted_price=p.final_price,
                        quantity=1,
                        line_total=p.final_price,
                    )
                )

            db.session.add(
                Payment(
                    order_id=sample_order.id,
                    user_id=demo_user.id,
                    payment_gateway="razorpay",
                    razorpay_order_id="order_seed_hm_0001",
                    razorpay_payment_id="pay_seed_hm_0001",
                    razorpay_signature="verified_seed_signature",
                    amount=total,
                    currency="INR",
                    status="Captured",
                    paid_at=utcnow() - timedelta(days=5),
                )
            )

    db.session.commit()
