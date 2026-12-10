USE CATALOG default_catalog;
CREATE TEMPORARY TABLE capacity_input (n BIGINT) WITH (
  'connector' = 'datagen', 'fields.n.kind' = 'sequence',
  'fields.n.start' = '1', 'fields.n.end' = '16384',
  'number-of-rows' = '16384', 'rows-per-second' = '100000'
);
INSERT INTO lab.ops.capacity_events
SELECT id, CONCAT(SHA2(CAST(id AS STRING), 512),
                  SHA2(CONCAT('x', CAST(id AS STRING)), 512),
                  SHA2(CONCAT('y', CAST(id AS STRING)), 512),
                  SHA2(CONCAT('z', CAST(id AS STRING)), 512))
FROM (SELECT n + __OFFSET__ AS id FROM capacity_input);
