SET 'table.local-time-zone' = 'UTC';
SELECT _log_offset, seq, CAST(_commit_timestamp AS STRING) AS committed
FROM ops.`probe_archive$changelog`
/*+ OPTIONS('scan.startup.mode' = 'earliest') */
ORDER BY _log_offset;
