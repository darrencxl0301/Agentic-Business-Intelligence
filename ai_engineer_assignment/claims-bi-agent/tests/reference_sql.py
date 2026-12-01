"""Hand-written reference SQL for the public questions (as of 2026-11-30). Used to validate the agent."""
AS_OF = "2026-11-30"
REF = {
"Q1": "SELECT count(*) AS approved_claims FROM claim_current WHERE status='approved' AND approved_date >= DATE '2026-10-01' AND approved_date < DATE '2026-11-01'",
"Q2": "SELECT date_trunc('month', approved_date) AS month, round(sum(claim_amt_sgd),2) AS approved_amount_sgd FROM claim_current WHERE status='approved' AND approved_date >= DATE '2025-11-01' AND approved_date < DATE '2026-11-01' GROUP BY 1 ORDER BY 1",
"Q3": "SELECT p.country_code, round(avg(c.claim_amt_sgd),2) AS avg_claim_sgd, count(*) AS claims FROM claim_current c JOIN provider_dim p USING (provider_id) WHERE c.status='approved' GROUP BY 1 ORDER BY 1",
"Q4": "SELECT p.canonical_provider_id, p.canonical_name, round(sum(c.claim_amt_sgd),2) AS total_sgd FROM claim_current c JOIN provider_dim p USING (provider_id) WHERE c.status='approved' GROUP BY 1,2 ORDER BY 3 DESC LIMIT 10",
"Q5": "SELECT provider_type, count(DISTINCT canonical_provider_id) AS providers FROM provider_dim GROUP BY 1 ORDER BY 2 DESC",
"Q6": "SELECT d.icd_code, d.diagnosis, count(DISTINCT c.claim_id) AS claims FROM claim_current c JOIN diagnosis_dim d USING (claim_id) WHERE c.status <> 'voided' GROUP BY 1,2 ORDER BY 3 DESC LIMIT 10",
"Q7": "SELECT dd.specialty, count(*) AS claims FROM claim_current c JOIN doctor_dim dd USING (doctor_id) WHERE c.status <> 'voided' GROUP BY 1 ORDER BY 2 DESC",
"Q8": "SELECT date_trunc('month', c.visit_date) AS month, p.country_code, round(sum(c.claim_amt_sgd),2) AS amount_sgd, count(*) AS visits FROM claim_current c JOIN provider_dim p USING (provider_id) WHERE c.status='approved' AND p.country_code IN ('SG','MY') AND c.visit_date >= DATE '2026-05-01' AND c.visit_date < DATE '2026-11-01' GROUP BY 1,2 ORDER BY 1,2",
"Q9": "SELECT count(*) AS rejected_claims FROM claim_current WHERE status='rejected' AND rejected_date >= DATE '2026-07-01' AND rejected_date < DATE '2026-10-01'",
"Q10": "SELECT claim_id, provider_id, claim_amt_sgd FROM claim_current WHERE status='approved' ORDER BY claim_amt_sgd DESC LIMIT 1",
}
