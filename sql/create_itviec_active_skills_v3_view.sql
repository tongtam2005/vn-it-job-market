CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_job_skills_v3 AS
SELECT job_id, title, company, location, level, experience, posted_date, status, skill
FROM vn_it_job_market.itviec_active_jobs_v3
CROSS JOIN UNNEST(skills) AS t(skill);

