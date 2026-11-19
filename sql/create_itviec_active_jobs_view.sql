CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_jobs AS
SELECT j.*
FROM vn_it_job_market.itviec_current_jobs j
WHERE j.status = 'ACTIVE'
    AND (
        SELECT COUNT(*)
        FROM vn_it_job_market.itviec_moderation_control
        WHERE schema_version = 1 AND deleted_jobs IS NOT NULL
    ) = 1
    AND NOT EXISTS (
        SELECT 1
        FROM vn_it_job_market.itviec_deleted_jobs d
        WHERE d.job_id = j.job_id
    );
