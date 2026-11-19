CREATE EXTERNAL TABLE IF NOT EXISTS vn_it_job_market.itviec_current_jobs (
    job_id STRING,
    source_job_id STRING,
    title STRING,
    company STRING,
    location STRING,

    salary_text STRING,
    salary_min DOUBLE,
    salary_max DOUBLE,
    currency STRING,
    salary_unit STRING,
    salary_available BOOLEAN,

    skills ARRAY<STRING>,

    experience_months BIGINT,
    experience STRING,
    level STRING,
    employment_type STRING,
    industry STRING,

    posted_date DATE,
    expired_date DATE,

    first_seen TIMESTAMP,
    last_seen TIMESTAMP,

    status STRING,
    source STRING,
    url STRING
)
STORED AS PARQUET
LOCATION 's3://vn-it-job-market-data-381924757765-ap-southeast-1-an/analytics/itviec/';