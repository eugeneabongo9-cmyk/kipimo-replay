-- Retain the source even when two passages contain the same words.
WITH answers AS (
    SELECT p.i, p.arm, p.src, r.target,
           edge(substr(d.body, p.lo+1, p.hi-p.lo)) AS quote,
           r.extractable
    FROM prediction p JOIN document d ON d.src=p.src JOIN question r ON r.i=p.i
), graded AS (
    SELECT a.*, CASE
        WHEN src<>target THEN 'D'
        WHEN NOT extractable THEN '?'
        WHEN EXISTS (SELECT 1 FROM reference g WHERE g.i=a.i AND g.text=a.quote) THEN 'Y'
        ELSE 'S' END AS code
    FROM answers a
)
SELECT x.i, x.code || y.code,
       CASE WHEN x.src=y.src THEN CASE WHEN x.quote=y.quote THEN 'same' ELSE 'answer' END
            ELSE CASE WHEN x.quote=y.quote THEN 'source' ELSE 'both' END END
FROM graded x JOIN graded y ON x.i=y.i AND x.arm=0 AND y.arm=1
ORDER BY x.i
