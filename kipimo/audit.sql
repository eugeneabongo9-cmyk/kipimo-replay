-- Read the answers from the original event rows, never from a scores table.
-- IS handles NULL on both sides for explicit abstentions in this fixture.
WITH scored AS (
  SELECT q.lang, p.cell, CAST(
    p.answer IS q.gold_time AND p.citation IS q.gold_doc AS INTEGER
  ) AS correct
  FROM prediction AS p JOIN question AS q ON p.id = q.id
), slices AS (
  SELECT lang, cell, correct FROM scored
  UNION ALL
  SELECT 'all', cell, correct FROM scored
)
SELECT lang, cell, SUM(correct), COUNT(*)
FROM slices
GROUP BY lang, cell
ORDER BY lang, cell;
