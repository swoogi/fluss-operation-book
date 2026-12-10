CREATE DATABASE ops;
CREATE TABLE ops.capacity_events (event_id BIGINT, payload STRING)
WITH ('bucket.num' = '1', 'table.replication.factor' = '2',
      'client.writer.acks' = 'all');
