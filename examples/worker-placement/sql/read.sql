SET 'execution.target' = 'local';
SET 'execution.runtime-mode' = 'batch';
SET 'parallelism.default' = '1';
SET 'sql-client.execution.result-mode' = 'tableau';

CREATE CATALOG lab WITH (
  'type' = 'fluss',
  'bootstrap.servers' = 'coordinator-server-hs:9124'
);
USE CATALOG lab;
SELECT event_id, note FROM ops.placement_probe;
