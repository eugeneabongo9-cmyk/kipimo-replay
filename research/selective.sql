-- Materialized, paired decisions from compact per-question scores.
WITH actions AS (
    SELECT language, family, retriever, withdrawn, policy,
           CASE WHEN ppm IS NOT NULL AND ppm >= threshold THEN 1 ELSE 0 END AS quoted,
           supported
    FROM predictions CROSS JOIN policies
)
SELECT language, retriever, policy, COUNT(*) AS trials,
       SUM((1-withdrawn)*quoted) AS intact_answers,
       SUM((1-withdrawn)*quoted*supported) AS intact_correct,
       SUM(withdrawn*quoted) AS removed_quotes,
       SUM(CASE WHEN withdrawn=1 THEN 1-quoted ELSE quoted*supported END) AS successes
FROM actions
GROUP BY language, retriever, policy
ORDER BY language, retriever, policy
