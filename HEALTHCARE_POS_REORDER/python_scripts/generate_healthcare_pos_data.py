import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

random.seed(42)
np.random.seed(42)

branches = [
    ("CLN_CHN_01", "Chennai Health Hub"),
    ("CLN_CBE_01", "Coimbatore Care Pharmacy"),
    ("CLN_LDN_01", "London Medical Outlet"),
    ("CLN_MNC_01", "Manchester Wellness Store"),
]

healthcare_items = [
    ("MED_001", "Digital Thermometer", 180.0, 290.0),
    ("MED_002", "BP Monitor Cuff", 950.0, 1450.0),
    ("MED_003", "Glucometer Test Strips (50s)", 620.0, 890.0),
    ("MED_004", "Pulse Oximeter", 550.0, 850.0),
    ("MED_005", "N95 Respirator Pack (10s)", 140.0, 240.0),
    ("MED_006", "Sterile Gauze Bandage", 35.0, 65.0),
    ("MED_007", "Antiseptic Solution 500ml", 110.0, 175.0),
    ("MED_008", "Vitamin D3 Capsules", 220.0, 360.0),
    ("MED_009", "Oral Rehydration Salts (ORS)", 20.0, 35.0),
    ("MED_010", "First Aid Adhesive Strips", 45.0, 80.0),
    ("MED_011", "Nebulizer Mask Kit", 160.0, 260.0),
    ("MED_012", "Compression Knee Sleeve", 310.0, 490.0),
]

target_rows = 200
start_date = datetime.now() - timedelta(days=30)
rows = []

for i in range(target_rows):
  branch_id, _ = branches[i % len(branches)]
  sku, _, base_cost, base_sell = healthcare_items[i % len(healthcare_items)]

  cost_price = round(base_cost * random.uniform(0.95, 1.05), 2)
  selling_price = round(base_sell * random.uniform(0.97, 1.05), 2)

  scenario_roll = random.random()
  if scenario_roll < 0.25:
    units_sold = random.randint(6, 15)
    stock_on_hand = random.randint(0, 8)
  elif scenario_roll < 0.40:
    units_sold = 0
    stock_on_hand = random.randint(25, 65)
  else:
    units_sold = random.randint(1, 8)
    stock_on_hand = random.randint(12, 70)

  day_offset = random.randint(0, 29)
  ts = (
      (start_date + timedelta(days=day_offset))
      .replace(
          hour=random.randint(8, 22),
          minute=random.randint(0, 59),
          second=random.randint(0, 59),
      )
      .strftime("%Y-%m-%d %H:%M:%S")
  )

  rows.append({
      "invoice_id": f"RX_{10000 + i}",
      "branch_id": branch_id,
      "sku": sku,
      "units_sold": units_sold,
      "stock_on_hand": stock_on_hand,
      "cost_price": cost_price,
      "selling_price": selling_price,
      "timestamp": ts,
  })

df = pd.DataFrame(rows)

dup_indices = [3, 17, 42, 88, 120]
for idx in dup_indices:
  df.loc[idx, "invoice_id"] = df.loc[idx - 1, "invoice_id"]

df.loc[10, "units_sold"] = np.nan
df.loc[55, "stock_on_hand"] = np.nan
df.loc[104, "units_sold"] = np.nan
df.loc[162, "stock_on_hand"] = np.nan

output_file = r"C:\healthcare_pos_reorder\data\healthcare_pos_200rows.csv"
df.to_csv(output_file, index=False)

print(f"Total rows: {len(df)}")
print(df.head())