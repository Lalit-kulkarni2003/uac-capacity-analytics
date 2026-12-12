"""
metrics.py
Step 1: Data saaf karna (cleaning)
Step 2: KPI aur naye metrics banana
"""
import pandas as pd
import numpy as np

# Column ke chhote aur aasan naam
COLS = ["date", "apprehended", "cbp_custody", "transferred", "hhs_care", "discharged"]


def load_and_clean(path):
    """CSV padho, saaf karo, aur roz ka poora calendar banao."""
    df = pd.read_csv(path)
    df.columns = COLS

    # 1. Bilkul khaali rows hatao (file mein 450 aisi rows hain)
    df = df.dropna(how="all")

    # 2. Date ko asli date format mein badlo
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    # 3. "2,484" jaise text ko number 2484 banao
    df["hhs_care"] = pd.to_numeric(
        df["hhs_care"].astype(str).str.replace(",", ""), errors="coerce"
    )

    # 4. Purani date pehle, duplicate date hatao
    df = df.sort_values("date").drop_duplicates("date").set_index("date")

    # 5. Har din ki ek row (complete daily index)
    #    Jis din report nahi aayi, wahan khaali (NaN) rahega - zero nahi
    full = pd.date_range(df.index.min(), df.index.max(), freq="D")
    df = df.reindex(full)
    df.index.name = "date"
    df["is_reported"] = df["cbp_custody"].notna()

    # 6. Logic check (PDF ke rules) - galti ho to flag lagao, delete mat karo
    df["flag_transfer_gt_custody"] = df["transferred"] > df["cbp_custody"]
    df["flag_discharge_gt_hhs"] = df["discharged"] > df["hhs_care"]
    return df


def add_metrics(df):
    """Sirf report wale dinon par naye metrics banao."""
    rep = df[df["is_reported"]].copy()

    # Total System Load = CBP + HHS
    rep["total_load"] = rep["cbp_custody"] + rep["hhs_care"]

    # Net Daily Intake = HHS mein aaye - HHS se gaye
    rep["net_intake"] = rep["transferred"] - rep["discharged"]

    # Care Load Growth Rate = pichli report se kitne % badla
    rep["growth_rate_pct"] = rep["total_load"].pct_change() * 100

    # Rolling averages ("7D" = pichle 7 calendar din ki reports)
    rep["load_7d_avg"] = rep["total_load"].rolling("7D").mean()
    rep["load_14d_avg"] = rep["total_load"].rolling("14D").mean()
    rep["net_intake_7d_avg"] = rep["net_intake"].rolling("7D").mean()
    rep["net_intake_14d_avg"] = rep["net_intake"].rolling("14D").mean()

    # Volatility = growth rate kitna upar-neeche hota hai (14 din)
    rep["volatility_14d"] = rep["growth_rate_pct"].rolling("14D").std()

    # Backlog = pichle 14 din mein kitne % din net intake positive tha
    rep["backlog_rate_14d"] = (rep["net_intake"] > 0).astype(float).rolling("14D").mean() * 100
    rep["cum_net_intake"] = rep["net_intake"].cumsum()

    # Discharge Offset Ratio = gaye / aaye  (1 se zyada = load kam ho raha hai)
    rep["discharge_offset_ratio"] = rep["discharged"] / rep["transferred"].replace(0, np.nan)

    # Stress day = 7 din ka average net intake positive (load badh raha hai)
    rep["stress_day"] = rep["net_intake_7d_avg"] > 0
    return rep


def find_strain_windows(rep, min_days=7):
    """Lagatar stress wale periods dhundho (kam se kam min_days lambe)."""
    s = rep["stress_day"]
    group = (s != s.shift()).cumsum()          # har badlav par naya group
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


def kpi_summary(rep):
    """Chune gaye time period ke 5 main KPI."""
    return {
        "Total Children Under Care": rep["total_load"].iloc[-1],
        "Net Intake Pressure": rep["net_intake"].mean(),
        "Care Load Volatility Index": rep["growth_rate_pct"].std(),
        "Backlog Accumulation Rate": (rep["net_intake"] > 0).mean() * 100,
        "Discharge Offset Ratio": rep["discharged"].sum() / rep["transferred"].sum(),
    }


# Is file ko seedha chalane par summary print hogi:  python metrics.py
if __name__ == "__main__":
    df = load_and_clean("HHS_Unaccompanied_Alien_Children_Program.csv")
    rep = add_metrics(df)
    print("Report wale din:", df["is_reported"].sum(), "| Missing din:", (~df["is_reported"]).sum())
    print("Transfer > custody flags:", df["flag_transfer_gt_custody"].sum())
    print("Discharge > HHS flags:", df["flag_discharge_gt_hhs"].sum())
    print("\nKPI (poora data):")
    for k, v in kpi_summary(rep).items():
        print(f"  {k}: {v:,.2f}")
    print("\nSaal ke hisaab se average total load:")
    print(rep["total_load"].groupby(rep.index.year).mean().round(0))
    print("\nStrain windows (7+ din):")
    print(find_strain_windows(rep))
    rep.to_csv("uac_clean_with_metrics.csv")
    print("\nSaved: uac_clean_with_metrics.csv")
