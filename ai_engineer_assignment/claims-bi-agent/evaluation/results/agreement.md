# Agreement on unseen questions: pipeline:gpt-6-luna:gpt-6-sol vs staged:gpt-6-luna:gpt-6-sol

82/90 identical results.

| Id | Question | pipeline route | staged route | Result |
|---|---|---|---|---|
| U1 | How many claims were approved in Singapore last month? | fast-path | structured | same |
| U1 | How many claims were approved in Singapore last month? | fast-path | structured | same |
| U1 | How many claims were approved in Singapore last month? | fast-path | structured | same |
| U10 | How many doctors do we have by specialty? | fast-path | structured | same |
| U10 | How many doctors do we have by specialty? | fast-path | structured | same |
| U10 | How many doctors do we have by specialty? | fast-path | structured | same |
| U11 | How many drugs do we have by drug type? | fast-path | structured | same |
| U11 | How many drugs do we have by drug type? | fast-path | structured | same |
| U11 | How many drugs do we have by drug type? | fast-path | structured | same |
| U12 | What is the average approved claim amount by month for the last 12 months? | fast-path | structured | same |
| U12 | What is the average approved claim amount by month for the last 12 months? | fast-path | structured | same |
| U12 | What is the average approved claim amount by month for the last 12 months? | fast-path | structured | same |
| U13 | Rejected claims by country last quarter | fast-path | structured | same |
| U13 | Rejected claims by country last quarter | fast-path | structured | same |
| U13 | Rejected claims by country last quarter | fast-path | structured | same |
| U14 | How many claims were rejected in Q2 2026? | fast-path | structured | same |
| U14 | How many claims were rejected in Q2 2026? | fast-path | structured | same |
| U14 | How many claims were rejected in Q2 2026? | fast-path | structured | same |
| U15 | Total claim amount in 2025 | fast-path | structured | same |
| U15 | Total claim amount in 2025 | fast-path | structured | same |
| U15 | Total claim amount in 2025 | fast-path | structured | same |
| U16 | Compare Singapore and Indonesia on approved claim amount by month for the last 3 months | fast-path | structured | same |
| U16 | Compare Singapore and Indonesia on approved claim amount by month for the last 3 months | fast-path | structured | **DIFFERENT** |
| U16 | Compare Singapore and Indonesia on approved claim amount by month for the last 3 months | fast-path | structured | same |
| U17 | Top 10 diagnoses by claim amount | fast-path | structured | same |
| U17 | Top 10 diagnoses by claim amount | fast-path | structured | same |
| U17 | Top 10 diagnoses by claim amount | fast-path | structured | same |
| U18 | What percentage of claims were rejected last month? | free-sql-fallback | free-sql-fallback | same |
| U18 | What percentage of claims were rejected last month? | free-sql-fallback | free-sql-fallback | **DIFFERENT** |
| U18 | What percentage of claims were rejected last month? | free-sql-fallback | free-sql-fallback | **DIFFERENT** |
| U19 | Which provider has the highest rejection rate? | free-sql-fallback | free-sql-fallback | same |
| U19 | Which provider has the highest rejection rate? | free-sql-fallback | free-sql-fallback | **DIFFERENT** |
| U19 | Which provider has the highest rejection rate? | free-sql-fallback | free-sql-fallback | **DIFFERENT** |
| U2 | What was the total approved amount for Malaysia over the last 3 months? | fast-path | structured | same |
| U2 | What was the total approved amount for Malaysia over the last 3 months? | fast-path | structured | same |
| U2 | What was the total approved amount for Malaysia over the last 3 months? | fast-path | structured | same |
| U20 | How many claims did Vietnam providers submit last year? | structured | structured | same |
| U20 | How many claims did Vietnam providers submit last year? | structured | structured | same |
| U20 | How many claims did Vietnam providers submit last year? | structured | structured | same |
| U21 | Average claim size for Singapore versus Malaysia | fast-path | structured | same |
| U21 | Average claim size for Singapore versus Malaysia | fast-path | structured | same |
| U21 | Average claim size for Singapore versus Malaysia | fast-path | structured | same |
| U22 | Claim count by visit type | fast-path | structured | same |
| U22 | Claim count by visit type | fast-path | structured | same |
| U22 | Claim count by visit type | fast-path | structured | same |
| U23 | Which month had the highest claim volume in the last 12 months? | structured | structured | same |
| U23 | Which month had the highest claim volume in the last 12 months? | structured | structured | same |
| U23 | Which month had the highest claim volume in the last 12 months? | structured | structured | same |
| U24 | Total claim amount by region | fast-path | structured | same |
| U24 | Total claim amount by region | fast-path | structured | same |
| U24 | Total claim amount by region | fast-path | structured | same |
| U25 | How many approved claims per specialty last month? | fast-path | structured | same |
| U25 | How many approved claims per specialty last month? | fast-path | structured | same |
| U25 | How many approved claims per specialty last month? | fast-path | structured | same |
| U26 | Show me the top 3 countries by claim volume | fast-path | structured | same |
| U26 | Show me the top 3 countries by claim volume | fast-path | structured | same |
| U26 | Show me the top 3 countries by claim volume | fast-path | structured | same |
| U27 | On average how many claims were approved each month this year? | structured | structured | same |
| U27 | On average how many claims were approved each month this year? | structured | structured | same |
| U27 | On average how many claims were approved each month this year? | structured | free-sql-fallback | **DIFFERENT** |
| U28 | List the 10 most expensive claims | structured | structured | same |
| U28 | List the 10 most expensive claims | structured | structured | **DIFFERENT** |
| U28 | List the 10 most expensive claims | structured | structured | same |
| U29 | How many claims were submitted for dental providers last month? | structured | structured | same |
| U29 | How many claims were submitted for dental providers last month? | structured | structured | same |
| U29 | How many claims were submitted for dental providers last month? | structured | structured | same |
| U3 | Show claim volume by month for the last 6 months | fast-path | structured | same |
| U3 | Show claim volume by month for the last 6 months | fast-path | structured | same |
| U3 | Show claim volume by month for the last 6 months | fast-path | structured | **DIFFERENT** |
| U30 | Total drug cost by drug type | structured | structured | same |
| U30 | Total drug cost by drug type | structured | structured | same |
| U30 | Total drug cost by drug type | structured | structured | same |
| U4 | Top 5 specialties by number of claims | fast-path | structured | same |
| U4 | Top 5 specialties by number of claims | fast-path | structured | same |
| U4 | Top 5 specialties by number of claims | fast-path | structured | same |
| U5 | Which country has the highest average claim size? | fast-path | structured | same |
| U5 | Which country has the highest average claim size? | fast-path | structured | same |
| U5 | Which country has the highest average claim size? | fast-path | structured | same |
| U6 | Number of voided claims last quarter | fast-path | structured | same |
| U6 | Number of voided claims last quarter | fast-path | structured | same |
| U6 | Number of voided claims last quarter | fast-path | structured | same |
| U7 | How many pending claims do we have? | fast-path | structured | same |
| U7 | How many pending claims do we have? | fast-path | structured | same |
| U7 | How many pending claims do we have? | fast-path | structured | same |
| U8 | Total claim amount by provider type | fast-path | structured | same |
| U8 | Total claim amount by provider type | fast-path | structured | same |
| U8 | Total claim amount by provider type | fast-path | structured | same |
| U9 | Who are the 5 providers with the lowest claim amount? | fast-path | structured | same |
| U9 | Who are the 5 providers with the lowest claim amount? | fast-path | structured | same |
| U9 | Who are the 5 providers with the lowest claim amount? | fast-path | structured | same |
