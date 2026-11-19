CREATE EXTERNAL TABLE IF NOT EXISTS vn_it_job_market.itviec_moderation_control_v3 (
    schema_version INT,
    backend STRING,
    revision BIGINT,
    deleted_jobs MAP<STRING, STRUCT<
        job_id:STRING,
        title:STRING,
        company:STRING,
        location:STRING,
        status:STRING,
        is_deleted:BOOLEAN,
        previous_status:STRING,
        deleted_at:STRING,
        deleted_by:STRING,
        reason:STRING,
        details:STRING
    >>
)
ROW FORMAT SERDE 'org.apache.hive.hcatalog.data.JsonSerDe'
STORED AS TEXTFILE
LOCATION 's3://{{BUCKET}}/{{PREFIX}}'
TBLPROPERTIES ('classification'='json', 'moderation_owner'='vn-it-job-market-phase3');

