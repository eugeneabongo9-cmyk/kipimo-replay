-- Independent Unicode span extraction. Positions in the raw log are zero based, end exclusive.
WITH variants(position, search, reader) AS (
  VALUES (0,0,0), (1,1,0), (2,0,1), (3,1,1), (4,2,0), (5,0,2), (6,2,2)
)
SELECT q.id, engine, position,
       CASE WHEN src IS NULL THEN 'N'
            WHEN src != expected THEN 'D'
            WHEN instr(body, edges(ref)) = 0 THEN '?'
            WHEN edges(substr(body, start+1, stop-start)) = edges(ref) THEN 'Y'
            ELSE 'S' END,
       CASE WHEN offset_in_text >= 0 AND substr(original, offset_in_text+1, length(ref)) = ref
              THEN 'exact'
            WHEN instr(original, edges(ref)) > 0 THEN 'moved'
            ELSE 'absent' END
FROM questions q
CROSS JOIN variants v
JOIN ranked r ON r.id=q.id AND r.form=v.search
LEFT JOIN documents d ON d.hash=r.src
LEFT JOIN spans s ON s.id=q.id AND s.hash=r.src AND s.form=v.reader
ORDER BY q.id, engine, position
