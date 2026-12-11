# 📦 SmartStock AI — Concurrency-Safe E-Commerce & Explainable Supply-Chain Platform

An intelligent, 3-role (**Customer, Admin, Supplier**) online inventory and e-commerce platform built with **FastAPI**, **MySQL**, **Scikit-learn**, **SHAP**, and **Streamlit**. Designed to prevent checkout race conditions, forecast SKU demand, and automate supplier restocking with explainable AI insights.

## 🚀 Key Engineering & AI Features

- **Concurrency-Safe ACID Checkout:** Uses MySQL row-level locking (`SELECT ... FOR UPDATE`) inside database transactions to eliminate overselling under concurrent traffic (verified via multi-threaded `pytest` suite).
- **ML Demand Forecasting & Optimization:** Trains a **Scikit-learn** `RandomForestRegressor` on historical daily sales to predict 7-day SKU demand and dynamically compute **Reorder Points (ROP)** and **Economic Order Quantities (EOQ)**.
- **Explainable AI (SHAP):** Uses `shap.TreeExplainer` to surface human-readable demand drivers (e.g., 7-day velocity, promotional uplift, weekend surges) on the Admin dashboard.
- **Anomaly Detection & Audit Trail:** Flags abnormal bulk orders using `IsolationForest` and maintains an immutable inventory ledger via a MySQL `AFTER UPDATE` trigger (`stock_audit_logs`).
- **Role-Based Access Control (RBAC):** JWT authentication separating Customer Storefront, Admin AI Command Center, and Supplier Purchase Order Portal.

## 🛠️ Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, SQLAlchemy, JWT (`python-jose`), `bcrypt`
- **Database:** MySQL 8.0 (Normalized 3NF Schema, Foreign Keys, Indexes, Triggers)
- **Machine Learning:** Scikit-learn (`RandomForestRegressor`, `IsolationForest`), SHAP, Pandas, NumPy
- **Frontend & Testing:** Streamlit, Pytest, FastAPI `TestClient`

## ⚡ Quick Start

1. **Database Setup:** Run `sql/schema.sql` in MySQL Workbench to create `smartstock_db`, tables, and triggers.
2. **Environment Variables:** Configure `.env` with `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`, and `SECRET_KEY`.
3. **Seed Demo Data:**
   ```bash
   python -m app.seed