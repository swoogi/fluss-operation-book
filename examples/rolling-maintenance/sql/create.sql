CREATE DATABASE ops;
CREATE TABLE ops.roll_events (event_id INT, note STRING)
WITH ('bucket.num' = '3', 'table.replication.factor' = '3',
      'client.writer.acks' = 'all');
