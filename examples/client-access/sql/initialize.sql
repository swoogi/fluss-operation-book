CREATE TABLE probe_events (event_id BIGINT, note STRING)
WITH ('bucket.num' = '1');
INSERT INTO probe_events VALUES (1, 'access-check');
CALL lab.sys.add_acl(
  resource => 'cluster.fluss.probe_events',
  permission => 'ALLOW', principal => 'User:reader', operation => 'DESCRIBE'
);
