"""Loads the CSV files in dataset/ into a SQLite database (llm_costs.db)."""
import os
import sqlite3

import pandas as pd

DB = "llm_costs.db"
TABLES = {
    "usage_daily": "dataset/usage_daily.csv",
    "features": "dataset/features.csv",
    "model_prices": "dataset/model_prices.csv",
    "team_budgets": "dataset/team_budgets.csv",
}


def main():
    if os.path.exists(DB):
        os.remove(DB)
    conn = sqlite3.connect(DB)
    for name, path in TABLES.items():
        df = pd.read_csv(path)
        df.to_sql(name, conn, index=False)
        print(f"{name}: {len(df):,} rows")

    conn.executescript(
        """
        create index idx_usage_date on usage_daily(date);
        create index idx_usage_feature on usage_daily(feature);

        -- One row per feature, model and day with the cost worked out from the price table.
        -- Cached input tokens are billed at the cached price, the rest of the input at the normal price.
        create view usage_cost as
        select u.*,
               (u.input_tokens - u.cached_input_tokens) * p.input_per_1m / 1e6
             + u.cached_input_tokens * p.cached_input_per_1m / 1e6
             + u.output_tokens * p.output_per_1m / 1e6 as cost_usd
        from usage_daily u
        join model_prices p on p.model = u.model;
        """
    )
    conn.commit()
    conn.close()
    print(f"created {DB}")


if __name__ == "__main__":
    main()
