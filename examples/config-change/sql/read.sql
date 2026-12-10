SELECT 'original_events' AS source_table, event_id, note
FROM ops.original_events
UNION ALL
SELECT 'changed_events' AS source_table, event_id, note
FROM ops.changed_events
ORDER BY event_id;
