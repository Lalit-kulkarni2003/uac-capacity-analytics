"""
UAC Care System Load Dashboard
Run locally with:  streamlit run app.py
"""
import pandas as pd
import plotly.express as px
import streamlit as st

from metrics import (add_metrics, find_high_load_periods, find_strain_windows,
                     kpi_summary, load_and_clean)

st.set_page_config(page_title="UAC Care Load Dashboard", layout="wide")


@st.cache_data
def get_data():
    df = load_and_clean("HHS_Unaccompanied_Alien_Children_Program.csv")
    return df, add_metrics(df)


df, rep = get_data()

# ---------------- Sidebar controls ----------------
st.sidebar.header("Filters")
min_d, max_d = rep.index.min().date(), rep.index.max().date()
date_range = st.sidebar.date_input(
    "Date range", (min_d, max_d), min_value=min_d, max_value=max_d
)
granularity = st.sidebar.radio("Time granularity", ["Daily", "Weekly", "Monthly"])
st.sidebar.caption("Weekly and monthly views show the average per day.")

METRICS = {
    "Total system load": "total_load",
    "CBP custody": "cbp_custody",
    "HHS care": "hhs_care",
    "Transfers into HHS": "transferred",
    "Discharges from HHS": "discharged",
    "Net intake": "net_intake",
    "Total load (7-day average)": "load_7d_avg",
    "Total load (14-day average)": "load_14d_avg",
    "Net intake (7-day average)": "net_intake_7d_avg",
    "Net intake (14-day average)": "net_intake_14d_avg",
    "Volatility (14-day, % change)": "volatility_14d",
}
chosen = st.sidebar.multiselect(
    "Metrics to display", list(METRICS), default=["Total system load"]
)

if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    start, end = rep.index.min(), rep.index.max()
data = rep.loc[start:end]

if data.empty:
    st.warning("No reports exist in the selected date range. Please choose different dates.")
    st.stop()


def resample(frame):
    """Weekly / monthly view uses the average per day in each period."""
    if granularity == "Weekly":
        return frame.resample("W").mean(numeric_only=True)
    if granularity == "Monthly":
        return frame.resample("MS").mean(numeric_only=True)
    return frame


# ---------------- Title and KPI cards ----------------
st.title("System Capacity & Care Load Analytics for Unaccompanied Children")
st.caption(
    f"Reporting period: {start.date()} to {end.date()}  |  {len(data)} reported days  |  "
    "Source: HHS Unaccompanied Alien Children Program daily data"
)

k = kpi_summary(data)
row1 = st.columns(3)
row2 = st.columns(3)
row1[0].metric(
    "Total Children Under Care",
    f"{k['Total Children Under Care']:,.0f}",
    help="CBP custody + HHS care on the last reported day in the selected range.",
)
row1[1].metric(
    "Net Intake Pressure",
    f"{k['Net Intake Pressure']:+.1f} per day",
    help="Average of (transfers into HHS - discharges from HHS). "
    "Positive means load is building; negative means load is easing.",
)
row1[2].metric(
    "Care Load Volatility Index",
    f"{k['Care Load Volatility Index']:.2f}%",
    help="Standard deviation of the day-over-day % change in total load. "
    "Higher values mean a less stable system.",
)
row2[0].metric(
    "Backlog Accumulation Rate",
    f"{k['Backlog Accumulation Rate']:.0f}% of days",
    help="Share of reported days on which net intake was positive.",
)
row2[1].metric(
    "Discharge Offset Ratio",
    f"{k['Discharge Offset Ratio']:.2f}",
    help="Discharges divided by transfers into HHS. "
    "Above 1.0 means discharges are outpacing new transfers.",
)

# ---------------- Tabs ----------------
tab1, tab2, tab3, tab4 = st.tabs(
    ["System Load Overview", "CBP vs HHS Comparison", "Net Intake & Backlog", "Data Quality"]
)
view = resample(data)

with tab1:
    if chosen:
        cols = [METRICS[m] for m in chosen]
        names = {METRICS[m]: m for m in chosen}
        long = view[cols].rename(columns=names).rename_axis("date").reset_index()
        fig = px.line(
            long, x="date", y=list(names.values()),
            title=f"Selected metrics ({granularity.lower()} view)",
            labels={"value": "Children", "date": "Date", "variable": "Metric"},
        )
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Select at least one metric in the sidebar.")

    st.subheader("Sustained high-load periods")
    periods, thr = find_high_load_periods(rep)
    periods = periods[(pd.to_datetime(periods["end"]) >= start) & (pd.to_datetime(periods["start"]) <= end)] \
        if not periods.empty else periods
    st.caption(f"A sustained high-load period is a run of 14 or more days in which the 7-day average "
               f"total load is at or above {thr:,.0f} children (the 75th percentile of all reported days).")
    if periods.empty:
        st.write("No sustained high-load periods were found in the selected range.")
    else:
        periods = periods.rename(columns={
            "start": "Start date", "end": "End date", "days": "Duration (days)",
            "avg_load": "Average total load", "peak_load": "Peak total load",
        })
        st.dataframe(periods, width="stretch", hide_index=True)

    yearly = data["total_load"].groupby(data.index.year).mean().round(0)
    fig = px.bar(
        x=yearly.index.astype(str), y=yearly.values,
        title="Average total system load by year",
        labels={"x": "Year", "y": "Average children under care"},
    )
    fig.update_xaxes(type="category")  # show only whole years (2023, 2024, 2025)
    fig.update_yaxes(tickformat=",")
    st.plotly_chart(fig, width="stretch")

with tab2:
    comp = view[["cbp_custody", "hhs_care"]].rename(
        columns={"cbp_custody": "CBP custody", "hhs_care": "HHS care"}
    ).rename_axis("date").reset_index()
    fig = px.area(
        comp, x="date", y=["CBP custody", "HHS care"],
        title="Children in CBP custody vs HHS care",
        labels={"value": "Children", "date": "Date", "variable": "System"},
    )
    st.plotly_chart(fig, width="stretch")
    share = (data["cbp_custody"] / data["total_load"] * 100).mean()
    st.write(f"On average, **{share:.1f}%** of the total load was in CBP custody during this period.")

with tab3:
    ni = view[["net_intake"]].rename_axis("date").reset_index()
    ni["Status"] = ni["net_intake"].apply(
        lambda v: "Strain (load increasing)" if v > 0 else "Relief (load decreasing)"
    )
    fig = px.bar(
        ni, x="date", y="net_intake", color="Status",
        color_discrete_map={
            "Strain (load increasing)": "#c0392b",
            "Relief (load decreasing)": "#27ae60",
        },
        title="Net intake (transfers into HHS minus discharges)",
        labels={"net_intake": "Net intake (children)", "date": "Date"},
    )
    st.plotly_chart(fig, width="stretch")

    cum = data[["cum_net_intake"]].rename_axis("date").reset_index()
    fig = px.line(
        cum, x="date", y="cum_net_intake",
        title="Cumulative net intake (backlog build-up)",
        labels={"cum_net_intake": "Cumulative net intake (children)", "date": "Date"},
    )
    st.plotly_chart(fig, width="stretch")

    st.subheader("Prolonged strain windows")
    st.caption("A strain window is a run of 7 or more consecutive days in which "
               "the 7-day average net intake is positive.")
    windows = find_strain_windows(data)
    if windows.empty:
        st.write("No prolonged strain windows were found in this period.")
    else:
        windows = windows.rename(columns={
            "start": "Start date", "end": "End date", "days": "Duration (days)",
            "avg_net_intake": "Avg net intake per day", "peak_load": "Peak total load",
        })
        st.dataframe(windows, width="stretch", hide_index=True)

with tab4:
    full = df.loc[start:end]
    a, b, c = st.columns(3)
    a.metric("Missing report days", int((~full["is_reported"]).sum()))
    b.metric("Transfers > CBP custody", int(full["flag_transfer_gt_custody"].sum()))
    c.metric("Discharges > HHS care", int(full["flag_discharge_gt_hhs"].sum()))
    st.write(
        "Transfers are a daily flow, while CBP custody is a point-in-time count. "
        "A day with transfers greater than custody is therefore not necessarily an error "
        "(children can arrive and be transferred on the same day). "
        "These rows were flagged for transparency and were not removed. "
        "Days with no report are left blank rather than filled with zero."
    )
    flagged = full[full["flag_transfer_gt_custody"]][["cbp_custody", "transferred"]].copy()
    flagged.index = flagged.index.strftime("%Y-%m-%d")
    flagged = flagged.rename_axis("Date").rename(columns={
        "cbp_custody": "In CBP custody", "transferred": "Transferred out of CBP",
    })
    st.dataframe(flagged, width="stretch")
