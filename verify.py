"""
SQL版（cohort_rfm.sql）と pandas版（ec_cohort_rfm_analysis.py）の結果が
一致するかを検証する。

「移植したつもり」で終わらせないために書いた。
同じ数字が出ることを確認せずに2つの実装を並べると、
どちらが正しいのか分からないものが2つ残るだけになる。

実行: python verify.py
"""

import duckdb
import pandas as pd

CSV = "ec_orders.csv"
SQL = "cohort_rfm.sql"


# ------------------------------------------------------------
# pandas 版（元実装と同じロジック）
# ------------------------------------------------------------
def by_pandas():
    df = pd.read_csv(CSV, parse_dates=["order_date"])
    as_of = df["order_date"].max() + pd.Timedelta(days=1)

    df["order_month"] = df["order_date"].dt.to_period("M")
    df = df.merge(
        df.groupby("customer_id")["order_month"].min().rename("cohort"),
        on="customer_id",
    )
    df["month_index"] = (df["order_month"] - df["cohort"]).apply(lambda x: x.n)

    pivot = df.groupby(["cohort", "month_index"])["customer_id"].nunique().unstack("month_index")
    retention = (pivot.divide(pivot[0], axis=0) * 100).round(1)

    rfm = df.groupby("customer_id").agg(
        recency=("order_date", lambda x: (as_of - x.max()).days),
        frequency=("order_date", "count"),
        monetary=("amount", "sum"),
    ).reset_index()
    rfm["r_score"] = pd.qcut(rfm["recency"], 5, labels=[5, 4, 3, 2, 1]).astype(int)
    rfm["f_score"] = pd.qcut(rfm["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["m_score"] = pd.qcut(rfm["monetary"], 5, labels=[1, 2, 3, 4, 5]).astype(int)
    return retention, rfm


# ------------------------------------------------------------
# SQL 版
# ------------------------------------------------------------
def by_sql():
    con = duckdb.connect()
    con.execute(open(SQL, encoding="utf-8").read())
    ret = con.execute("SELECT * FROM cohort_retention").df()
    ret = ret.pivot(index="cohort_month", columns="month_index", values="retention_pct")
    rfm = con.execute("SELECT * FROM rfm_scored ORDER BY customer_id").df()
    return ret, rfm


# ------------------------------------------------------------
# 突き合わせ
# ------------------------------------------------------------
def main():
    p_ret, p_rfm = by_pandas()
    s_ret, s_rfm = by_sql()

    print("=" * 56)
    print("1. コホート定着率")
    print("=" * 56)
    # 行ラベルの型が違うだけなので、値だけを比べる
    same_shape = p_ret.shape == s_ret.shape
    diff = (p_ret.values != s_ret.values) & ~(pd.isna(p_ret.values) & pd.isna(s_ret.values))
    n_diff = int(diff.sum())
    print(f"  形状一致: {same_shape}  （{p_ret.shape[0]}コホート × {p_ret.shape[1]}ヶ月）")
    print(f"  値の不一致: {n_diff} セル")

    print()
    print("=" * 56)
    print("2. RFM（顧客ごと）")
    print("=" * 56)
    m = p_rfm.merge(s_rfm, on="customer_id", suffixes=("_pd", "_sql"))
    print(f"  顧客数: {len(m)}")
    for col in ["recency", "frequency", "monetary", "r_score", "f_score", "m_score"]:
        n = int((m[f"{col}_pd"] != m[f"{col}_sql"]).sum())
        mark = "OK " if n == 0 else "NG "
        print(f"  {mark}{col:<10}: 不一致 {n} 人")

    total = sum(int((m[f"{c}_pd"] != m[f"{c}_sql"]).sum())
                for c in ["recency", "frequency", "monetary", "r_score", "f_score", "m_score"])
    print()
    if n_diff == 0 and total == 0:
        print("結果: 完全一致")
    else:
        print("結果: 不一致あり。どちらかの実装に誤りがある")


if __name__ == "__main__":
    main()
