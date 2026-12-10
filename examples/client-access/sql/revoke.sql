CALL lab.sys.drop_acl(
  resource => 'cluster.fluss.probe_events',
  permission => 'ALLOW', principal => 'User:reader', operation => 'READ',
  host => '*'
);
