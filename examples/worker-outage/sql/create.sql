CREATE DATABASE ops;
CREATE TABLE ops.outage_events (event_id INT, note STRING) WITH (
  'bucket.num' = '1',
  'table.replication.factor' = '3',
  'client.writer.acks' = 'all'
);
SHOW CREATE TABLE ops.outage_events;
CALL lab.sys.get_cluster_configs('log.replica.min-in-sync-replicas-number');
