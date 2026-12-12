"""
app.py - Streamlit dashboard
Chalane ke liye:  streamlit run app.py
"""
import pandas as pd
import plotly.express as px
import streamlit as st
from metrics import load_and_clean, add_metrics, find_strain_windows, kpi_summary

st.set_page_config(page_title="UAC Care Load Dashboard", layout="wide")


@st.cache_data  # data ek baar load hoga, baar-baar nahi
def get_data():
    df = load_and_clean("HHS_Unaccompanied_Alien_Children_Program.csv")
    return df, add_metrics(df)


df, rep = get_data()

# ---------------- Sidebar: user ke controls ----------------
st.sidebar.header("Filters")
min_d, max_d = rep.index.min().date(), rep.index.max().date()
date_range = st.sidebar.date_input("Date range", (min_d, max_d), min_value=min_d, max_value=max_d)
granularity = st.sidebar.radio("Time view", ["Daily", "Weekly", "Monthly"])

METRICS = {
    "Total load": "total_load",
    "CBP custody": "cbp_custody",
    "HHS care": "hhs_care",
    "Transferred to HHS": "transferred",
    "Discharged from HHS": "discharged",
    "Net intake": "net_intake",
}
chosen = st.sidebar.multiselect("Metrics to show", list(METRICS), default=["Total load"])

# Date filter lagao
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    start, end = rep.index.min(), rep.index.max()
data = rep.loc[start:end]

if data.empty:
    st.warning("Is date range mein koi report nahi hai. Doosri dates chuno.")
    st.stop()


def resample(frame):
    """Weekly/Monthly view mein har period ka daily average."""
    if granularity == "Weekly":
        return frame.resample("W").mean(numeric_only=True)
    if granularity == "Monthly":
        return frame.resample("MS").mean(numeric_only=True)
    return frame


# ---------------- Title + KPI cards ----------------
st.title("System Capacity & Care Load – Unaccompanied Children")
st.caption(f"{start.date()} se {end.date()} tak  |  {len(data)} report wale din")

k = kpi_summary(data)
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total children under care", f"{k['Total Children Under Care']:,.0f}",
          help="Last report par CBP + HHS")
c2.metric("Net intake pressure", f"{k['Net Intake Pressure']:+.1f}/day",
          help="Average (transferred − discharged). Positive = load badh raha hai")
c3.metric("Volatility index", f"{k['Care Load Volatility Index']:.2f}%",
          help="Daily growth rate ka standard deviation")
c4.metric("Backlog rate", f"{k['Backlog Accumulation Rate']:.0f}% of days",
          help="Kitne % din net intake positive tha")
c5.metric("Discharge offset ratio", f"{k['Discharge Offset Ratio']:.2f}",
          help="Discharged ÷ transferred. 1 se zyada = load kam ho raha hai")

# ---------------- Tabs: 3 core modules ----------------
tab1, tab2, tab3, tab4 = st.tabs(
    ["System load overview", "CBP vs HHS", "Net intake & backlog", "Data quality"]
)
view = resample(data)

with tab1:
    if chosen:
        cols = [METRICS[m] for m in chosen]
        long = view[cols].rename(columns={v: k for k, v in METRICS.items()})
        fig = px.line(long, labels={"value": "Children", "date": "", "variable": ""})
        st.plotly_chart(fig, width="stretch")
    else:
        st.info("Sidebar se kam se kam ek metric chuno.")
    yearly = data["total_load"].groupby(data.index.year).mean().round(0)
    st.subheader("Saal ke hisaab se average total load")
    st.bar_chart(yearly)

with tab2:
    fig = px.area(view[["cbp_custody", "hhs_care"]].rename(
        columns={"cbp_custody": "CBP custody", "hhs_care": "HHS care"}),
        labels={"value": "Children", "date": "", "variable": ""})
    st.plotly_chart(fig, width="stretch")
    share = (data["cbp_custody"] / data["total_load"] * 100).mean()
    st.write(f"Is period mein total load ka average **{share:.1f}%** CBP custody mein tha.")

with tab3:
    ni = view[["net_intake"]].copy()
    ni["status"] = ni["net_intake"].apply(lambda v: "Strain (load up)" if v > 0 else "Relief (load down)")
    fig = px.bar(ni, x=ni.index, y="net_intake", color="status",
                 color_discrete_map={"Strain (load up)": "#c0392b", "Relief (load down)": "#27ae60"},
                 labels={"net_intake": "Net intake", "x": ""})
    st.plotly_chart(fig, width="stretch")

    st.subheader("Cumulative net intake (backlog)")
    st.line_chart(data["net_intake"].cumsum())

    st.subheader("Prolonged strain windows (7+ din)")
    windows = find_strain_windows(data)
    if windows.empty:
        st.write("Is period mein koi lamba strain window nahi mila.")
    else:
        st.dataframe(windows, width="stretch")

with tab4:
    full = df.loc[start:end]
    a, b, c = st.columns(3)
    a.metric("Missing report days", int((~full["is_reported"]).sum()))
    b.metric("Transfers > CBP custody", int(full["flag_transfer_gt_custody"].sum()))
    c.metric("Discharges > HHS care", int(full["flag_discharge_gt_hhs"].sum()))
    st.write("Transfer ek din ka flow hai aur custody ek samay ki ginti, isliye "
             "transfer > custody hamesha galti nahi hoti. In rows ko hataya nahi gaya, sirf flag kiya gaya hai.")
    st.dataframe(full[full["flag_transfer_gt_custody"]][["cbp_custody", "transferred"]],
                 width="stretch")
