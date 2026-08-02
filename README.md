# ec_cohort_rfm_analysis

公開データ（UCI Online Retail）を使って、**コホート分析**と **RFM分析**を実装した学習・ポートフォリオ用のプロジェクトです。

同じ分析を pandas と SQL（DuckDB） の2通りで書き、両者の結果が完全に一致することを検証しています。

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
| `cohort_rfm.sql` | 同じ分析をSQLだけで書いたもの（DuckDB）|
| `verify.py` |	pandas版とSQL版の結果が一致するかを検証する |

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
### SQL版で動かす場合

```bash
python -m pip install duckdb

# ec_orders.csv を用意したうえで
duckdb -c ".read cohort_rfm.sql"
```

`cohort_rfm.sql` は CSV を直接読むので、データベースにデータを入れる作業は不要です。

### 2つの実装が一致するか確認する

```bash
python -m pip install duckdb pandas
python verify.py
```

## 出力

- `chart_cohort.png` … コホート定着率ヒートマップ
- `chart_rfm.png` … RFMセグメント（人数 ＋ 人数比 vs 売上比）
- 標準出力に「優良客が売上に占める割合」と施策の方向性を1行表示

## SQL版について

同じ分析を pandas と SQL の2通りで書いています。書き直した目的は、集計処理をSQLで組み立てられることを自分で確かめるためです。

### 一致することを確認している

`verify.py` を実行すると、2つの実装の結果を突き合わせます。

```
1. コホート定着率
  形状一致: True  （13コホート × 13ヶ月）
  値の不一致: 0 セル

2. RFM（顧客ごと）
  顧客数: 4338
  OK recency   : 不一致 0 人
  OK frequency : 不一致 0 人
  OK monetary  : 不一致 0 人
  OK r_score   : 不一致 0 人
  OK f_score   : 不一致 0 人
  OK m_score   : 不一致 0 人

結果: 完全一致
```

「移植したつもり」で終わらせると、どちらが正しいのか分からないものが2つ残るだけになります。数字を突き合わせるところまでを一組にしました。

### 書き直す過程で分かったこと

**1. `DATEDIFF('day', ...)` は経過日数ではない**

最初はrecency（最終購入からの日数）を `DATEDIFF('day', 最終購入日, 基準日)` で出していました。これで4,338人中2,269人が pandas版と1日ずれました。

`DATEDIFF` が数えているのは「日付の境界を何回またいだか」で、`(基準日 - 最終購入日).days` が返す「経過時間の切り捨て」とは別物です。時刻が入っているデータだと差が出ます。

経過秒数を86400で割って切り捨てる形に直したところ、一致しました。

```sql
CAST(FLOOR(EPOCH(as_of - MAX(order_date)) / 86400) AS INTEGER) AS recency
```

**2. `NTILE` と `pd.qcut` は同じものではない**

`NTILE(5)` は行数を5等分するので、同じ値の顧客でも境界をまたぐと違うスコアになります。一方 `pd.qcut` は値の境界で区切るので、同じ値なら必ず同じスコアです。

このデータでは、recency が33日の顧客が42人いて、`NTILE` だとそのうち36人が別スコアに割れました。全体では顧客の1.5%、セグメント判定で1.3%がずれます。

`quantile_cont` で境界値を出してから `CASE` で振り分ける形にすると、`pd.qcut` と完全に一致しました。

```sql
SELECT quantile_cont(recency, [0.2, 0.4, 0.6, 0.8]) AS r_edges FROM rfm_base
```

**3. 元の pandas 版は F だけ扱いが違っていた**

書き直していて気づいたのですが、元のコードは R と M を値で区切っているのに、F だけ `rank(method="first")` を挟んで順位で区切っています。

理由があってそうしたわけではなく、書いたときのばらつきがそのまま残っていたものです。SQLに移し替える段階で、同じ処理のはずなのに1ヶ所だけ形が違うことに気づきました。

ただ、結果には差が出ます。このデータで比べると、

| 区切り方 | 各区分の人数 | 同じ購入回数の顧客 |
| --- | --- | --- |
| 値で区切る | 927 / 830 / 855 / 860 / 866 | 必ず同じスコア |
| 順位で区切る（現行） | 868 / 868 / 868 / 867 / 867 | 別スコアになりうる |

順位で区切ると人数はきれいに揃いますが、購入回数が同じ顧客に違うスコアが付きます。値で区切れば「同じ購入回数なら同じ評価」になる代わりに、区分の人数にばらつきが出ます。

今回のSQL版は、まず一致することを確認したかったので元の実装に合わせて順位方式にしました。ただ説明のしやすさでは値方式の方が上なので、今後そちらに揃える予定です。

なお「購入回数は同じ値の顧客が多すぎて、値で5分位を取ると境界が重複して区分が作れない」というケースもあります。今回のデータは1顧客あたりの明細行数を数えていて、分位点が 14 / 29 / 58 / 121 と散っているため、その問題は起きませんでした。1〜10回程度に集中するデータだと、値での5分位は作れないことがあります。

## 制限事項（正直に）

- **セグメントの閾値は決め打ち**です（`R>=4 かつ F>=4 を Champions` など）。業種やデータによって最適な区切りは変わります。
- スクリプトが出力する「施策の優先順位」は、**コードに直接書いた仮定**であり、データから計算した結論ではありません。実際には「1人あたりの獲得/維持コスト」と「想定利益」がないと最適な施策は決められません。
- 学習・ポートフォリオ目的のプロジェクトであり、実務での意思決定にそのまま使えるものではありません。
- **F（購入頻度）のスコアは、同じ購入回数でも別のスコアになることがあります。** 順位で5等分しているためです。値で区切る方が説明しやすいため、今後そちらに揃える予定です（詳細は「SQL版について」を参照）。

## データ出典

Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository.
