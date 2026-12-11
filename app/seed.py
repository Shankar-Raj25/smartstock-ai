from datetime import date, timedelta
import numpy as np
from app.database import SessionLocal
from app.models import User, Supplier, Product, DailySalesHistory
from app.auth import hash_password


def seed_database():
    db = SessionLocal()
    try:
        if db.query(User).first():
            print("Database already seeded! Skipping.")
            return

        # 1. Demo Users (Admin, Supplier, Customer)
        admin = User(
            full_name="Shankar Admin",
            email="admin@smartstock.ai",
            password_hash=hash_password("admin123"),
            role="admin",
        )
        supplier_user = User(
            full_name="Rajesh Distributors",
            email="supplier@smartstock.ai",
            password_hash=hash_password("supplier123"),
            role="supplier",
        )
        customer = User(
            full_name="Aarav Customer",
            email="customer@smartstock.ai",
            password_hash=hash_password("customer123"),
            role="customer",
        )
        db.add_all([admin, supplier_user, customer])
        db.flush()

        # 2. Supplier Profile
        supplier = Supplier(
            user_id=supplier_user.user_id,
            company_name="TechSource India Pvt Ltd",
            avg_lead_time_days=4,
            reliability_score=94.50,
        )
        db.add(supplier)
        db.flush()

        # 3. Products (Mix of healthy, low-stock risk, and slow-moving stock)
        products_data = [
            ("SKU-101", "Wireless Mechanical Keyboard", "Peripherals", 3499.00, 2100.00, 12, 18, 10, 8.5),
            ("SKU-102", "USB-C 65W Fast Charger", "Accessories", 1299.00, 650.00, 9, 25, 12, 14.0),
            ("SKU-103", "Noise Cancelling Earbuds", "Audio", 2499.00, 1350.00, 48, 20, 10, 6.2),
            ("SKU-104", "27-inch 4K IPS Monitor", "Displays", 22999.00, 16500.00, 18, 8, 4, 1.8),
            ("SKU-105", "Ergonomic Vertical Mouse", "Peripherals", 1599.00, 820.00, 75, 10, 5, 1.2),
            ("SKU-106", "Laptop Cooling Pad Pro", "Accessories", 999.00, 480.00, 6, 15, 8, 5.5),
        ]

        rng = np.random.default_rng(42)
        today = date.today()
        created_products = []

        for sku, name, cat, price, cost, stock, rop, safety, base_demand in products_data:
            p = Product(
                sku=sku,
                name=name,
                category=cat,
                supplier_id=supplier.supplier_id,
                unit_price=price,
                cost_price=cost,
                stock_qty=stock,
                reorder_point=rop,
                safety_stock=safety,
            )
            db.add(p)
            db.flush()
            created_products.append((p, base_demand))

        # 4. 90 Days of Daily Sales History per Product (for Scikit-learn)
        sales_rows = []
        for product, base_demand in created_products:
            for days_ago in range(90, 0, -1):
                sale_dt = today - timedelta(days=days_ago)
                is_weekend = 1 if sale_dt.weekday() >= 5 else 0
                is_promo = 1 if rng.random() < 0.15 else 0

                expected = base_demand * (1.35 if is_weekend else 1.0) * (1.45 if is_promo else 1.0)
                units = int(max(0, rng.poisson(expected)))

                sales_rows.append(
                    DailySalesHistory(
                        product_id=product.product_id,
                        sale_date=sale_dt,
                        units_sold=units,
                        is_promo=is_promo,
                    )
                )

        db.bulk_save_objects(sales_rows)
        db.commit()
        print(f"Seeded 3 users, {len(created_products)} products, and {len(sales_rows)} sales history rows!")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()