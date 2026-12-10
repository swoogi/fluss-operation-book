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
CREATE TABLE ops.probe_events (
  event_id BIGINT,
  note STRING
) WITH ('bucket.num' = '1');

INSERT INTO ops.probe_events VALUES (1, 'first-write');
