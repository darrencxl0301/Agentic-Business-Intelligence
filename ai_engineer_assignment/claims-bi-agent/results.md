## Q1. How many approved claims were there last month?

**Claims: 1,791**

Scope: status: approved; last month by approval date: 2026-10-01 to 2026-10-31.

```sql
SELECT COUNT(DISTINCT c.claim_id) AS claim_count FROM claim_current AS c WHERE c.status IN ('approved') AND c.approved_date >= CAST('2026-10-01' AS DATE) AND c.approved_date < CAST('2026-11-01' AS DATE)
```

Time: 0.7s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (1 rows, 108 ms) > Answer formatting

## Q2. What is the total approved claim amount in SGD for the last 12 months, by month?

| Month | Claim amount (SGD) |
|---|---|
| 2025-11 | 146,831.95 |
| 2025-12 | 143,193.37 |
| 2026-01 | 148,819.26 |
| 2026-02 | 135,740.44 |
| 2026-03 | 144,364.25 |
| 2026-04 | 140,808.73 |
| 2026-05 | 145,676.57 |
| 2026-06 | 146,239.54 |
| 2026-07 | 151,229.07 |
| 2026-08 | 150,268.32 |
| 2026-09 | 144,155.28 |
| 2026-10 | 153,004.06 |

Total Claim amount (SGD): 1,750,330.84

Key findings:
- Claim amount (SGD): highest in 2026-10 (153,004.06), lowest in 2026-02 (135,740.44); 2025-11 to 2026-10: +4.2%.

Scope: status: approved; last 12 complete months by approval date: 2025-11-01 to 2026-10-31.

```sql
SELECT STRFTIME(DATE_TRUNC('MONTH', c.approved_date), '%Y-%m') AS month, ROUND(SUM(c.claim_amt_sgd), 2) AS amount_sgd_sum FROM claim_current AS c WHERE c.status IN ('approved') AND c.approved_date >= CAST('2025-11-01' AS DATE) AND c.approved_date < CAST('2026-11-01' AS DATE) GROUP BY 1 ORDER BY month
```

Time: 0.6s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (12 rows, 110 ms) > Answer formatting

## Q3. What is the average claim size by country?

| Country | Average claim (SGD) |
|---|---|
| VN | 83.69 |
| Unknown | 82.54 |
| SG | 82.44 |
| MY | 82.30 |
| ID | 81.83 |

Key findings:
- Average claim (SGD): highest for VN (83.69), lowest for ID (81.83).

Scope: status: approved (default for amounts).

```sql
SELECT COALESCE(p.country_code, 'Unknown') AS country, ROUND(AVG(c.claim_amt_sgd), 2) AS amount_sgd_avg FROM claim_current AS c LEFT JOIN provider_dim AS p ON p.provider_id = c.provider_id WHERE c.status = 'approved' GROUP BY 1 ORDER BY amount_sgd_avg DESC, country
```

Time: 0.6s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (5 rows, 108 ms) > Answer formatting

## Q4. Who are the top 10 providers by claim amount?

| Provider ID | Provider | Claim amount (SGD) |
|---|---|---|
| 1 | Harbour Family Clinic 1 | 274,770.03 |
| 2 | Southbay Hospital 2 | 157,427.95 |
| 3 | Central Medical 3 | 104,798.12 |
| 4 | Riverside Hospital 4 | 82,237.59 |
| 5 | Cedar Clinic 5 | 79,367.76 |
| 6 | Lakeside Family Clinic 6 | 57,709.06 |
| 7 | Parkway Clinic 7 | 52,794.96 |
| 8 | Cedar Clinic 8 | 46,422.21 |
| 9 | Lotus Dental 9 | 41,299.07 |
| 11 | Riverside Family Clinic 11 | 39,355.45 |

Key findings:
- Claim amount (SGD): highest for Harbour Family Clinic 1 (274,770.03), lowest for Riverside Family Clinic 11 (39,355.45).

Scope: status: approved (default for amounts).
Notes: 15,974 claims with an unknown provider were left out of this ranking.

```sql
SELECT p.canonical_provider_id AS provider_id, p.canonical_name AS provider, ROUND(SUM(c.claim_amt_sgd), 2) AS amount_sgd_sum FROM claim_current AS c LEFT JOIN provider_dim AS p ON p.provider_id = c.provider_id WHERE c.status = 'approved' AND NOT p.canonical_provider_id IS NULL GROUP BY 1, 2 ORDER BY amount_sgd_sum DESC, provider LIMIT 10
```
```sql
SELECT COUNT(DISTINCT c.claim_id) AS excluded_claims FROM claim_current AS c LEFT JOIN provider_dim AS p ON p.provider_id = c.provider_id WHERE c.status = 'approved' AND NOT (NOT p.canonical_provider_id IS NULL)
```

Time: 0.8s | models: none | tokens: 0 | path: Decision layer (code, 16.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (10 rows, 125 ms) > Answer formatting

## Q5. How many providers do we have by type?

| Provider type | Providers |
|---|---|
| GP | 240 |
| Specialist | 83 |
| Dental | 45 |
| Hospital | 32 |

Key findings:
- Providers: highest for GP (240), lowest for Hospital (32).

Scope: source: provider master list.
Notes: duplicate provider records are merged.

```sql
SELECT COALESCE(p.provider_type, 'Unknown') AS provider_type, COUNT(DISTINCT p.canonical_provider_id) AS provider_count FROM provider_dim AS p GROUP BY 1 ORDER BY provider_count DESC, provider_type
```

Time: 0.7s | models: none | tokens: 0 | path: Decision layer (code, 15.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (4 rows, 93 ms) > Answer formatting

## Q6. What are the top 10 diagnoses by number of claims?

| ICD | Diagnosis | Claims |
|---|---|---|
| X001 | Acute upper respiratory infection - variant 1 | 6,296 |
| X002 | Essential hypertension - variant 1 | 3,991 |
| X003 | Type 2 diabetes - variant 1 | 2,949 |
| X004 | Acute gastroenteritis - variant 1 | 2,528 |
| X005 | Low back pain - variant 1 | 1,989 |
| X006 | Allergic rhinitis - variant 1 | 1,806 |
| X007 | Migraine - variant 1 | 1,651 |
| X008 | Urinary tract infection - variant 1 | 1,515 |
| X009 | Dermatitis - variant 1 | 1,345 |
| X010 | Asthma - variant 1 | 1,285 |

Key findings:
- Claims: highest for Acute upper respiratory infection - variant 1 (6,296), lowest for Asthma - variant 1 (1,285).

Scope: status: all except voided (default for counts).

```sql
SELECT dg.icd_code AS icd_code, COALESCE(dg.diagnosis, 'Unknown ICD') AS diagnosis, COUNT(DISTINCT c.claim_id) AS claim_count FROM claim_current AS c JOIN diagnosis_dim AS dg ON dg.claim_id = c.claim_id WHERE c.status <> 'voided' GROUP BY 1, 2 ORDER BY claim_count DESC, diagnosis LIMIT 10
```

Time: 0.7s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (10 rows, 141 ms) > Answer formatting

## Q7. Which specialty has the highest claim volume?

| Specialty | Claims |
|---|---|
| General Practice | 20,939 |

Scope: status: all except voided (default for counts).
Notes: 20,590 claims with an unknown specialty were left out of this ranking.

```sql
SELECT COALESCE(dd.specialty, 'Unknown') AS specialty, COUNT(DISTINCT c.claim_id) AS claim_count FROM claim_current AS c LEFT JOIN doctor_dim AS dd ON dd.doctor_id = c.doctor_id WHERE c.status <> 'voided' AND NOT dd.specialty IS NULL GROUP BY 1 ORDER BY claim_count DESC, specialty LIMIT 1
```
```sql
SELECT COUNT(DISTINCT c.claim_id) AS excluded_claims FROM claim_current AS c LEFT JOIN doctor_dim AS dd ON dd.doctor_id = c.doctor_id WHERE c.status <> 'voided' AND NOT (NOT dd.specialty IS NULL)
```

Time: 0.8s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (1 rows, 125 ms) > Answer formatting

## Q8. Compare Singapore and Malaysia on claim amount and visit volume, monthly, last 6 months.

| Month | Country | Claim amount (SGD) | Visits |
|---|---|---|---|
| 2026-05 | MY | 21,337.64 | 293 |
| 2026-05 | SG | 36,440.36 | 463 |
| 2026-06 | MY | 25,976.60 | 304 |
| 2026-06 | SG | 36,988.88 | 467 |
| 2026-07 | MY | 28,200.13 | 335 |
| 2026-07 | SG | 39,504.44 | 455 |
| 2026-08 | MY | 24,392.44 | 300 |
| 2026-08 | SG | 41,076.07 | 463 |
| 2026-09 | MY | 22,473.15 | 291 |
| 2026-09 | SG | 38,695.87 | 460 |
| 2026-10 | MY | 24,849.50 | 291 |
| 2026-10 | SG | 33,411.69 | 407 |

Key findings:
- Claim amount (SGD): SG was higher in 6 of 6 months; MY peaked in 2026-07, SG peaked in 2026-08.
- Visits: SG was higher in 6 of 6 months; MY peaked in 2026-07, SG peaked in 2026-06.

Scope: status: approved (default for amounts); last 6 complete months by visit date: 2026-05-01 to 2026-10-31.

```sql
SELECT STRFTIME(DATE_TRUNC('MONTH', c.visit_date), '%Y-%m') AS month, COALESCE(p.country_code, 'Unknown') AS country, ROUND(SUM(c.claim_amt_sgd), 2) AS amount_sgd_sum, COUNT(DISTINCT c.claim_id) AS visit_count FROM claim_current AS c LEFT JOIN provider_dim AS p ON p.provider_id = c.provider_id WHERE c.status = 'approved' AND c.visit_date >= CAST('2026-05-01' AS DATE) AND c.visit_date < CAST('2026-11-01' AS DATE) AND c.visit_date <= CAST('2026-11-30' AS DATE) AND p.country_code IN ('SG', 'MY') GROUP BY 1, 2 ORDER BY month, country
```

Time: 0.7s | models: none | tokens: 0 | path: Decision layer (code, 0.0 ms) > Value normalizer (93 ms) > SQL compiler (0 ms) > SQL executed (12 rows, 77 ms) > Answer formatting

## Q9. How many claims did we reject last quarter?

**Claims: 690**

Scope: status: rejected; last quarter by rejection date: 2026-07-01 to 2026-09-30.

```sql
SELECT COUNT(DISTINCT c.claim_id) AS claim_count FROM claim_current AS c WHERE c.status IN ('rejected') AND c.rejected_date >= CAST('2026-07-01' AS DATE) AND c.rejected_date < CAST('2026-10-01' AS DATE)
```

Time: 0.7s | models: none | tokens: 0 | path: Decision layer (code, 16.0 ms) > Value normalizer (0 ms) > SQL compiler (0 ms) > SQL executed (1 rows, 93 ms) > Answer formatting

## Q10. Show me the diagnosis notes for the highest-value claim.

Diagnosis notes are restricted free text, so I can't show them. I can answer from the structured data instead, for example: the diagnoses recorded on the highest-value claim, or top diagnoses by number of claims.


Time: 0.6s | models: none | tokens: 0 | path: Refused: restricted free-text notes (no model call, no SQL)

