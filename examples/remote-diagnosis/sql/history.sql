SELECT _log_offset, seq
FROM ops.`probe_archive$changelog` /*+ OPTIONS(
  'scan.startup.mode' = 'earliest',
  'scan.bounded.mode' = 'timestamp',
  'scan.bounded.timestamp' = 'BOUNDARY_MS') */
ORDER BY _log_offset;
