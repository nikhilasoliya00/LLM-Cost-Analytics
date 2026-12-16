"""Creates the simulated AI usage and billing data used in this project.

The data is synthetic. It imitates the daily usage export of a company that uses
language models in 13 internal tools. All prices are illustrative and are not any
vendor's price list. A fixed seed makes the files reproducible.
"""
import numpy as np
import pandas as pd

SEED = 2026
START, END = "2026-01-01", "2026-11-30"

# Illustrative prices in USD per 1 million tokens
PRICES = pd.DataFrame(
    [
        ("model-large", 10.00, 1.00, 40.00),
        ("model-medium", 2.50, 0.25, 10.00),
        ("model-small", 0.80, 0.08, 3.20),
    ],
    columns=["model", "input_per_1m", "cached_input_per_1m", "output_per_1m"],
)

# feature, team, task_type, complexity, model, static_prompt_share, requests_per_day_in_jan,
# monthly_growth, avg_input_tokens, avg_output_tokens, share_of_static_prompt_cached, failure_rate
FEATURES = [
    ("support-chat-assistant", "Support", "chat", "complex", "model-large", 0.45, 9000, 0.030, 1800, 320, 0.85, 0.012),
    ("ticket-tagging", "Support", "classification", "simple", "model-large", 0.85, 40000, 0.020, 520, 10, 0.00, 0.008),
    ("reply-drafting", "Support", "generation", "medium", "model-medium", 0.50, 12000, 0.020, 1100, 220, 0.80, 0.010),
    ("lead-summaries", "Sales", "summarisation", "simple", "model-large", 0.30, 6000, 0.015, 2200, 120, 0.30, 0.010),
    ("call-summaries", "Sales", "summarisation", "medium", "model-medium", 0.10, 3500, 0.040, 6500, 400, 0.50, 0.015),
    ("email-personaliser", "Sales", "generation", "medium", "model-medium", 0.40, 15000, 0.025, 700, 180, 0.70, 0.010),
    ("code-review-bot", "Engineering", "code", "complex", "model-large", 0.35, 4000, 0.030, 5200, 700, 0.60, 0.015),
    ("docs-qa", "Engineering", "rag-qa", "medium", "model-medium", 0.20, 10000, 0.030, 2600, 260, 0.10, 0.012),
    ("log-triage", "Engineering", "classification", "simple", "model-medium", 0.70, 60000, 0.020, 380, 12, 0.50, 0.006),
    ("invoice-extraction", "Finance", "extraction", "simple", "model-medium", 0.50, 5000, 0.010, 1500, 150, 0.60, 0.020),
    ("report-narratives", "Finance", "generation", "complex", "model-large", 0.30, 800, 0.010, 4200, 900, 0.50, 0.010),
    ("in-app-assistant", "Product", "chat", "complex", "model-large", 0.40, 25000, 0.020, 1500, 300, 0.40, 0.014),
    ("feedback-clustering", "Product", "classification", "simple", "model-small", 0.60, 20000, 0.020, 260, 20, 0.50, 0.008),
]
FEATURE_COLS = [
    "feature", "team", "task_type", "complexity", "default_model", "static_prompt_share",
    "base_requests", "monthly_growth", "avg_input", "avg_output", "cached_share", "failure_rate",
]

# Monthly budget per team in USD
BUDGETS = {"Support": 14000, "Sales": 7500, "Engineering": 12500, "Finance": 2500, "Product": 12000}

LOG_TRIAGE_SWITCH = pd.Timestamp("2026-07-01")      # log-triage moves from the medium to the small model
STORM_DAYS = pd.to_datetime(["2026-08-12", "2026-08-13", "2026-08-14"])  # retry storm in code-review-bot
ASSISTANT_LAUNCH = pd.Timestamp("2026-04-01")


def make_usage(seed=SEED):
    rng = np.random.default_rng(seed)
    days = pd.date_range(START, END, freq="D")
    rows = []
    for f in pd.DataFrame(FEATURES, columns=FEATURE_COLS).itertuples(index=False):
        for d in days:
            months = (d.year - 2026) * 12 + d.month - 1 + (d.day - 1) / 30
            if f.feature == "in-app-assistant":
                if d < ASSISTANT_LAUNCH:
                    continue
                since = (d - ASSISTANT_LAUNCH).days
                ramp = 1 / (1 + np.exp(-(since - 35) / 12))        # adoption curve over the first months
                level = f.base_requests * ramp * (1 + f.monthly_growth) ** (since / 30)
            else:
                level = f.base_requests * (1 + f.monthly_growth) ** months
            weekday = d.weekday()
            if f.feature in ("in-app-assistant", "feedback-clustering"):
                week = 1.0 if weekday < 5 else 0.85
            else:
                week = 1.0 if weekday < 5 else (0.45 if weekday == 5 else 0.35)
            if f.feature == "report-narratives" and d.day >= d.days_in_month - 1:
                week *= 2.5                                           # month-end close
            requests = level * week * rng.lognormal(0, 0.06)
            failure = f.failure_rate
            if f.feature == "code-review-bot" and d in STORM_DAYS:
                requests *= 2.6
                failure = 0.35
            requests = int(round(requests))
            if requests == 0:
                continue
            failed = int(rng.binomial(requests, failure))

            avg_input = f.avg_input
            if f.feature == "docs-qa":
                avg_input *= 1.045 ** months                          # prompts grow as more context is added
            input_tokens = int(requests * avg_input * rng.lognormal(0, 0.02))
            output_tokens = int(requests * f.avg_output * rng.lognormal(0, 0.03))
            cached = int(input_tokens * f.static_prompt_share * f.cached_share * rng.uniform(0.97, 1.0))

            model = f.default_model
            if f.feature == "log-triage" and d >= LOG_TRIAGE_SWITCH:
                model = "model-small"
            rows.append((d.date().isoformat(), f.team, f.feature, model, requests, input_tokens,
                         cached, output_tokens, failed))
    cols = ["date", "team", "feature", "model", "requests", "input_tokens",
            "cached_input_tokens", "output_tokens", "failed_requests"]
    return pd.DataFrame(rows, columns=cols)


def main():
    usage = make_usage()
    features = pd.DataFrame(FEATURES, columns=FEATURE_COLS)[
        ["feature", "team", "task_type", "complexity", "static_prompt_share"]
    ]
    budgets = pd.DataFrame(sorted(BUDGETS.items()), columns=["team", "monthly_budget_usd"])
    usage.to_csv("dataset/usage_daily.csv", index=False)
    features.to_csv("dataset/features.csv", index=False)
    PRICES.to_csv("dataset/model_prices.csv", index=False)
    budgets.to_csv("dataset/team_budgets.csv", index=False)
    print(f"usage_daily: {len(usage):,} rows, {usage['date'].min()} to {usage['date'].max()}")


if __name__ == "__main__":
    main()
