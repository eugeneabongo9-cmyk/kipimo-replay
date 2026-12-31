-- Scoring does not trust a model-supplied correct flag or a sliced answer string.
SELECT q.id, s.cell,
  CASE WHEN q.target != s.source THEN 'D'
       WHEN instr(d.body, trim_edges(q.ref)) = 0 THEN '?'
       WHEN trim_edges(substr(d.body,s.left_edge+1,s.right_edge-s.left_edge)) = trim_edges(q.ref) THEN 'Y'
       ELSE 'S' END AS outcome
FROM labels q JOIN spans s ON s.id=q.id JOIN docs d ON s.source=d.key
ORDER BY q.id, s.cell
