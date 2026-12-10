SET 'execution.target' = 'local';
SET 'execution.runtime-mode' = 'batch';
SET 'parallelism.default' = '1';
SET 'table.dml-sync' = 'true';

CREATE CATALOG lab WITH (
  'type' = 'fluss',
  'bootstrap.servers' = 'coordinator-server-hs:9124'
);
USE CATALOG lab;
CREATE DATABASE ops;
CREATE TABLE ops.placement_probe (
  event_id BIGINT,
  note STRING
) WITH ('bucket.num' = '3', 'table.replication.factor' = '2');

INSERT INTO ops.placement_probe VALUES (101, 'worker-check');
