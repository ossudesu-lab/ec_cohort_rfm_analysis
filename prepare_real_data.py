"""
本物の公開データ（UCI Online Retail）を、分析スクリプトが読める3列に整える。
--------------------------------------------------
イギリスの実在ネット通販の取引データ（約54万行）。
ダウンロードした "Online Retail.xlsx" をこのファイルと同じフォルダに置いて実行する。

出力: ec_orders.csv  (customer_id, order_date, amount)
      → あとは今までと同じ ec_cohort_rfm_analysis.py を実行するだけ。
"""

import pandas as pd

RAW = "Online Retail.xlsx"          # ← ダウンロードしたファイル名。.csvならファイル名を変える

# --- 読み込み（xlsx / csv どちらでも） ---
if RAW.lower().endswith(".xlsx"):
    df = pd.read_excel(RAW)         # openpyxl が必要： python -m pip install openpyxl
else:
    df = pd.read_csv(RAW, encoding="ISO-8859-1")

# 列名のゆれ吸収（Online Retail II は "Customer ID" / "Invoice" / "Price"）
df = df.rename(columns={"Customer ID": "CustomerID", "Invoice": "InvoiceNo", "Price": "UnitPrice"})

# --- データクリーニング（ここが実務で一番大事なパート）---
before = len(df)
df = df.dropna(subset=["CustomerID"])                          # 顧客ID無し → 誰の購入か不明なので除外
df = df[~df["InvoiceNo"].astype(str).str.upper().str.startswith("C")]  # "C"始まり = キャンセル伝票を除外
df = df[df["Quantity"] > 0]                                    # 数量マイナス（返品）を除外
df = df[df["UnitPrice"] > 0]                                   # 価格0以下を除外
print(f"クリーニング: {before}行 → {len(df)}行（{before-len(df)}行を除外）")

# --- 3列に整形 ---
out = pd.DataFrame({
    "customer_id": df["CustomerID"].astype(int),
    "order_date": pd.to_datetime(df["InvoiceDate"]),
    "amount": (df["Quantity"] * df["UnitPrice"]).round().astype(int),  # 金額 = 数量 × 単価
})
out = out.sort_values(["customer_id", "order_date"]).reset_index(drop=True)
out.to_csv("ec_orders.csv", index=False)

print(f"整形完了: {len(out)}行 / {out.customer_id.nunique()}人")
print(f"期間: {out.order_date.min().date()} 〜 {out.order_date.max().date()}")
print("→ このあと python ec_cohort_rfm_analysis.py を実行すればOK")
