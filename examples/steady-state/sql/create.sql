CREATE DATABASE ops;
CREATE TABLE ops.baseline_events (event_id INT, note STRING)
WITH ('bucket.num' = '1', 'table.replication.factor' = '1');
