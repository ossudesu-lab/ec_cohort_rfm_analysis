import numpy as np
import pandas as pd

np.random.seed(42)

n_customers = 2500
start = pd.Timestamp('2024-07-01')
analysis_date = pd.Timestamp('2025-07-01')   # 分析基準日（今日）
end = analysis_date - pd.Timedelta(days=1)

records = []
for cid in range(1, n_customers + 1):
    # 登録日：直近1年に散らばる
    signup = start + pd.Timedelta(days=int(np.random.randint(0, 335)))
    # 忠誠度：ほとんどの客は低め、一部だけ高い（現実のEC）
    loyalty = np.random.beta(2, 5)  # 0〜1
    t = signup
    while t <= end:
        # 1回の来店で1〜2注文
        for _ in range(1 + (np.random.random() < 0.25)):
            amount = int(np.random.lognormal(mean=8.3, sigma=0.6))  # 数千円中心
            records.append((cid, t, amount))
        # 次の購入までの間隔：忠誠度が低いほど長い
        gap = int(np.random.exponential(scale=25 + (1 - loyalty) * 80)) + 7
        t = t + pd.Timedelta(days=gap)
        # 離反判定：忠誠度が低いほど途中でやめやすい
        if np.random.random() > loyalty:
            if np.random.random() < 0.35:
                break

df = pd.DataFrame(records, columns=['customer_id', 'order_date', 'amount'])
df = df.sort_values(['customer_id', 'order_date']).reset_index(drop=True)
df.to_csv('ec_orders.csv', index=False)

print("行数:", len(df))
print("顧客数:", df.customer_id.nunique())
print("期間:", df.order_date.min().date(), "〜", df.order_date.max().date())
print("平均注文額:", int(df.amount.mean()), "円")
print("1人あたり平均注文回数:", round(df.groupby('customer_id').size().mean(), 2))
print(df.head())
