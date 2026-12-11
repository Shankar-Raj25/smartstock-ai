import math
from datetime import date, timedelta
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestRegressor, IsolationForest
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Product, Supplier, DailySalesHistory

FEATURE_COLS = [
    "day_of_week",
    "is_weekend",
    "is_promo",
    "lag_1",
    "lag_7",
    "rolling_7d_avg",
]

FEATURE_LABELS = {
    "day_of_week": "Day-of-week pattern",
    "is_weekend": "Weekend demand surge",
    "is_promo": "Promotional uplift",
    "lag_1": "Yesterday's sales momentum",
    "lag_7": "Last week same-day trend",
    "rolling_7d_avg": "7-day moving average velocity",
}


def build_product_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("sale_date").copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["day_of_week"] = df["sale_date"].dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["lag_1"] = df["units_sold"].shift(1).bfill()
    df["lag_7"] = df["units_sold"].shift(7).bfill()
    df["rolling_7d_avg"] = df["units_sold"].rolling(7, min_periods=1).mean()
    return df


def analyze_inventory_intelligence(db: Session) -> list[dict]:
    products = db.query(Product).all()
    results = []

    for p in products:
        rows = (
            db.query(DailySalesHistory)
            .filter(DailySalesHistory.product_id == p.product_id)
            .order_by(DailySalesHistory.sale_date.asc())
            .all()
        )
        if len(rows) < 14:
            continue

        df = pd.DataFrame(
            [
                {
                    "sale_date": r.sale_date,
                    "units_sold": r.units_sold,
                    "is_promo": r.is_promo,
                }
                for r in rows
            ]
        )
        feat_df = build_product_features(df)

        X = feat_df[FEATURE_COLS].values
        y = feat_df["units_sold"].values

        # 1. Train Scikit-learn RandomForestRegressor
        model = RandomForestRegressor(n_estimators=80, max_depth=6, random_state=42)
        model.fit(X, y)

        # 2. Forecast next 7 days
        last_row = feat_df.iloc[-1]
        recent_7 = list(feat_df["units_sold"].tail(7).values)
        today = date.today()
        daily_preds = []
        future_X_rows = []

        for d in range(1, 8):
            f_date = today + timedelta(days=d)
            dow = f_date.weekday()
            row_vec = [
                dow,
                1 if dow >= 5 else 0,
                0,
                recent_7[-1],
                recent_7[0] if len(recent_7) >= 7 else recent_7[-1],
                float(np.mean(recent_7[-7:])),
            ]
            future_X_rows.append(row_vec)
            pred = max(0.0, float(model.predict([row_vec])[0]))
            daily_preds.append(pred)
            recent_7.append(pred)
            recent_7.pop(0)

        predicted_7d_demand = round(sum(daily_preds), 1)
        avg_daily_demand = max(predicted_7d_demand / 7.0, 0.1)

        # 3. SHAP Explainability for tomorrow's forecast
        explainer = shap.TreeExplainer(model)
        shap_vals = np.asarray(explainer.shap_values(np.array([future_X_rows[0]])))[0]
        top_idx = np.argsort(np.abs(shap_vals))[::-1][:2]
        shap_reasons = [
            f"{FEATURE_LABELS[FEATURE_COLS[i]]} ({shap_vals[i]:+.2f} units/day)"
            for i in top_idx
        ]

        # 4. Supply-Chain Optimization (Dynamic ROP & EOQ)
        lead_time = p.supplier.avg_lead_time_days if p.supplier else 3
        dynamic_rop = math.ceil(avg_daily_demand * lead_time + p.safety_stock)
        annual_demand = avg_daily_demand * 365
        holding_cost = max(float(p.cost_price) * 0.20, 1.0)
        eoq = math.ceil(math.sqrt((2 * annual_demand * 500.0) / holding_cost))
        days_of_supply = round(p.stock_qty / avg_daily_demand, 1)

        if p.stock_qty <= p.safety_stock:
            risk = "CRITICAL"
            action = f"Auto-Reorder {eoq} units immediately"
        elif p.stock_qty <= dynamic_rop:
            risk = "HIGH"
            action = f"Trigger PO for {eoq} units"
        elif days_of_supply > 45:
            risk = "OVERSTOCK"
            action = "Apply 15% clearance markdown"
        else:
            risk = "HEALTHY"
            action = "No action needed"

        results.append(
            {
                "product_id": p.product_id,
                "sku": p.sku,
                "name": p.name,
                "current_stock": p.stock_qty,
                "predicted_7d_demand": predicted_7d_demand,
                "dynamic_rop": dynamic_rop,
                "recommended_eoq": eoq,
                "days_of_supply": days_of_supply,
                "risk_level": risk,
                "recommended_action": action,
                "shap_drivers": shap_reasons,
            }
        )

    return results


def detect_order_anomaly(db: Session, product_id: int, order_qty: int) -> bool:
    rows = (
        db.query(DailySalesHistory.units_sold)
        .filter(DailySalesHistory.product_id == product_id)
        .all()
    )
    if len(rows) < 15:
        return order_qty > 50

    counts = np.array([[r[0]] for r in rows])
    iso = IsolationForest(contamination=0.03, random_state=42)
    iso.fit(counts)
    pred = iso.predict([[order_qty]])[0]
    return bool(pred == -1 and order_qty > float(np.percentile(counts, 95)))


if __name__ == "__main__":
    session = SessionLocal()
    try:
        insights = analyze_inventory_intelligence(session)
        for item in insights:
            print(
                f"{item['sku']} | Stock: {item['current_stock']} | 7d Forecast: {item['predicted_7d_demand']} "
                f"| ROP: {item['dynamic_rop']} | Risk: {item['risk_level']} | SHAP: {item['shap_drivers'][0]}"
            )
    finally:
        session.close()