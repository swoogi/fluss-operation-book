SELECT * FROM (VALUES ('default.bucket.number','1','INITIAL_SERVER_CONFIG'), ('default.bucket.number','3','INITIAL_SERVER_CONFIG')) AS t(config_key,config_value,config_source);
SELECT * FROM (VALUES ('job-a','COMPLETED','100%','{}'), ('job-a','FAILED','0%','{}')) AS t(rebalance_id,rebalance_status,rebalance_progress,rebalance_plan);
