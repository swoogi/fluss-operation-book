SELECT COUNT(*) AS rows_seen, COUNT(DISTINCT event_id) AS unique_ids,
       MIN(event_id) AS first_id, MAX(event_id) AS last_id,
       SUM(CASE WHEN payload = CONCAT(SHA2(CAST(event_id AS STRING), 512),
                SHA2(CONCAT('x', CAST(event_id AS STRING)), 512),
                SHA2(CONCAT('y', CAST(event_id AS STRING)), 512),
                SHA2(CONCAT('z', CAST(event_id AS STRING)), 512))
                THEN 0 ELSE 1 END) AS bad_payloads
FROM ops.capacity_events;
