CREATE DATABASE IF NOT EXISTS smartstock_db;
USE smartstock_db;

-- 1. Users Table (Customer, Admin, Supplier)
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('customer', 'admin', 'supplier') NOT NULL DEFAULT 'customer',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Suppliers Table (Lead time & reliability tracking)
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNIQUE,
    company_name VARCHAR(120) NOT NULL,
    avg_lead_time_days INT NOT NULL DEFAULT 3,
    reliability_score DECIMAL(4,2) DEFAULT 95.00,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

-- 3. Products Table (Stock, Reorder Point, Cost & Selling Price)
CREATE TABLE IF NOT EXISTS products (
    product_id INT AUTO_INCREMENT PRIMARY KEY,
    sku VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(80) NOT NULL,
    supplier_id INT,
    unit_price DECIMAL(10,2) NOT NULL CHECK (unit_price >= 0),
    cost_price DECIMAL(10,2) NOT NULL CHECK (cost_price >= 0),
    stock_qty INT NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    reorder_point INT NOT NULL DEFAULT 15,
    safety_stock INT NOT NULL DEFAULT 10,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL,
    INDEX idx_category (category),
    INDEX idx_sku (sku)
);

-- 4. Customer Orders
CREATE TABLE IF NOT EXISTS orders (
    order_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    total_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    status ENUM('pending', 'confirmed', 'shipped', 'cancelled', 'flagged_anomaly') DEFAULT 'confirmed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 5. Order Items (Normalized Line Items)
CREATE TABLE IF NOT EXISTS order_items (
    order_item_id INT AUTO_INCREMENT PRIMARY KEY,
    order_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0),
    unit_price DECIMAL(10,2) NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);

-- 6. Auto-Reorder Purchase Orders (Admin / ML -> Supplier)
CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    supplier_id INT NOT NULL,
    order_qty INT NOT NULL CHECK (order_qty > 0),
    status ENUM('requested', 'approved', 'delivered') DEFAULT 'requested',
    triggered_by ENUM('manual', 'ml_auto_reorder') DEFAULT 'ml_auto_reorder',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    delivered_at TIMESTAMP NULL,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE CASCADE
);

-- 7. Immutable Stock Audit Log (Populated by Trigger)
CREATE TABLE IF NOT EXISTS stock_audit_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    old_qty INT NOT NULL,
    new_qty INT NOT NULL,
    delta INT NOT NULL,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);

-- 8. Daily Sales History (For Scikit-learn Demand Forecasting)
CREATE TABLE IF NOT EXISTS daily_sales_history (
    history_id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    sale_date DATE NOT NULL,
    units_sold INT NOT NULL DEFAULT 0,
    is_promo TINYINT(1) NOT NULL DEFAULT 0,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE,
    UNIQUE KEY uq_product_date (product_id, sale_date)
);

-- Trigger: Automatically inserts an audit log entry on every stock update
DROP TRIGGER IF EXISTS trg_after_product_stock_update;
DELIMITER //
CREATE TRIGGER trg_after_product_stock_update
AFTER UPDATE ON products
FOR EACH ROW
BEGIN
    IF OLD.stock_qty <> NEW.stock_qty THEN
        INSERT INTO stock_audit_logs (product_id, old_qty, new_qty, delta)
        VALUES (NEW.product_id, OLD.stock_qty, NEW.stock_qty, NEW.stock_qty - OLD.stock_qty);
    END IF;
END //
DELIMITER ;