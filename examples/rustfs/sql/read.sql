SET 'execution.target' = 'local';
SET 'execution.runtime-mode' = 'batch';
SET 'parallelism.default' = '1';
SET 'sql-client.verbose' = 'true';
SET 'sql-client.execution.result-mode' = 'tableau';
SET 'table.display.max-column-width' = '64';
SET 'restart-strategy.type' = 'none';

CREATE CATALOG lab WITH (
    'type' = 'fluss', 'bootstrap.servers' = 'coordinator-server-hs:9124'
);
USE CATALOG lab;
SELECT _log_offset, seq, SHA2(payload, 256) AS payload_digest
FROM ops.`probe_archive$changelog`
/*+ OPTIONS('scan.startup.mode' = 'earliest') */
ORDER BY _log_offset;
