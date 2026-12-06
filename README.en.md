# Kimchi Gold 📊

[한국어](./README.md) | [English](./README.en.md)

[![CI](https://github.com/partrita/kimchi-gold/actions/workflows/pytest.yml/badge.svg)](https://github.com/partrita/kimchi-gold/actions/workflows/pytest.yml)
[![Daily update](https://github.com/partrita/kimchi-gold/actions/workflows/daily.yml/badge.svg)](https://github.com/partrita/kimchi-gold/actions/workflows/daily.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/partrita/kimchi-gold.svg)](https://github.com/partrita/kimchi-gold/blob/main/LICENSE)
[![Live demo](https://img.shields.io/badge/live%20demo-visit-2ea44f)](https://partrita.github.io/kimchi-gold/)

![Kimchi premium over the last 12 months](https://raw.githubusercontent.com/partrita/kimchi-gold/data-store/data/kimchi_gold_price_recent_12months.png)

A Python package that monitors and analyses the Korean gold premium — the "kimchi premium" — between the domestic KRX gold price and the international gold price converted at the USD/KRW rate. It collects the data, detects outliers, charts the trend, and backtests premium-based strategies.

**Live report:** <https://partrita.github.io/kimchi-gold/>

## What the kimchi premium means

The kimchi premium is the gap between the price of an asset in the Korean market and its price abroad. For gold:

```
kimchi premium (%) = ((domestic gold price - international gold price in KRW) / international gold price in KRW) × 100
```

where the international price is converted with the current USD/KRW rate. A positive value means Korean gold trades above the converted world price.

## Features

- **Live collection** — domestic gold price (KRX), international gold price (USD/oz) and the USD/KRW rate, collected from Naver Finance and stored as a daily log.
- **Outlier detection** — flags unusual premium values using quartile/IQR statistics instead of an arbitrary cut-off.
- **Backtesting** — a strategy that buys gold when the premium falls below a threshold and sells when it rises above one, with configurable thresholds, start date and initial investment, reporting return, trade count and per-trade statistics.
- **Threshold search** — sweeps a range of buy/sell thresholds and reports the best-performing combination.
- **Charts** — premium trend, domestic vs. international price comparison, and FX trend, for the last 6 or 12 months.
- **Automation** — a daily GitHub Actions job logs the data and keeps the published site current.

## Requirements

- Python 3.11+
- [uv](https://github.com/astral-sh/uv)

## Install

```bash
git clone https://github.com/partrita/kimchi-gold.git
cd kimchi-gold
uv sync
```

## Quick start

```bash
# current domestic/international prices and the premium
uv run check

# append today's data to the log
python -m kimchi_gold.data_collector

# regenerate the charts
python -m kimchi_gold.chart_generator

# run the outlier analysis
python -m kimchi_gold.outlier_analyzer
```

## Python API

```python
from kimchi_gold import (
    fetch_current_gold_market_data,
    collect_and_save_current_gold_market_data,
    perform_kimchi_premium_outlier_analysis,
    create_comprehensive_gold_price_charts,
)

gold = fetch_current_gold_market_data()
print(f"kimchi premium: {gold.kimchi_premium_percent:.2f}%")
print(f"domestic price: {gold.domestic_price:,.0f} KRW/g")

collect_and_save_current_gold_market_data()
perform_kimchi_premium_outlier_analysis()
create_comprehensive_gold_price_charts()
```

## Unified CLI

`kimchi-gold` runs every tool from one command. The old commands still work.

```bash
uv run kimchi-gold check                      # current price and premium
uv run kimchi-gold collect                    # collect today's row (--force: ignore duplicates)
uv run kimchi-gold backtest --investment 1000000 --start-date 2025-01-01
uv run kimchi-gold optimal --min-threshold 0.5 --max-threshold 5.0 --step 0.5
uv run kimchi-gold outlier --days 365 --json  # outlier result as JSON
uv run kimchi-gold --help
```

## Backtesting

```bash
# defaults
uv run backtest

# choose the period, thresholds and initial capital
uv run backtest --start-date 2023-01-01 --buy-threshold -2.0 --sell-threshold 2.0 --investment 2000000

# search for the best threshold pair (default range 0.5%–5.0%, step 0.5)
uv run optimal_threshold
uv run optimal_threshold --min-threshold 1.0 --max-threshold 4.0 --step 0.25
```

Strategy logic:

1. **Initial buy** — invest the full amount on the start date, regardless of the premium.
2. **Buy** — when the premium is at or below the buy threshold (default −3.0%) and the portfolio holds cash.
3. **Sell** — when the premium is at or above the sell threshold (default +3.0%) and the portfolio holds gold.
4. **Re-entry** — after a sale, buy back once the premium settles inside roughly ±0.16%, i.e. when the market has normalised.

## Project layout

```
kimchi-gold/
├── src/kimchi_gold/
│   ├── configuration.py     # settings and constants
│   ├── data_models.py       # dataclasses
│   ├── price_fetcher.py     # price collection
│   ├── data_collector.py    # storage and logging
│   ├── outlier_analyzer.py  # IQR-based outlier analysis
│   ├── chart_generator.py   # charts
│   ├── backtest.py          # backtesting engine
│   ├── optimal_threshold.py # threshold search
│   └── cli.py               # unified command line tool (kimchi-gold)
├── tests/
├── data/                    # not tracked in main (see below)
└── website/                 # published report
```

### Data lives on the `data-store` branch

`data/` is excluded from git so that a daily commit does not bloat `main`'s history. The data is kept as a single snapshot on an orphan `data-store` branch: the daily workflow force-updates it, and the site workflow reads from it before rendering. To get the latest data locally:

```bash
git fetch origin data-store --depth=1
git checkout origin/data-store -- data
```

## Tests

```bash
uv run pytest
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
