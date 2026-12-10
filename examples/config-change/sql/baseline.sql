CREATE DATABASE ops;
CREATE TABLE ops.original_events (event_id INT, note STRING);
INSERT INTO ops.original_events VALUES (701, 'before');
SELECT event_id, note FROM ops.original_events ORDER BY event_id;
CALL sys.get_cluster_configs('default.bucket.number');
