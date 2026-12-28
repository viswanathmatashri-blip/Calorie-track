import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# 1. Page Setup
st.set_page_config(page_title="Macro Tracker Dashboard", page_icon="🥗", layout="wide")

st.title("🥗 Daily Macro & Weekly Averages Dashboard")
st.caption("Tracking today's macro split alongside 1-week, 2-week, and 3-week rolling averages.")

# 2. Sample Data (Replace this with your CSV, Google Sheet, or database later)
today_macros = {"Protein": 165, "Carbs": 210, "Fat": 65}
today_calories = (today_macros["Protein"] * 4) + (today_macros["Carbs"] * 4) + (today_macros["Fat"] * 9)

# Weekly Averages (grams per day)
weekly_data = pd.DataFrame({
    "Period": ["Last Week Avg", "2-Week Avg", "3-Week Avg"],
    "Calories": [2150, 2190, 2240],
    "Protein (g)": [160, 155, 150],
    "Carbs (g)": [220, 230, 240],
    "Fat (g)": [70, 72, 75],
})

# 3. Top Row: Today's KPI Cards with Delta vs. 3-Week Avg
st.subheader("Today's Snapshot (vs. 3-Week Avg)")
k1, k2, k3, k4 = st.columns(4)

k1.metric("Calories", f"{today_calories:,} kcal", f"{today_calories - 2240:+d} kcal", delta_color="inverse")
k2.metric("Protein", f"{today_macros['Protein']} g", f"{today_macros['Protein'] - 150:+d} g")
k3.metric("Carbs", f"{today_macros['Carbs']} g", f"{today_macros['Carbs'] - 240:+d} g", delta_color="inverse")
k4.metric("Fat", f"{today_macros['Fat']} g", f"{today_macros['Fat'] - 75:+d} g", delta_color="inverse")

st.divider()

# 4. Middle Row: Donut Chart & Rolling Averages Bar Chart
col_left, col_right = st.columns([1, 1.4])

with col_left:
    st.subheader("Today's Macro Split (% of Calories)")
    split_df = pd.DataFrame({
        "Macro": ["Protein", "Carbs", "Fat"],
        "Calories": [
            today_macros["Protein"] * 4,
            today_macros["Carbs"] * 4,
            today_macros["Fat"] * 9,
        ],
    })
    fig_donut = px.pie(
        split_df,
        names="Macro",
        values="Calories",
        hole=0.55,
        color="Macro",
        color_discrete_map={"Protein": "#2E86AB", "Carbs": "#F6AE2D", "Fat": "#F26419"},
    )
    fig_donut.update_traces(textinfo="percent+label", textfont_size=14)
    fig_donut.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
    st.plotly_chart(fig_donut, use_container_width=True)

with col_right:
    st.subheader("Rolling Averages Comparison (g/day)")
    melted = weekly_data.melt(
        id_vars="Period",
        value_vars=["Protein (g)", "Carbs (g)", "Fat (g)"],
        var_name="Macro",
        value_name="Grams",
    )
    fig_bar = px.bar(
        melted,
        x="Period",
        y="Grams",
        color="Macro",
        barmode="group",
        color_discrete_map={"Protein (g)": "#2E86AB", "Carbs (g)": "#F6AE2D", "Fat (g)": "#F26419"},
    )
    fig_bar.update_layout(
        xaxis_title="",
        yaxis_title="Grams per Day",
        legend_title="",
        margin=dict(t=10, b=10, l=10, r=10),
    )
    st.plotly_chart(fig_bar, use_container_width=True)

# 5. Bottom Row: Weekly Summary Table
st.subheader("Weekly Summary Table")
st.dataframe(weekly_data, hide_index=True, use_container_width=True)
