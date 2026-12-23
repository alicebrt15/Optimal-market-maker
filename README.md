# Optimal Market Maker

An event-driven, tick-level backtesting framework for market making on US equities (AAPL, NVDA).
It compares three quoting strategies (a naive benchmark, Avellaneda-Stoikov and Cartea-Jaimungal)
on ~130 trading days of microsecond L1 data (best bid/ask, sizes and trades), from September 2025
to March 2026, with realistic execution (queue position, latency, fees) and full P&L attribution,
including overnight SOFR funding in a multi-day mode.

## Strategies

| Strategy | Idea |
|---|---|
| **Naive** | Always join the best bid and ask. Benchmark with no inventory management, apart from the position limit. |
| **Avellaneda-Stoikov** | Quotes around a reservation price shifted against inventory: r = s − qγσ²(T−t). The shift scales with time to close. |
| **Cartea-Jaimungal** | Maximizes P&L minus a running inventory penalty φ = γσ²/2 and a terminal penalty α. The HJB equation reduces to a linear ODE, solved exactly with a matrix exponential. Buy and sell fill intensities are handled separately. |

## Architecture and pipeline

```mermaid
flowchart TD
    RAW["Raw tick data<br/>ticker=XXX_US_Equity/date=.../ticks.parquet"] --> DATA
    DATA["data.py<br/>regular session, off-exchange prints removed,<br/>trades signed buy/sell, .npz cache"]
    DATA -->|"day J-1"| CAL["kapparegression.py<br/>κ, A_ask, A_bid: regression of ln Λ(δ) on δ<br/>σ: realized volatility on a 1 s grid"]
    CAL --> STRAT["stat_tools.py<br/>Naive / Avellaneda-Stoikov / Cartea-Jaimungal<br/>quote table δ(t, inventory)"]
    DATA -->|"day J events"| SIM
    STRAT --> SIM["simu.py: execution engine (Numba)<br/>FIFO queue, 5 ms latency, lots of 100,<br/>inventory cap ±1,000 shares"]
    SIM --> TRK["tracker.py<br/>cash, inventory, P&L attribution,<br/>liquidation, SOFR funding"]
    RATES["Rates.xlsx (SOFR)"] --> TRK
    TRK --> CSV["resultats_backtest.csv<br/>resultats_multijours.csv"]
    CSV --> PLOT["plot_results.py<br/>γ selected in-sample (first 40 days),<br/>out-of-sample stats, figures"]
    PLOT --> RES["results/RESULTATS.md + charts"]
    DATA --> CORR["correlation.py<br/>AAPL/NVDA correlation and lead-lag"]
    CORR --> RES
```

**Walk-forward:** market parameters (κ, A, σ) are re-estimated every day on the previous day's data,
so there is no look-ahead. The risk aversion γ is chosen once, on the first 40 days, and results are
reported on the remaining ~90 days (out of sample).

## Modules

| File | Role |
|---|---|
| `data.py` | Loads and cleans the tick data: regular session only, off-exchange prints removed, quote sizes normalized, trades signed. Also loads SOFR rates from `Rates.xlsx`. Caches each day as `.npz`. |
| `kapparegression.py` | Calibrates the fill intensity Λ(δ) = A·e^(−κδ) by linear regression of ln Λ on quote depth δ (survival function of market-order depth). Estimates σ as realized volatility. |
| `stat_tools.py` | The three strategies: `NaiveStrategy`, `OptimalStrategy` (Avellaneda-Stoikov), `CarteaJaimungalStrategy`. Each produces a quote table by second and inventory level. |
| `simu.py` | Main script. Event-driven execution engine (Numba), intraday and multi-day modes, parallel runs over tickers, days, strategies and execution variants. |
| `tracker.py` | `MarketMakerPnL`: cash and inventory accounting, P&L attribution (spread, inventory, liquidation), overnight SOFR funding (ACT/360, actual nights, borrow fee on shorts). |
| `plot_results.py` | Selects γ in-sample (best Sharpe, or a risk target on average inventory), computes out-of-sample statistics and markouts, and writes `results/RESULTATS.md` and the charts. |
| `correlation.py` | Return correlation between AAPL and NVDA, from 100 ms to daily horizons, and lead-lag analysis. |

## Execution assumptions

- A new order joins the queue behind the displayed size at its price (FIFO). It fills when trades consume the queue ahead of it, or trade through its price.
- 5 ms latency on every order action (new, modify, cancel); the previous order can still be filled in the meantime. Sensitivity tests: 0, 1 and 50 ms latency, and a 3× longer queue.
- Lots of 100 shares, inventory capped at ±1,000 shares. At the cap, the strategy stops quoting the side that would increase the position.
- Intraday mode: flat at the close. Multi-day mode: inventory is carried overnight and financed at SOFR.
- Maker rebate 0.25 c/share, taker fee 0.30 c/share on liquidation.

## Key results (out of sample, net of fees)

| $/day | Naive | Avellaneda-Stoikov | Cartea-Jaimungal |
|---|---|---|---|
| AAPL | −862 | −1,437 | −781 |
| NVDA | −1,302 | −870 | −121 |

- **No strategy is profitable at 5 ms latency.** Adverse selection (1-second markout of −0.3 to −0.7 c/share) outweighs the spread captured plus the rebate.
- **Cartea-Jaimungal controls inventory far better:** about 25 shares on average, against about 600 for the naive strategy. On NVDA, its drawdown is 10× smaller.
- **At equal inventory risk**, Cartea-Jaimungal loses 1.2–7× less than Avellaneda-Stoikov.
- **Latency is the edge:** at zero latency, Cartea-Jaimungal becomes profitable on NVDA (+$505/day).
- **Multi-day mode:** SOFR funding is negligible ($0.2–6/day), but overnight risk roughly doubles P&L volatility for the strategies that hold inventory.
- **AAPL/NVDA correlation is weak** (about 0.3 at 10 s, 0.19 daily). NVDA leads slightly (100–500 ms), but the signal is too small to exploit.

Full tables and charts are in `results/`.

## Run

```
pip install -r requirement.txt
python simu.py                     # full walk-forward backtest, 2 tickers x ~130 days (~20 min, multiprocess)
python simu.py --quick             # 10 AAPL days, quick test
python simu.py --mode multijours   # inventory carried overnight + SOFR funding
python plot_results.py             # tables and charts -> results/  (--show for an interactive plotly dashboard)
python correlation.py              # AAPL/NVDA correlation and lead-lag -> results/correlation.png
```

## Limitations

- Top-of-book consolidated data only: no depth and no direct exchange feeds, so queue position and latency are approximations.
- Data start mid-afternoon (13:30/14:30 ET), so in multi-day mode the "overnight" move also includes the next morning.
- No market impact from the strategy's own orders.
- The terminal penalty α is set by hand, and the selected γ for Cartea-Jaimungal sits at the edge of the tested grid.
- Two stocks only.

## Next steps

- Add a short-term signal (order book imbalance, microprice, futures/ETF lead) to skew or pull quotes and reduce adverse selection.
- Use depth-of-book data.
- Calibrate α on observed liquidation costs and extend the γ grid.

## Data

The tick data come from a professional source under licence and are not included in this repository.
To rerun the backtest, place them as `ticker=AAPL_US_Equity/date=YYYY-MM-DD/ticks.parquet` (same for NVDA)
at the root of the project. Daily SOFR rates are in `Rates.xlsx`.

The backtest outputs (`resultats_backtest.csv`, `resultats_multijours.csv`: one row per day,
strategy and variant) and all generated tables and charts (`results/`) are included.
