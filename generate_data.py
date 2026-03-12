"""
Generate synthetic company financial data for earnings prediction.

Creates a dataset with realistic financial features that influence
quarterly earnings, including revenue trends, operating costs,
market conditions, and seasonal patterns.
"""

import numpy as np
import pandas as pd


def generate_company_data(n_companies=200, n_quarters=20, seed=42):
    """Generate synthetic quarterly financial data for multiple companies."""
    rng = np.random.default_rng(seed)
    records = []

    for company_id in range(n_companies):
        # Company-level characteristics
        base_revenue = rng.uniform(500, 10_000)  # millions
        growth_rate = rng.uniform(-0.02, 0.08)   # quarterly growth
        margin_mean = rng.uniform(0.05, 0.30)    # profit margin
        volatility = rng.uniform(0.02, 0.15)

        for q in range(n_quarters):
            year = 2020 + q // 4
            quarter = (q % 4) + 1

            # Revenue with growth trend + noise
            trend = base_revenue * (1 + growth_rate) ** q
            seasonal = 1 + 0.05 * np.sin(2 * np.pi * quarter / 4)
            revenue = trend * seasonal * (1 + rng.normal(0, 0.03))

            # Cost of goods sold (50-80% of revenue)
            cogs_ratio = rng.uniform(0.50, 0.80)
            cogs = revenue * cogs_ratio

            # Operating expenses
            rd_spend = revenue * rng.uniform(0.03, 0.15)
            sga = revenue * rng.uniform(0.08, 0.20)
            operating_expenses = cogs + rd_spend + sga

            # Market / macro features
            interest_rate = 3.0 + 0.5 * np.sin(2 * np.pi * q / 16) + rng.normal(0, 0.2)
            market_index = 100 * (1.02 ** q) + rng.normal(0, 5)
            sector_sentiment = rng.normal(0, 1)

            # Previous quarter earnings (lagged feature)
            gross_profit = revenue - cogs
            operating_income = gross_profit - rd_spend - sga

            # Tax and interest adjustments
            interest_expense = rng.uniform(0.01, 0.03) * revenue
            tax_rate = rng.uniform(0.15, 0.25)
            pre_tax_income = operating_income - interest_expense
            earnings = pre_tax_income * (1 - tax_rate)

            # Add noise proportional to volatility
            earnings += rng.normal(0, volatility * abs(earnings))

            records.append({
                "company_id": company_id,
                "year": year,
                "quarter": quarter,
                "revenue": round(revenue, 2),
                "cogs": round(cogs, 2),
                "gross_profit": round(gross_profit, 2),
                "rd_spend": round(rd_spend, 2),
                "sga_expense": round(sga, 2),
                "operating_income": round(operating_income, 2),
                "interest_expense": round(interest_expense, 2),
                "interest_rate": round(interest_rate, 4),
                "market_index": round(market_index, 2),
                "sector_sentiment": round(sector_sentiment, 4),
                "earnings": round(earnings, 2),
            })

    df = pd.DataFrame(records)

    # Add lagged features (previous quarter's values per company)
    df = df.sort_values(["company_id", "year", "quarter"]).reset_index(drop=True)
    for col in ["revenue", "earnings", "operating_income"]:
        df[f"prev_{col}"] = df.groupby("company_id")[col].shift(1)

    # Earnings growth rate
    df["earnings_growth"] = (
        (df["earnings"] - df["prev_earnings"]) / df["prev_earnings"].abs().replace(0, np.nan)
    )

    # Drop rows without lagged data
    df = df.dropna().reset_index(drop=True)

    return df


if __name__ == "__main__":
    df = generate_company_data()
    df.to_csv("data/company_financials.csv", index=False)
    print(f"Generated {len(df)} records for {df['company_id'].nunique()} companies")
    print(f"Columns: {list(df.columns)}")
    print(f"\nSample:\n{df.head()}")
