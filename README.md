# HEALTHCARE-POS-REORDER-PORTAL
# 🏥 Healthcare Multi-Branch POS Stock Reorder Analytics Portal

An end-to-end **Healthcare Multi-Branch POS Stock Reorder Analytics Portal** built with **Amazon S3**, **Amazon Athena**, **Amazon SNS**, and **Streamlit**. The portal provides automated data quality auditing, stock health classification, dynamic reorder quantity planning, multi-tab interactive visualizations, geo & matrix mapping, and real-time SNS email alerting.

---

## 📌 Project Overview & Architecture

1. **Data Storage & Query Layer (Amazon S3 & Amazon Athena)**:
   - Raw POS transaction data (`healthcare_pos_200rows.csv`) is stored in Amazon S3 and queried via Amazon Athena (`healthcare_pos_db` using `pos_stock_raw` and `pos_stock_reorder_view`).
   - Also supports direct CSV loading and optional CSV file upload inside the Streamlit interface.

2. **Alerting & Notification Layer (Amazon SNS)**:
   - Configured SNS topic (`healthcare-pos-reorder-alerts`) in region `ap-southeast-2` with confirmed email subscription.
   - Supports publishing stock reorder alerts directly from the dashboard via `boto3` (handling both Standard and FIFO topic requirements such as `MessageGroupId`).

3. **Analytics & Visualization Layer (Streamlit + Plotly + Pandas)**:
   - High-contrast **Black & Red** outer spotlight backdrop paired with vibrant contrast KPI cards, charts, and interactive tables.
   - Multi-tab workspace covering visual analytics, geo/matrix maps, reorder planning & SNS dispatch, branch/SKU summaries, and data quality auditing.

---

## ✨ Key Features

- **Data Quality & Anomaly Audit**:
  - Identifies missing/null or blank values in critical fields (`invoice_id`, `branch_id`, `sku`, `units_sold`, `stock_on_hand`).
  - Detects duplicate `invoice_id` records (`duplicate_count > 1`) and deduplicates clean records while retaining the latest timestamp entry.
- **Stock Health & Reorder Planning**:
  - Classifies stock levels into:
    - `CRITICAL_REORDER` (`stock_on_hand <= 15`)
    - `LOW_STOCK` (`16 <= stock_on_hand <= 30`)
    - `HEALTHY` (`stock_on_hand > 30`)
  - Calculates `suggested_reorder_qty` against a target stock level of `40` for low and critical items.
  - Allows editing the alert message, triggering an SNS notification, and exporting the reorder plan as CSV.
- **Interactive Visuals & Maps**:
  - **KPI Summary Cards**: Raw Rows, Clean Records, Null Anomalies, Duplicate Invoices, Critical Reorder, Low Stock Items, Total Revenue, and Net Profit.
  - **Charts & Maps**: Stock Status Donut Chart, Branch-wise Stock Status Grouped Bar Chart, Lowest Stock SKUs, Top Selling SKUs, Revenue vs. Profit by Branch, Daily Units Sold Trend, Branch Geo Map, Branch × SKU Stock Heatmap, and Stock on Hand vs. Units Sold Scatter Plot.
  - **Sidebar Filters & Search**: Filter by Branch, Stock Status, Product SKU, or search by Invoice ID, SKU, or Branch.

---

## 🛠️ Tech Stack

- **Cloud Services**: Amazon S3, Amazon Athena (`healthcare_pos_db`), Amazon SNS (`healthcare-pos-reorder-alerts`, Region: `ap-southeast-2`)
- **Programming & Analytics**: Python, Pandas, Boto3
- **Visualization & UI**: Streamlit, Plotly Express
- **Version Control & Hosting**: Git, GitHub, Streamlit Community Cloud

---

## 📁 Folder Structure

```text
healthcare_pos_reorder/
├── dashboard/
│   └── app.py
├── data/
│   └── healthcare_pos_200rows.csv
├── requirements.txt
└── README.md
