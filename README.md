# vnl-poland-serve-analysis
An analysis of Poland's volleyball serves during the 2025 VNL
# Poland serve analysis, 2025 VNL Finals

A personal statistics project analysing 225 Poland serves across three matches at the 2025 Volleyball Nations League Finals (Japan, Brazil, Italy). It uses Excel, SQL Server, Python and SAS to ask what influences whether a serve leads to a break point (Poland wins the rally) or a side-out (the receiving team wins it).

The full write-up, including method, findings and limitations, is in the report PDF in this repository.

## Data

I coded every Poland serve in the three matches by hand and recorded it in Excel: serve type, target zone (1-6), server (shirt number), service outcome, reception quality, score and rally result. There are 225 serves in total (Japan 75, Brazil 77, Italy 73). `serves_clean.csv` is the cleaned export used by the SQL and SAS scripts.

## Key findings

- Poland won a break point on 98 of 225 serves (43.6%).
- Reception quality showed the clearest pattern (chi-square p < 0.001). It is graded after the serve lands, so it describes the outcome of the serve rather than a choice the server makes, and it is not used as a predictor.
- Serve type (p = 0.40) and target zone (p = 0.13) showed no statistically significant differences.
- Zone 1 against zone 6 is suggestive only: odds ratio 1.90 (95% CI 0.98 to 3.66, p = 0.057). It stays similar after adjusting for serve type (2.06) or server (2.34), but neither combined model beats the null, so it is not conclusive.
- Serve type and server overlap almost completely (Cramer's V = 0.90), so they were tested in separate models.
- Clustering the seven servers with at least 15 serves by their reception mix gave three groups. This is exploratory only.

## Repository contents

| File | What it does |
|---|---|
| `serve_analysis.py` | Loads the workbook, runs data checks, summarises break point rates with confidence intervals, runs chi-square tests and the zone logistic regression, draws charts, and writes `serves_clean.csv` |
| `serve_model.py` | Logistic models (zone, zone + serve type, zone + server), assumption checks, and k-means clustering of servers |
| `serve_model_output.txt` | Saved output from `serve_model.py` |
| `serve_queries.sql` | T-SQL schema (lookup tables, foreign keys, data dictionary), data load, aggregation queries with joins, and validation queries |
| `serve_analysis.sas` | PROC LOGISTIC versions of the three models, for cross-checking the Python results |
| `serves_clean.csv` | Cleaned data |
| `break_point_rates.png` | Break point rate by reception quality, zone and serve type |

## How to run

**Python** (needs pandas, numpy, scipy, statsmodels, scikit-learn, matplotlib, openpyxl). Put the Excel workbook in the same folder, then:

```
python serve_analysis.py
python serve_model.py
```

Both accept a path to the workbook as an argument. `serve_model.py` imports from `serve_analysis.py`, so keep them together.

**SQL Server.** Create a database, set the file path in the `BULK INSERT` statement to the location of `serves_clean.csv`, and run `serve_queries.sql`. The results should match the report (225 serves, 98 break points, 43.6%). I ran this on SQL Server Express.

**SAS.** Upload `serves_clean.csv` and `serve_analysis.sas` to SAS Studio, set the `datafile` path in the first step, and run. Status: written to mirror the Python models, not yet run.

## Limitations

One tournament stage and one team, with small samples for some servers and zones. Coding was done manually by one person with no second-coder check. There is no control for rally context such as score pressure, and serves within a set may not be independent. Results are descriptive and indicative only.
