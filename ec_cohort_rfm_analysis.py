"""
EC顧客分析：コホート分析 × RFM分析
--------------------------------------------------
「いつ来た客がどれだけ定着するか（コホート）」と
「一人ひとりをどう評価して仕分けるか（RFM）」を1本で出す。

入力: ec_orders.csv  (customer_id, order_date, amount)
      ※ 自分の実データに差し替える場合は、この3列に整えるだけでOK。
出力: chart_cohort.png（定着率ヒートマップ） / chart_rfm.png（セグメント）
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# ANALYSIS_DATE はデータ読み込み後に自動設定（下）

# ============================================================
# 0. データ読み込み
# ============================================================
df = pd.read_csv("ec_orders.csv", parse_dates=["order_date"])
ANALYSIS_DATE = df["order_date"].max() + pd.Timedelta(days=1)  # データ内の最終購入日の翌日を「今日」とみなす

# ============================================================
# 1. コホート分析：登録月グループが何ヶ月生き残るか
# ============================================================
df["order_month"] = df["order_date"].dt.to_period("M")
# 各顧客の「初回購入月」= その人のコホート
df = df.merge(
    df.groupby("customer_id")["order_month"].min().rename("cohort"),
    on="customer_id",
)
# 登録から何ヶ月目の購入か
df["month_index"] = (df["order_month"] - df["cohort"]).apply(lambda x: x.n)

# コホート × 経過月 の「その月に買った人数」
pivot = (
    df.groupby(["cohort", "month_index"])["customer_id"].nunique().unstack("month_index")
)
# 定着率(%) = その月の人数 ÷ 初月の人数
retention = pivot.divide(pivot[0], axis=0) * 100

# ============================================================
# 2. RFM分析：一人ずつ R/F/M を採点してセグメント分け
# ============================================================
rfm = df.groupby("customer_id").agg(
    recency=("order_date", lambda x: (ANALYSIS_DATE - x.max()).days),  # 最終購入からの日数（小さいほど良い）
    frequency=("order_date", "count"),                                  # 購入回数
    monetary=("amount", "sum"),                                         # 合計金額
).reset_index()

# 5段階スコア（Rは日数が短いほど高得点／F・Mは大きいほど高得点）
rfm["R"] = pd.qcut(rfm["recency"], 5, labels=[5, 4, 3, 2, 1]).astype(int)
rfm["F"] = pd.qcut(rfm["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
rfm["M"] = pd.qcut(rfm["monetary"], 5, labels=[1, 2, 3, 4, 5]).astype(int)


def segment(r, f):
    """R（最近さ）とF（頻度）の組み合わせで代表的な区分に振り分ける"""
    if r >= 4 and f >= 4: return "Champions"       # 優良客
    if r >= 3 and f >= 3: return "Loyal"           # 常連
    if r >= 4 and f <= 2: return "New/Promising"   # 新規・見込み
    if r <= 2 and f >= 3: return "At Risk"         # 離反しそう（昔は買ってた）
    if r <= 2 and f <= 2: return "Lost"            # 離反済み
    return "Others"


rfm["segment"] = rfm.apply(lambda x: segment(x["R"], x["F"]), axis=1)

order = ["Champions", "Loyal", "New/Promising", "At Risk", "Lost", "Others"]
summary = (
    rfm.groupby("segment")
    .agg(customers=("customer_id", "size"), revenue=("monetary", "sum"))
    .reindex(order).dropna()
)
summary["cust_pct"] = (summary["customers"] / summary["customers"].sum() * 100).round(1)
summary["rev_pct"] = (summary["revenue"] / summary["revenue"].sum() * 100).round(1)

# ============================================================
# 3. 可視化
# ============================================================
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["figure.dpi"] = 130

# --- コホート・ヒートマップ ---
fig, ax = plt.subplots(figsize=(11, 6))
data = retention.copy(); data.index = [str(p) for p in data.index]
cmap = LinearSegmentedColormap.from_list("blues", ["#f7fbff", "#4292c6", "#08306b"])
im = ax.imshow(data.values, cmap=cmap, aspect="auto", vmin=0, vmax=40)
ax.set_xticks(range(data.shape[1])); ax.set_xticklabels(data.columns)
ax.set_yticks(range(data.shape[0])); ax.set_yticklabels(data.index)
ax.set_xlabel("Months since first purchase"); ax.set_ylabel("Cohort (signup month)")
ax.set_title("Cohort Retention Heatmap (% still active)", fontweight="bold", pad=12)
for i in range(data.shape[0]):
    for j in range(data.shape[1]):
        v = data.values[i, j]
        if not np.isnan(v):
            ax.text(j, i, f"{v:.0f}", ha="center", va="center",
                    color="white" if v > 22 else "#333", fontsize=8)
fig.colorbar(im, ax=ax, shrink=0.8).set_label("Retention %")
plt.tight_layout(); plt.savefig("chart_cohort.png", bbox_inches="tight"); plt.close()

# --- RFMセグメント ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))
colors = ["#08519c", "#3182bd", "#6baed6", "#fd8d3c", "#e6550d", "#bdbdbd"]
ax1.barh(summary.index[::-1], summary["customers"].values[::-1], color=colors[::-1])
ax1.set_title("Customers per segment", fontweight="bold"); ax1.set_xlabel("Customers")
x = np.arange(len(summary)); w = 0.38
ax2.bar(x - w/2, summary["cust_pct"], w, label="% of customers", color="#9ecae1")
ax2.bar(x + w/2, summary["rev_pct"], w, label="% of revenue", color="#08519c")
ax2.set_xticks(x); ax2.set_xticklabels(summary.index, rotation=25, ha="right", fontsize=9)
ax2.set_ylabel("%"); ax2.set_title("Customer share vs Revenue share", fontweight="bold")
ax2.legend()
plt.tight_layout(); plt.savefig("chart_rfm.png", bbox_inches="tight"); plt.close()

# ============================================================
# 4. 結論を一言で
# ============================================================
champ = summary.loc["Champions"]
print(f"Champions（優良客）は全顧客の{champ['cust_pct']}%だが、売上の{champ['rev_pct']}%を占める。")
print("→ 施策の優先順位は『優良客の維持』と『At Risk層の引き戻し』。")
