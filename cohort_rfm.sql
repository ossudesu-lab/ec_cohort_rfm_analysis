-- ============================================================
-- コホート分析 × RFM分析（SQLのみ）
--
-- 実行:  duckdb -c ".read cohort_rfm.sql"
-- 入力:  ec_orders.csv （customer_id, order_date, amount の3列）
--
-- 同じ分析を pandas で書いたものが ec_cohort_rfm_analysis.py にある。
-- 両者の結果が一致することは verify.py で確認している。
-- ============================================================


-- ------------------------------------------------------------
-- 0. 元データと分析基準日
--    「今日」はデータ内の最終購入日の翌日とみなす
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW orders AS
SELECT
    customer_id,
    CAST(order_date AS TIMESTAMP) AS order_date,
    amount
FROM read_csv_auto('ec_orders.csv');

CREATE OR REPLACE VIEW analysis_date AS
SELECT MAX(order_date) + INTERVAL 1 DAY AS as_of
FROM orders;


-- ============================================================
-- 1. コホート分析
--    「初回購入月が同じ人たち」をひとまとまり（コホート）とし、
--    その集団が何ヶ月後まで買い続けているかを見る
-- ============================================================

-- 各購入行に「購入月」と「その人の初回購入月」を付ける
CREATE OR REPLACE VIEW orders_with_cohort AS
SELECT
    customer_id,
    order_date,
    amount,
    DATE_TRUNC('month', order_date) AS order_month,
    MIN(DATE_TRUNC('month', order_date)) OVER (PARTITION BY customer_id) AS cohort_month
FROM orders;

-- コホート × 経過月ごとの購入者数
CREATE OR REPLACE VIEW cohort_counts AS
SELECT
    cohort_month,
    DATEDIFF('month', cohort_month, order_month) AS month_index,
    COUNT(DISTINCT customer_id) AS customers
FROM orders_with_cohort
GROUP BY cohort_month, month_index;

-- 定着率(%) = その月の人数 ÷ 初月（経過0ヶ月）の人数
CREATE OR REPLACE VIEW cohort_retention AS
SELECT
    c.cohort_month,
    c.month_index,
    c.customers,
    b.customers AS base_customers,
    ROUND(c.customers * 100.0 / b.customers, 1) AS retention_pct
FROM cohort_counts c
JOIN cohort_counts b
  ON  b.cohort_month = c.cohort_month
  AND b.month_index  = 0;


-- ============================================================
-- 2. RFM分析
--    顧客ごとに R（最近さ）F（頻度）M（金額）を出し、5段階に採点する
-- ============================================================

-- 顧客ごとの素の数値
CREATE OR REPLACE VIEW rfm_base AS
SELECT
    customer_id,
    -- 経過「時間」を86400秒で割って切り捨てる。
    -- DATEDIFF('day',...) は日付の境界を何回またいだかを数える別物なので使わない
    CAST(FLOOR(
        EPOCH((SELECT as_of FROM analysis_date) - MAX(order_date)) / 86400
    ) AS INTEGER) AS recency,
    COUNT(*)      AS frequency,
    SUM(amount)   AS monetary
FROM orders
GROUP BY customer_id;

-- F だけは「値」ではなく「順位」で区切る。
-- これは pandas 版（rank(method="first") を挟んでいる）に合わせたもの。
-- 順位で区切ると各区分の人数はきれいに揃うが、同じ購入回数の顧客が
-- 別スコアになることがある。値で区切る方が説明しやすいため、今後揃える予定。
CREATE OR REPLACE VIEW rfm_ranked AS
SELECT
    *,
    ROW_NUMBER() OVER (ORDER BY frequency, customer_id) AS f_rank
FROM rfm_base;

-- 5分位の境界値
CREATE OR REPLACE VIEW rfm_edges AS
SELECT
    quantile_cont(recency,  [0.2, 0.4, 0.6, 0.8]) AS r_edges,
    quantile_cont(f_rank,   [0.2, 0.4, 0.6, 0.8]) AS f_edges,
    quantile_cont(monetary, [0.2, 0.4, 0.6, 0.8]) AS m_edges
FROM rfm_ranked;

-- 採点
--   R: 最終購入からの日数が短いほど高得点（5）なので、区分番号を反転させる
--   F, M: 大きいほど高得点
CREATE OR REPLACE VIEW rfm_scored AS
SELECT
    b.customer_id,
    b.recency,
    b.frequency,
    b.monetary,
    6 - (CASE WHEN b.recency   <= e.r_edges[1] THEN 1
              WHEN b.recency   <= e.r_edges[2] THEN 2
              WHEN b.recency   <= e.r_edges[3] THEN 3
              WHEN b.recency   <= e.r_edges[4] THEN 4
              ELSE 5 END) AS r_score,
         CASE WHEN b.f_rank    <= e.f_edges[1] THEN 1
              WHEN b.f_rank    <= e.f_edges[2] THEN 2
              WHEN b.f_rank    <= e.f_edges[3] THEN 3
              WHEN b.f_rank    <= e.f_edges[4] THEN 4
              ELSE 5 END  AS f_score,
         CASE WHEN b.monetary  <= e.m_edges[1] THEN 1
              WHEN b.monetary  <= e.m_edges[2] THEN 2
              WHEN b.monetary  <= e.m_edges[3] THEN 3
              WHEN b.monetary  <= e.m_edges[4] THEN 4
              ELSE 5 END  AS m_score
FROM rfm_ranked b
CROSS JOIN rfm_edges e;

-- R と F の組み合わせでセグメントに振り分ける
CREATE OR REPLACE VIEW rfm_segmented AS
SELECT
    *,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 THEN 'Champions'      -- 優良客
        WHEN r_score >= 3 AND f_score >= 3 THEN 'Loyal'          -- 常連
        WHEN r_score >= 4 AND f_score <= 2 THEN 'New/Promising'  -- 新規・見込み
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At Risk'        -- 離反しそう（昔は買っていた）
        WHEN r_score <= 2 AND f_score <= 2 THEN 'Lost'           -- 離反済み
        ELSE 'Others'
    END AS segment
FROM rfm_scored;

-- セグメント別サマリー：人数比と売上比を並べて見る
CREATE OR REPLACE VIEW rfm_summary AS
SELECT
    segment,
    COUNT(*)                                                    AS customers,
    SUM(monetary)                                               AS revenue,
    ROUND(COUNT(*)      * 100.0 / SUM(COUNT(*))       OVER (), 1) AS cust_pct,
    ROUND(SUM(monetary) * 100.0 / SUM(SUM(monetary))  OVER (), 1) AS rev_pct
FROM rfm_segmented
GROUP BY segment;


-- ============================================================
-- 3. 出力
-- ============================================================

-- コホート定着率（行持ち）
SELECT * FROM cohort_retention
ORDER BY cohort_month, month_index;

-- コホート定着率（ヒートマップの形に横持ち）
-- 列名は 'm00','m01',... とゼロ埋めする。
-- 数値のまま PIVOT すると列が文字列順（0,1,10,11,12,2...）に並んでしまうため
PIVOT (
    SELECT cohort_month,
           'm' || LPAD(CAST(month_index AS VARCHAR), 2, '0') AS m,
           retention_pct
    FROM cohort_retention
)
  ON m
  USING first(retention_pct)
  GROUP BY cohort_month
ORDER BY cohort_month;

-- RFMセグメント別サマリー
SELECT * FROM rfm_summary
ORDER BY array_position(
    ['Champions','Loyal','New/Promising','At Risk','Lost','Others'], segment
);
