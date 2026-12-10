CREATE DATABASE ops;
CREATE TABLE ops.scale_events (event_id INT, note STRING)
WITH ('bucket.num' = '6', 'table.replication.factor' = '2');
