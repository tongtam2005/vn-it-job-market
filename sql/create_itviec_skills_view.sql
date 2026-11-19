CREATE OR REPLACE VIEW vn_it_job_market.itviec_job_skills AS
SELECT
    job_id,
    title,
    company,
    location,
    level,
    experience,
    posted_date,
    status,
    skill
FROM vn_it_job_market.itviec_current_jobs
CROSS JOIN UNNEST(skills) AS t(skill);