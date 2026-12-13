# System Capacity & Care Load Analytics for Unaccompanied Children

Healthcare Analyst Internship project (Unified Mentor) by Lalit Kulkarni.

This project analyses daily counts from the U.S. Unaccompanied Alien Children (UAC) Program
(12 Jan 2023 to 21 Dec 2025). It shows how heavy the load on the care system was, whether more
children were coming in than going out, and when the system was under pressure.

**Live dashboard:** https://uac-care-load-lalit.streamlit.app

## Files

- `app.py` - Streamlit dashboard
- `metrics.py` - data cleaning and KPI calculation
- `HHS_Unaccompanied_Alien_Children_Program.csv` - daily data from the project brief
- `requirements.txt` - Python libraries needed

## KPIs

- Total Children Under Care
- Net Intake Pressure
- Care Load Volatility Index
- Backlog Accumulation Rate
- Discharge Offset Ratio

## Run it on your computer

```
pip3 install -r requirements.txt
python3 -m streamlit run app.py
```

## Tools

Python (pandas, Plotly), Streamlit, GitHub. An AI assistant (Claude) helped with the code and drafting.
