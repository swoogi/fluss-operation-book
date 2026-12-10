CREATE DATABASE ops;
CREATE TABLE ops.volume_events (event_id INT, note STRING)
WITH ('bucket.num' = '1', 'table.replication.factor' = '3',
      'client.writer.acks' = 'all');
