"""
metrics.py
Data cleaning and metric/KPI calculation for the
System Capacity & Care Load Analytics project (UAC Program).
"""
import numpy as np
import pandas as pd

# Short, consistent column names
COLS = ["date", "apprehended", "cbp_custody", "transferred", "hhs_care", "discharged"]


def load_and_clean(path):
    """Read the CSV, clean it, and build a complete daily calendar."""
    df = pd.read_csv(path)
    df.columns = COLS

    # 1. Remove completely empty rows
    df = df.dropna(how="all")

    # 2. Convert Date to a proper datetime
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    # 3. Convert text such as "2,484" to the number 2484
    df["hhs_care"] = pd.to_numeric(
        df["hhs_care"].astype(str).str.replace(",", ""), errors="coerce"
    )

    # 4. Sort oldest to newest and drop duplicate dates
    df = df.sort_values("date").drop_duplicates("date").set_index("date")

    # 5. Create a complete daily index. Days with no report stay empty (NaN), not zero.
    full = pd.date_range(df.index.min(), df.index.max(), freq="D")
    df = df.reindex(full)
    df.index.name = "date"
    df["is_reported"] = df["cbp_custody"].notna()

    # 6. Logical validation: flag suspicious rows, never delete them
    df["flag_transfer_gt_custody"] = df["transferred"] > df["cbp_custody"]
    df["flag_discharge_gt_hhs"] = df["discharged"] > df["hhs_care"]
    return df


def add_metrics(df):
    """Compute derived metrics on reported days only."""
    rep = df[df["is_reported"]].copy()

    # Total System Load = CBP custody + HHS care
    rep["total_load"] = rep["cbp_custody"] + rep["hhs_care"]

    # Net Daily Intake = transfers into HHS - discharges from HHS
    rep["net_intake"] = rep["transferred"] - rep["discharged"]

    # Care Load Growth Rate = % change from the previous report
    rep["growth_rate_pct"] = rep["total_load"].pct_change() * 100

    # Rolling averages over calendar windows (7 and 14 days)
    rep["load_7d_avg"] = rep["total_load"].rolling("7D").mean()
    rep["load_14d_avg"] = rep["total_load"].rolling("14D").mean()
    rep["net_intake_7d_avg"] = rep["net_intake"].rolling("7D").mean()
    rep["net_intake_14d_avg"] = rep["net_intake"].rolling("14D").mean()

    # Volatility = variability of the growth rate over 14 days
    rep["volatility_14d"] = rep["growth_rate_pct"].rolling("14D").std()

    # Backlog = share of the last 14 days with positive net intake
    rep["backlog_rate_14d"] = (rep["net_intake"] > 0).astype(float).rolling("14D").mean() * 100
    rep["cum_net_intake"] = rep["net_intake"].cumsum()

    # Discharge Offset Ratio = discharges / transfers (above 1 = load is easing)
    rep["discharge_offset_ratio"] = rep["discharged"] / rep["transferred"].replace(0, np.nan)

    # Stress day = 7-day average net intake is positive (load is building)
    rep["stress_day"] = rep["net_intake_7d_avg"] > 0
    return rep


def find_strain_windows(rep, min_days=7):
    """Find runs of consecutive stress days lasting at least min_days."""
    s = rep["stress_day"]
    group = (s != s.shift()).cumsum()
    windows = []
    for _, part in rep[s].groupby(group[s]):
        days = (part.index[-1] - part.index[0]).days + 1
        if days >= min_days:
            windows.append({
                "start": part.index[0].date(),
                "end": part.index[-1].date(),
                "days": days,
                "avg_net_intake": round(part["net_intake"].mean(), 1),
                "peak_load": int(part["total_load"].max()),
            })
    return pd.DataFrame(windows)


def find_high_load_periods(rep, quantile=0.75, min_days=14):
    """Find sustained high-load periods.

    A day is a high-load day when the 7-day average total load is at or above the
    chosen percentile (default 75th) of all reported days. A sustained high-load
    period is a run of high-load days lasting at least min_days.
    Returns (periods table, threshold used).
    """
    threshold = rep["total_load"].quantile(quantile)
    s = rep["load_7d_avg"] >= threshold
    group = (s != s.shift()).cumsum()
    rows = []
    for _, part in rep[s].groupby(group[s]):
        days = (part.index[-1] - part.index[0]).days + 1
        if days >= min_days:
            rows.append({
                "start": part.index[0].date(),
                "end": part.index[-1].date(),
                "days": days,
                "avg_load": int(round(part["total_load"].mean())),
                "peak_load": int(part["total_load"].max()),
            })
    return pd.DataFrame(rows), threshold


def kpi_summary(rep):
    """The five main KPIs for the selected period."""
    return {
        "Total Children Under Care": rep["total_load"].iloc[-1],
        "Net Intake Pressure": rep["net_intake"].mean(),
        "Care Load Volatility Index": rep["growth_rate_pct"].std(),
        "Backlog Accumulation Rate": (rep["net_intake"] > 0).mean() * 100,
        "Discharge Offset Ratio": rep["discharged"].sum() / rep["transferred"].sum(),
    }


# Run directly for a quick summary:  python3 metrics.py
if __name__ == "__main__":
    df = load_and_clean("HHS_Unaccompanied_Alien_Children_Program.csv")
    rep = add_metrics(df)
    print("Reported days:", df["is_reported"].sum(), "| Missing days:", (~df["is_reported"]).sum())
    print("Transfers > CBP custody flags:", df["flag_transfer_gt_custody"].sum())
    print("Discharges > HHS care flags:", df["flag_discharge_gt_hhs"].sum())
    print("\nKPIs (full period):")
    for k, v in kpi_summary(rep).items():
        print(f"  {k}: {v:,.2f}")
    print("\nAverage total load by year:")
    print(rep["total_load"].groupby(rep.index.year).mean().round(0))
    print("\nStrain windows (7+ days):")
    print(find_strain_windows(rep))
    hl, thr = find_high_load_periods(rep)
    print(f"\nSustained high-load periods (14+ days, 7-day avg load >= {thr:,.0f}):")
    print(hl)
