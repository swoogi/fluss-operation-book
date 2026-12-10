SET 'execution.target' = 'local';
SET 'execution.runtime-mode' = 'batch';
SET 'parallelism.default' = '1';
SET 'table.dml-sync' = 'true';
SET 'restart-strategy.type' = 'none';
SET 'table.display.max-column-width' = '160';
SET 'sql-client.verbose' = 'true';
SET 'sql-client.execution.result-mode' = 'tableau';

CREATE CATALOG lab WITH (
  'type' = 'fluss',
  'bootstrap.servers' = 'coordinator-server-hs:9124',
  'client.security.protocol' = 'SASL',
  'client.security.sasl.mechanism' = 'PLAIN'
);
USE CATALOG lab;
