CREATE OR REPLACE VIEW vn_it_job_market.itviec_deleted_jobs_v3 AS
SELECT
    job_key AS job_id,
    entry.title,
    entry.company,
    entry.location,
    entry.status,
    entry.is_deleted,
    entry.previous_status,
    entry.deleted_at,
    entry.deleted_by,
    entry.reason,
    entry.details
FROM vn_it_job_market.itviec_moderation_control_v3
CROSS JOIN UNNEST(deleted_jobs) AS t(job_key, entry)
WHERE schema_version = 2
    AND backend = 'DYNAMODB'
    AND entry.is_deleted = true
    AND entry.status = 'DELETED';

