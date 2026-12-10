SELECT _log_offset, seq
FROM ops.`probe_archive$changelog` /*+ OPTIONS(
  'scan.startup.mode' = 'timestamp',
  'scan.startup.timestamp' = 'BOUNDARY_MS') */
ORDER BY _log_offset;
