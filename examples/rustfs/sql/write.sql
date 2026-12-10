SET 'execution.target' = 'local';
SET 'execution.runtime-mode' = 'batch';
SET 'parallelism.default' = '1';
SET 'table.dml-sync' = 'true';
SET 'sql-client.verbose' = 'true';
CREATE CATALOG lab WITH (
    'type' = 'fluss', 'bootstrap.servers' = 'coordinator-server-hs:9124'
);
USE CATALOG lab;
CREATE DATABASE ops;
CREATE TABLE ops.probe_archive (
    seq INT,
    payload STRING
) WITH (
    'bucket.num' = '1',
    'table.log.tiered.local-segments' = '1'
);

-- 64 distinct hashes give each event a reproducible, 4096-byte body.
CREATE TEMPORARY VIEW fixture AS
SELECT seq,
       CONCAT(
           SHA2(CONCAT(CAST(seq AS STRING), ':0'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':1'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':2'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':3'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':4'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':5'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':6'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':7'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':8'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':9'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':10'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':11'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':12'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':13'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':14'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':15'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':16'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':17'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':18'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':19'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':20'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':21'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':22'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':23'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':24'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':25'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':26'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':27'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':28'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':29'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':30'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':31'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':32'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':33'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':34'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':35'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':36'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':37'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':38'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':39'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':40'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':41'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':42'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':43'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':44'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':45'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':46'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':47'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':48'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':49'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':50'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':51'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':52'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':53'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':54'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':55'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':56'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':57'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':58'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':59'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':60'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':61'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':62'), 256),
           SHA2(CONCAT(CAST(seq AS STRING), ':63'), 256)
       ) AS payload
FROM (
    SELECT tens.n * 10 + units.n AS seq
    FROM (VALUES (0), (1), (2), (3)) AS tens(n)
    CROSS JOIN (VALUES (0), (1), (2), (3), (4), (5), (6), (7), (8), (9)) AS units(n)
);

-- Four completed writes generate separate batches.
INSERT INTO ops.probe_archive
SELECT seq, payload FROM fixture WHERE seq BETWEEN 0 AND 9;
INSERT INTO ops.probe_archive
SELECT seq, payload FROM fixture WHERE seq BETWEEN 10 AND 19;
INSERT INTO ops.probe_archive
SELECT seq, payload FROM fixture WHERE seq BETWEEN 20 AND 29;
INSERT INTO ops.probe_archive
SELECT seq, payload FROM fixture WHERE seq BETWEEN 30 AND 39;
