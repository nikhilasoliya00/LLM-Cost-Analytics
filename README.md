# LLM Cost Analytics

An end-to-end analysis of what a made-up company spends on language-model APIs, using SQL and Python. The company has 13 internal AI tools used by 5 teams. The goal is to answer the questions a finance or engineering lead would ask: why spend doubled, which tools cost the most, where money is wasted, whether teams are within budget, and what to fix first. The analysis ends with a priced savings plan and a December forecast.

> **Note:** All data in this project is simulated (`generate_usage_data.py`, fixed seed) and the prices are illustrative. No real company, billing export or vendor price list was used. The project shows the method, and the numbers do not describe any real company.

## Project Objectives

- Explain the growth in AI spend and what is driving it
- Find which tools and models take most of the money
- Break each tool's cost into uncached input, cached input and output to see which side to optimise
- Detect prompt growth, missing caching and failed-request waste
- Find unusual days without flagging every weekend, and tell an incident from a normal monthly pattern
- Compare spend with team budgets and forecast the next month with an interval
- Price a savings plan and avoid double counting overlapping savings

## Repository Structure

```
LLM-Cost-Analytics/
├── dataset/
│   ├── usage_daily.csv              # Daily requests and tokens per tool and model (4,252 rows)
│   ├── features.csv                 # The 13 AI tools: team, task type, complexity
│   ├── model_prices.csv             # Illustrative price per 1M tokens for 3 model tiers
│   └── team_budgets.csv             # Monthly budget per team
├── sql/
│   └── llm_cost_analysis.sql        # 13 named queries used by the notebook
├── images/                          # Charts used in this README
├── generate_usage_data.py           # Creates the simulated data (fixed seed)
├── build_database.py                # Loads the CSVs into SQLite and creates a cost view
├── llm_cost_analysis.ipynb          # Analysis with outputs, charts and what-if costs
├── requirements.txt
├── .gitignore
└── README.md
```

## Dataset

The data is **simulated**. `generate_usage_data.py` creates a daily usage export for a company with 13 AI tools between 1 January and 30 November 2026. The prices are illustrative and are not any vendor's price list. A fixed seed makes the files reproducible, and the generator plants realistic problems (oversized models, missing caching, a prompt that keeps growing, a retry storm) so the analysis has something to find.

| Table | Rows | Content |
|-------|------|---------|
| usage_daily | 4,252 | Per day, tool and model: requests, input tokens, cached input tokens, output tokens, failed requests |
| features | 13 | Tool name, team, task type, complexity and the share of the prompt that never changes |
| model_prices | 3 | Price per 1M tokens for input, cached input and output on the large, medium and small model |
| team_budgets | 5 | Monthly budget per team |

Things to know about the data:
- The cost of each row is worked out in a SQL view from the token counts and the price table
- Cached input tokens are billed at 10% of the normal input price
- `in-app-assistant` launched on 1 April, so it has no data before that
- The static prompt share is an assumption, as it would come from a prompt audit in a real company
- There is no quality or latency data

## Methodology

**1. Database**: `build_database.py` loads the four tables into SQLite and creates the view `usage_cost` with the cost of every row.

**2. Data checks**: Cached tokens never exceed input tokens, failures never exceed requests, there are no duplicates, unknown models or missing days.

**3. SQL analysis**: `sql/llm_cost_analysis.sql` holds 13 queries using CTEs, window functions (`lag`, cumulative `sum` for the Pareto share), joins, a tier-mapping CTE and conditional aggregation: monthly spend with change versus the previous month, spend by team, feature and model, cost split by token type, cache hit rate against what is possible, failed-request waste, budget versus actual.

**4. Prompt growth**: A linear trend on average input tokens per request, with a confidence interval for the slope, compared with every other tool.

**5. Anomaly check**: Each tool's daily spend is compared with the median of the same weekday over the previous 4 weeks. Days at 1.8 times that level are flagged, and a feature's first 90 days are skipped.

**6. What-if costs**: November's token counts are re-priced under each change (one model tier down, higher cache share, shorter prompts). A combined estimate applies all changes together because the savings overlap.

**7. Forecast**: A straight-line trend on the last 6 months of daily spend, with a 95% prediction interval.

## Key Results

| KPI | Value |
|-----|-------|
| Total spend, Jan-Nov 2026 | $542,309 |
| Monthly spend, January vs November | $32.8k vs $61.1k (+86%) |
| Share of spend on the large model | 80.3% (37.6% of requests) |
| Features making up 83.5% of spend | 6 of 13 |
| Estimated waste from failed requests | $7.6k (1.4% of spend) |
| Combined monthly saving from the plan | $14.5k (23.7% of November spend) |
| November spend vs total budget | 126% |
| December forecast | $64.4k (95% interval $61.7k to $67.1k) |

### Visuals

| Monthly spend by team and cost per 1,000 requests | Spend by feature |
|---|---|
| ![Monthly spend](images/monthly_spend_by_team.png) | ![Spend by feature](images/spend_by_feature.png) |

| Prompt growth in docs-qa | Retry storm |
|---|---|
| ![Prompt growth](images/prompt_growth_docs_qa.png) | ![Retry storm](images/retry_storm_anomaly.png) |

| Savings opportunities | Budget and forecast |
|---|---|
| ![Savings](images/savings_opportunities.png) | ![Budget and forecast](images/budget_forecast.png) |

### Insights

- Spend per day rose 92% from January to November, and almost all of it came in April to June, when Product launched `in-app-assistant`. That tool is now 34% of spend. Growth since July is under 2% a month.
- The large model handles 37.6% of requests and costs 80.3% of the money, so any serious saving comes from it.
- `ticket-tagging` is a simple classification task, yet it is the fourth biggest cost ($69.3k) because it runs 12.4 million requests on the large model. 93% of its bill is uncached input and it caches nothing, although 85% of its prompt never changes.
- `docs-qa` prompts grew from 2,648 to 4,117 tokens per request (+55%, trend 147 tokens a month, 95% CI 141 to 153). Every other tool stayed within 1% of its January level.
- A retry storm on 12 to 14 August in `code-review-bot` pushed spend to 2.3 to 2.65 times normal, with 35% of requests failing. The same check also flags the last two days of every month in `report-narratives`. That is the Finance month-end close and not an incident.
- Moving `log-triage` from the medium to the small model cut its cost per 1,000 requests by 67.9% with the same prompts. The data cannot show whether the answers stayed as good.
- Four of five teams are over budget in November. Product is at 171% because its budget was set before the launch.

### Recommendations

1. Turn on caching first for `in-app-assistant`, `code-review-bot` and `lead-summaries`, since caching has no quality risk.
2. Test `ticket-tagging` and `lead-summaries` on the next model tier down with a labelled sample. Together they are worth $8.3k a month.
3. Add a retry limit, back-off and a failure-rate alert to `code-review-bot`.
4. Review the `docs-qa` prompt and cap the retrieved context.
5. Reset the Product budget to match the launch and report spend per request next to total spend.

> **Note:** The data is simulated and the prices are illustrative, so the figures show how the analysis works and do not describe any real company. The model-downgrade savings are upper bounds until the quality is tested. Some providers only cache prompts above a minimum length, so the `ticket-tagging` caching saving ($4,270 a month) may not be available. Without it the combined saving is $13.4k a month (22.0%). The forecast uses six data points and a straight line, so its interval is probably too narrow.

## Getting Started

```bash
# 1. Clone the repository
git clone https://github.com/nikhilasoliya00/LLM-Cost-Analytics.git
cd LLM-Cost-Analytics

# 2. (Optional) create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) recreate the datasets
python generate_usage_data.py

# 5. Build the SQLite database from the CSV files
python build_database.py

# 6. Open the notebook
jupyter notebook llm_cost_analysis.ipynb
```

The SQL queries can also be run on their own against `llm_costs.db` with any SQLite client.

## Tech Stack

SQL (SQLite), Python, Pandas, NumPy, SciPy, Matplotlib, Seaborn, Jupyter Notebook

## Author

**Nikhil Asoliya**: [GitHub](https://github.com/nikhilasoliya00)
