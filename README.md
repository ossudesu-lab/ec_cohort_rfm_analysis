# ec_cohort_rfm_analysis

公開データ（UCI Online Retail）を使って、**コホート分析**と **RFM分析**を pandas で実装した学習・ポートフォリオ用のプロジェクトです。

📝 解説記事: [pandasでコホート分析×RFM分析をやってみた｜公開データで顧客分析入門](https://zenn.dev/ossudesu/articles/zenn_cohort_rfm)

## やっていること

- **コホート分析**: 初回購入月ごとに顧客をグループ化し、定着率（リテンション）をヒートマップで可視化
- **RFM分析**: 顧客を Recency / Frequency / Monetary の3軸で採点し、Champions・Loyal・At Risk・Lost などにセグメント分け

## ファイル構成

| ファイル | 役割 |
| --- | --- |
| `ec_cohort_rfm_analysis.py` | 分析本体（コホート＋RFM＋グラフ出力） |
| `prepare_real_data.py` | UCI Online Retail の生データを掃除して3列（customer_id / order_date / amount）に整形 |
| `gen_data.py` | 動作確認用の疑似データ生成（データが手元になくても試せる） |

## 使い方

```bash
# 1. 必要なライブラリ
python -m pip install pandas numpy matplotlib openpyxl

# 2a. 本物データで動かす場合
#     UCI から Online Retail.xlsx をダウンロードして同じフォルダに置く
#     https://archive.ics.uci.edu/dataset/352/online+retail
python prepare_real_data.py        # → ec_orders.csv を生成
python ec_cohort_rfm_analysis.py   # → chart_cohort.png / chart_rfm.png を出力

# 2b. とりあえず疑似データで試す場合
python gen_data.py                 # → ec_orders.csv を生成
python ec_cohort_rfm_analysis.py
```

## 出力

- `chart_cohort.png` … コホート定着率ヒートマップ
- `chart_rfm.png` … RFMセグメント（人数 ＋ 人数比 vs 売上比）
- 標準出力に「優良客が売上に占める割合」と施策の方向性を1行表示

## 制限事項（正直に）

- **セグメントの閾値は決め打ち**です（`R>=4 かつ F>=4 を Champions` など）。業種やデータによって最適な区切りは変わります。
- スクリプトが出力する「施策の優先順位」は、**コードに直接書いた仮定**であり、データから計算した結論ではありません。実際には「1人あたりの獲得/維持コスト」と「想定利益」がないと最適な施策は決められません。
- 学習・ポートフォリオ目的のプロジェクトであり、実務での意思決定にそのまま使えるものではありません。

## データ出典

Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository.
