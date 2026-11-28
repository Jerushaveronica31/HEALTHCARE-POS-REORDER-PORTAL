import os
import boto3
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Healthcare POS Stock Reorder Portal",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEFAULT_CSV_PATH = r"C:\healthcare_pos_reorder\data\healthcare_pos_200rows.csv"
AWS_REGION = "ap-southeast-2"
SNS_TOPIC_NAME = "healthcare-pos-reorder-alerts"

# Black & Red Outer Backdrop + Rich Contrast Inner Cards & Charts
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.25rem;
        padding-bottom: 2.2rem;
        padding-left: 2.2rem;
        padding-right: 2.2rem;
        max-width: 100%;
    }
    .stApp {
        background:
            radial-gradient(circle at 14% 18%, rgba(220, 38, 38, 0.36) 0%, rgba(127, 29, 29, 0.16) 28%, transparent 55%),
            radial-gradient(circle at 86% 78%, rgba(239, 68, 68, 0.28) 0%, rgba(153, 27, 27, 0.12) 32%, transparent 60%),
            linear-gradient(145deg, #000000 0%, #140305 50%, #000000 100%);
        color: #f8fafc;
    }
    [data-testid="stSidebar"] {
        background:
            radial-gradient(circle at 50% 10%, rgba(220, 38, 38, 0.28) 0%, transparent 60%),
            linear-gradient(180deg, #0d0204 0%, #000000 100%);
        border-right: 1px solid rgba(220, 38, 38, 0.35);
    }
    .hero-banner {
        background: linear-gradient(105deg, #09090b 0%, #7f1d1d 48%, #dc2626 100%);
        padding: 22px 28px;
        border-radius: 18px;
        margin-bottom: 20px;
        border: 1px solid rgba(248, 113, 113, 0.45);
        box-shadow: 0 0 34px rgba(220, 38, 38, 0.32);
    }
    .hero-banner h1 {
        margin: 0;
        color: #ffffff;
        font-size: 2rem;
        letter-spacing: 0.2px;
    }
    .hero-banner p {
        margin: 6px 0 0 0;
        color: #fecaca;
        font-size: 0.98rem;
    }
    .kpi-card {
        border-radius: 14px;
        padding: 15px 14px;
        color: #ffffff;
        box-shadow: 0 8px 22px rgba(0, 0, 0, 0.5);
        border: 1px solid rgba(255, 255, 255, 0.18);
        margin-bottom: 10px;
    }
    .kpi-title {
        font-size: 0.76rem;
        opacity: 0.95;
        font-weight: 700;
        letter-spacing: 0.5px;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 800;
        margin-top: 4px;
    }
    .k-cyan { background: linear-gradient(135deg, #0891b2, #22d3ee); }
    .k-emerald { background: linear-gradient(135deg, #059669, #34d399); }
    .k-gold { background: linear-gradient(135deg, #d97706, #fbbf24); }
    .k-violet { background: linear-gradient(135deg, #6d28d9, #a78bfa); }
    .k-coral { background: linear-gradient(135deg, #e11d48, #fb7185); }
    .k-lime { background: linear-gradient(135deg, #4d7c0f, #a3e635); }
    .k-sky { background: linear-gradient(135deg, #1d4ed8, #60a5fa); }
    .k-magenta { background: linear-gradient(135deg, #be185d, #f472b6); }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_and_process_data(csv_source):
    df = pd.read_csv(csv_source)

    num_cols = ["units_sold", "stock_on_hand", "cost_price", "selling_price"]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    null_rows = df[
        df["invoice_id"].isna()
        | (df["invoice_id"].astype(str).str.strip() == "")
        | df["branch_id"].isna()
        | df["sku"].isna()
        | df["units_sold"].isna()
        | df["stock_on_hand"].isna()
    ].copy()

    dup_invoices = df[df["invoice_id"].notna() & (df["invoice_id"].astype(str).str.strip() != "")]
    dup_summary = (
        dup_invoices.groupby("invoice_id")
        .size()
        .reset_index(name="duplicate_count")
    )
    dup_summary = dup_summary[dup_summary["duplicate_count"] > 1]

    clean_df = df.dropna(subset=["invoice_id", "branch_id", "sku", "units_sold", "stock_on_hand"]).copy()
    clean_df = clean_df[clean_df["invoice_id"].astype(str).str.strip() != ""].copy()

    if "timestamp" in clean_df.columns:
        clean_df["parsed_ts"] = pd.to_datetime(clean_df["timestamp"], errors="coerce")
        clean_df = clean_df.sort_values("parsed_ts", ascending=False)
        clean_df["date"] = clean_df["parsed_ts"].dt.date

    clean_df = clean_df.drop_duplicates(subset=["invoice_id"], keep="first").copy()

    if "cost_price" in clean_df.columns and "selling_price" in clean_df.columns:
        clean_df["revenue"] = (clean_df["selling_price"] * clean_df["units_sold"]).round(2)
        clean_df["profit"] = ((clean_df["selling_price"] - clean_df["cost_price"]) * clean_df["units_sold"]).round(2)
    else:
        clean_df["revenue"] = 0.0
        clean_df["profit"] = 0.0

    def get_stock_status(stock):
        if stock <= 15:
            return "CRITICAL_REORDER"
        elif stock <= 30:
            return "LOW_STOCK"
        return "HEALTHY"

    clean_df["stock_status"] = clean_df["stock_on_hand"].apply(get_stock_status)

    target_stock = 40
    clean_df["suggested_reorder_qty"] = clean_df.apply(
        lambda r: max(0, int(target_stock - r["stock_on_hand"]))
        if r["stock_status"] in ("CRITICAL_REORDER", "LOW_STOCK")
        else 0,
        axis=1,
    )

    return df, null_rows, dup_summary, clean_df


def send_sns_alert(topic_name: str, region: str, message: str):
    sns = boto3.client("sns", region_name=region)
    topics = sns.list_topics().get("Topics", [])
    target_arn = None
    for t in topics:
        if t["TopicArn"].endswith(f":{topic_name}"):
            target_arn = t["TopicArn"]
            break

    if not target_arn:
        raise ValueError(f"SNS topic '{topic_name}' not found in region '{region}'.")

    params = {
        "TopicArn": target_arn,
        "Subject": "Healthcare POS Critical Stock Reorder Alert",
        "Message": message,
    }
    if target_arn.endswith(".fifo"):
        params["MessageGroupId"] = "healthcare-pos-reorder"

    return sns.publish(**params)


st.markdown(
    """
    <div class="hero-banner">
        <h1>🏥 Healthcare Multi-Branch POS Stock Reorder Analytics Portal</h1>
        <p>AWS S3 • Amazon Athena • Amazon SNS • Streamlit — Multi-Branch Stock Intelligence, Reorder Planning & Anomaly Audit</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Sidebar Controls
st.sidebar.header("🎛️ Filters & Controls")
uploaded_file = st.sidebar.file_uploader("Upload CSV File (Optional)", type=["csv"])
data_source = uploaded_file if uploaded_file is not None else DEFAULT_CSV_PATH

if not uploaded_file and not os.path.exists(DEFAULT_CSV_PATH):
    st.error(f"Default CSV not found at `{DEFAULT_CSV_PATH}`. Please upload your CSV file.")
    st.stop()

raw_df, null_rows, dup_summary, clean_df = load_and_process_data(data_source)

branches = ["All"] + sorted(clean_df["branch_id"].dropna().unique().tolist())
selected_branch = st.sidebar.selectbox("🏢 Branch", branches)

statuses = ["All", "CRITICAL_REORDER", "LOW_STOCK", "HEALTHY"]
selected_status = st.sidebar.selectbox("📦 Stock Status", statuses)

skus = ["All"] + sorted(clean_df["sku"].dropna().unique().tolist())
selected_sku = st.sidebar.selectbox("💊 Product SKU", skus)

search_text = st.sidebar.text_input("🔎 Search Invoice / SKU / Branch", "")

filtered_df = clean_df.copy()
if selected_branch != "All":
    filtered_df = filtered_df[filtered_df["branch_id"] == selected_branch]
if selected_status != "All":
    filtered_df = filtered_df[filtered_df["stock_status"] == selected_status]
if selected_sku != "All":
    filtered_df = filtered_df[filtered_df["sku"] == selected_sku]
if search_text.strip():
    q = search_text.strip().lower()
    mask = (
        filtered_df["invoice_id"].astype(str).str.lower().str.contains(q, na=False)
        | filtered_df["sku"].astype(str).str.lower().str.contains(q, na=False)
        | filtered_df["branch_id"].astype(str).str.lower().str.contains(q, na=False)
    )
    filtered_df = filtered_df[mask]

# 8 KPI Cards with vibrant contrast colors
crit_count = int((filtered_df["stock_status"] == "CRITICAL_REORDER").sum())
low_count = int((filtered_df["stock_status"] == "LOW_STOCK").sum())
total_rev = filtered_df["revenue"].sum()
total_prof = filtered_df["profit"].sum()

k1, k2, k3, k4 = st.columns(4)
k1.markdown(
    f'<div class="kpi-card k-cyan"><div class="kpi-title">RAW ROWS</div><div class="kpi-value">{len(raw_df)}</div></div>',
    unsafe_allow_html=True,
)
k2.markdown(
    f'<div class="kpi-card k-emerald"><div class="kpi-title">CLEAN RECORDS</div><div class="kpi-value">{len(clean_df)}</div></div>',
    unsafe_allow_html=True,
)
k3.markdown(
    f'<div class="kpi-card k-gold"><div class="kpi-title">NULL ANOMALIES</div><div class="kpi-value">{len(null_rows)}</div></div>',
    unsafe_allow_html=True,
)
k4.markdown(
    f'<div class="kpi-card k-violet"><div class="kpi-title">DUPLICATE INVOICES</div><div class="kpi-value">{len(dup_summary)}</div></div>',
    unsafe_allow_html=True,
)

k5, k6, k7, k8 = st.columns(4)
k5.markdown(
    f'<div class="kpi-card k-coral"><div class="kpi-title">CRITICAL REORDER</div><div class="kpi-value">{crit_count}</div></div>',
    unsafe_allow_html=True,
)
k6.markdown(
    f'<div class="kpi-card k-magenta"><div class="kpi-title">LOW STOCK ITEMS</div><div class="kpi-value">{low_count}</div></div>',
    unsafe_allow_html=True,
)
k7.markdown(
    f'<div class="kpi-card k-sky"><div class="kpi-title">TOTAL REVENUE</div><div class="kpi-value">₹{total_rev:,.0f}</div></div>',
    unsafe_allow_html=True,
)
k8.markdown(
    f'<div class="kpi-card k-lime"><div class="kpi-title">NET PROFIT</div><div class="kpi-value">₹{total_prof:,.0f}</div></div>',
    unsafe_allow_html=True,
)

st.markdown("<br>", unsafe_allow_html=True)

status_color_map = {
    "CRITICAL_REORDER": "#fb7185",
    "LOW_STOCK": "#fbbf24",
    "HEALTHY": "#34d399",
}

chart_theme = dict(
    paper_bgcolor="rgba(15, 10, 14, 0.55)",
    plot_bgcolor="rgba(24, 16, 22, 0.45)",
    font_color="#f8fafc",
)

tab1, tab2, tab3, tab4 = st.tabs(
    [
        "📊 Visual Analytics Suite (8 Charts)",
        "🚨 Reorder Planner & SNS Alerts",
        "🏥 Branch & SKU Deep-Dive",
        "🔍 Data Quality & Explorer",
    ]
)

with tab1:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("🍩 Stock Status Share")
        status_counts = filtered_df["stock_status"].value_counts().reset_index()
        status_counts.columns = ["stock_status", "count"]
        fig1 = px.pie(
            status_counts,
            names="stock_status",
            values="count",
            hole=0.55,
            color="stock_status",
            color_discrete_map=status_color_map,
            height=410,
        )
        fig1.update_layout(**chart_theme)
        st.plotly_chart(fig1, use_container_width=True)

    with c2:
        st.subheader("🏢 Branch-wise Stock Status Breakdown")
        branch_status = (
            filtered_df.groupby(["branch_id", "stock_status"], as_index=False)
            .size()
            .rename(columns={"size": "items"})
        )
        fig2 = px.bar(
            branch_status,
            x="branch_id",
            y="items",
            color="stock_status",
            barmode="group",
            text="items",
            color_discrete_map=status_color_map,
            height=410,
        )
        fig2.update_layout(**chart_theme)
        st.plotly_chart(fig2, use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("📉 Lowest Stock SKUs (Urgent Reorder)")
        sku_stock = (
            filtered_df.groupby("sku", as_index=False)["stock_on_hand"]
            .min()
            .sort_values("stock_on_hand", ascending=True)
            .head(10)
        )
        fig3 = px.bar(
            sku_stock,
            x="stock_on_hand",
            y="sku",
            orientation="h",
            color="stock_on_hand",
            color_continuous_scale=["#fb7185", "#fbbf24", "#22d3ee"],
            text="stock_on_hand",
            height=410,
        )
        fig3.update_layout(**chart_theme, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig3, use_container_width=True)

    with c4:
        st.subheader("🔥 Top Selling SKUs (Units Sold)")
        top_sold = (
            filtered_df.groupby("sku", as_index=False)["units_sold"]
            .sum()
            .sort_values("units_sold", ascending=False)
            .head(10)
        )
        fig4 = px.bar(
            top_sold,
            x="units_sold",
            y="sku",
            orientation="h",
            color="units_sold",
            color_continuous_scale=["#a78bfa", "#22d3ee", "#34d399"],
            text="units_sold",
            height=410,
        )
        fig4.update_layout(**chart_theme, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig4, use_container_width=True)

    c5, c6 = st.columns(2)
    with c5:
        st.subheader("💰 Revenue vs. Profit by Branch")
        branch_fin = (
            filtered_df.groupby("branch_id", as_index=False)[["revenue", "profit"]]
            .sum()
            .round(2)
        )
        fig5 = px.bar(
            branch_fin,
            x="branch_id",
            y=["revenue", "profit"],
            barmode="group",
            color_discrete_sequence=["#22d3ee", "#a3e635"],
            height=410,
        )
        fig5.update_layout(**chart_theme)
        st.plotly_chart(fig5, use_container_width=True)

    with c6:
        st.subheader("📈 Daily Units Sold Trend")
        if "date" in filtered_df.columns and filtered_df["date"].notna().any():
            daily_trend = (
                filtered_df.groupby("date", as_index=False)["units_sold"]
                .sum()
                .sort_values("date")
            )
            fig6 = px.area(
                daily_trend,
                x="date",
                y="units_sold",
                markers=True,
                color_discrete_sequence=["#34d399"],
                height=410,
            )
            fig6.update_layout(**chart_theme)
            st.plotly_chart(fig6, use_container_width=True)
        else:
            st.info("No valid date column available for daily trend.")

    c7, c8 = st.columns(2)
    with c7:
        st.subheader("🎯 Stock on Hand vs. Units Sold")
        fig7 = px.scatter(
            filtered_df,
            x="stock_on_hand",
            y="units_sold",
            color="stock_status",
            size="suggested_reorder_qty" if filtered_df["suggested_reorder_qty"].max() > 0 else None,
            hover_data=["branch_id", "sku", "invoice_id"],
            color_discrete_map=status_color_map,
            height=420,
        )
        fig7.update_layout(**chart_theme)
        st.plotly_chart(fig7, use_container_width=True)

    with c8:
        st.subheader("🌡️ Branch × SKU Stock Heatmap")
        pivot_heat = filtered_df.pivot_table(
            index="sku", columns="branch_id", values="stock_on_hand", aggfunc="min"
        ).head(15)
        if not pivot_heat.empty:
            fig8 = px.imshow(
                pivot_heat,
                text_auto=True,
                aspect="auto",
                color_continuous_scale=["#fb7185", "#fbbf24", "#34d399"],
                height=420,
            )
            fig8.update_layout(**chart_theme)
            st.plotly_chart(fig8, use_container_width=True)
        else:
            st.info("Not enough data for heatmap.")

with tab2:
    st.subheader("🚨 Stock Reorder Planner & SNS Notification")
    reorder_df = filtered_df[filtered_df["stock_status"].isin(["CRITICAL_REORDER", "LOW_STOCK"])].sort_values(
        "stock_on_hand", ascending=True
    )

    total_req_qty = int(reorder_df["suggested_reorder_qty"].sum()) if not reorder_df.empty else 0
    st.info(f"📦 Total Suggested Reorder Units (Target Stock = 40): **{total_req_qty}** across **{len(reorder_df)}** low/critical records.")

    default_alert = "\n".join(
        [f"Critical Reorder Alert ({len(reorder_df)} items need attention):"]
        + [
            f"- {r['branch_id']} | {r['sku']} | Stock: {r['stock_on_hand']} | Reorder Qty: {r['suggested_reorder_qty']}"
            for _, r in reorder_df.head(10).iterrows()
        ]
    )
    custom_msg = st.text_area("✉️ SNS Alert Message Preview (Editable)", value=default_alert, height=150)

    act1, act2 = st.columns([1, 1])
    with act1:
        if st.button("📧 Publish Alert to Amazon SNS"):
            try:
                resp = send_sns_alert(SNS_TOPIC_NAME, AWS_REGION, custom_msg)
                st.success(f"SNS Alert sent successfully! Message ID: {resp.get('MessageId')}")
            except Exception as e:
                st.warning(f"SNS publish note: {e}")

    with act2:
        st.download_button(
            label="⬇️ Download Reorder Plan (CSV)",
            data=reorder_df.to_csv(index=False).encode("utf-8"),
            file_name="healthcare_pos_reorder_plan.csv",
            mime="text/csv",
        )

    st.dataframe(reorder_df, use_container_width=True, height=450)

with tab3:
    st.subheader("🏥 Branch & SKU Performance Summary")
    d1, d2 = st.columns(2)
    with d1:
        st.markdown("**Branch Summary**")
        branch_sum = (
            filtered_df.groupby("branch_id", as_index=False)
            .agg(
                invoices=("invoice_id", "count"),
                avg_stock=("stock_on_hand", "mean"),
                units_sold=("units_sold", "sum"),
                revenue=("revenue", "sum"),
                profit=("profit", "sum"),
                reorder_qty=("suggested_reorder_qty", "sum"),
            )
            .round(2)
        )
        st.dataframe(branch_sum, use_container_width=True, height=380)

    with d2:
        st.markdown("**SKU Summary**")
        sku_sum = (
            filtered_df.groupby("sku", as_index=False)
            .agg(
                records=("invoice_id", "count"),
                min_stock=("stock_on_hand", "min"),
                units_sold=("units_sold", "sum"),
                profit=("profit", "sum"),
                reorder_qty=("suggested_reorder_qty", "sum"),
            )
            .round(2)
            .sort_values("min_stock", ascending=True)
        )
        st.dataframe(sku_sum, use_container_width=True, height=380)

with tab4:
    st.subheader("🔍 Data Quality Audit & Filtered Records")
    q1, q2 = st.columns(2)
    with q1:
        st.markdown(f"**Null / Incomplete Rows (`{len(null_rows)}`)**")
        st.dataframe(null_rows, use_container_width=True, height=280)
    with q2:
        st.markdown(f"**Duplicate Invoice IDs (`{len(dup_summary)}`)**")
        st.dataframe(dup_summary, use_container_width=True, height=280)

    st.markdown(f"**Filtered Clean Records (`{len(filtered_df)}`)**")
    st.dataframe(filtered_df, use_container_width=True, height=360)