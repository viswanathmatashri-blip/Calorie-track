import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date, timedelta
from google import genai
from google.genai import types
from pydantic import BaseModel

st.set_page_config(page_title="Macro Tracker Dashboard", page_icon="🥗", layout="wide")

# --- 1. Fallback Model List ---
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
]

# --- 2. Pydantic Schema for Guaranteed Structured Output ---
class MacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    calories: int
    summary: str

# --- 3. Initialize Gemini API Key ---
api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.warning("Add `GEMINI_API_KEY` in Streamlit Secrets (or sidebar) to enable AI food parsing.")
    api_key = st.sidebar.text_input("Or paste Gemini API Key", type="password")

def analyze_food_with_gemini(food_text: str, key: str) -> tuple[MacroEstimate, str]:
    client = genai.Client(api_key=key)
    prompt = (
        "Analyze the following food intake description and estimate the total macros "
        "(protein_g, carbs_g, fat_g) and total calories. Give a brief 1-line summary of "
        f"the breakdown.\n\nFood intake: {food_text}"
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=MacroEstimate,
        temperature=0.2,
    )

    last_error = None
    for model_name in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return MacroEstimate.model_validate_json(response.text), model_name
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"All fallback models failed. Last error: {last_error}")

# --- 4. Initialize Data Storage ---
if "macro_log" not in st.session_state:
    st.session_state.macro_log = pd.DataFrame(
        columns=["Date", "Protein", "Carbs", "Fat", "Calories", "Notes"]
    )

# Sidebar CSV Upload
st.sidebar.header("📥 Data Source")
uploaded_file = st.sidebar.file_uploader("Upload existing Macro CSV", type=["csv"])
if uploaded_file is not None and st.session_state.macro_log.empty:
    loaded = pd.read_csv(uploaded_file)
    loaded["Date"] = pd.to_datetime(loaded["Date"]).dt.date
    if "Notes" not in loaded.columns:
        loaded["Notes"] = ""
    if "Calories" not in loaded.columns:
        loaded["Calories"] = (loaded["Protein"] * 4) + (loaded["Carbs"] * 4) + (loaded["Fat"] * 9)
    st.session_state.macro_log = loaded

# --- 5. Modal Dialog for "Edit Day Intake" ---
@st.dialog(f"✏️ Edit Day Intake ({date.today().strftime('%Y-%m-%d')})")
def edit_day_intake_modal():
    target_date = st.date_input("Date", value=date.today())
    scribble = st.text_area(
        "Scribble what you ate today:",
        placeholder="e.g., Morning: 2 dosas with chutney & filter coffee. Lunch: 1 cup rice, 150g chicken curry. Evening: 1 banana & protein shake.",
        height=140,
    )
    mode = st.radio(
        "How should this update the day?",
        ["Replace day's total", "Add to day's existing intake"],
        horizontal=True,
    )

    if st.button("✨ Analyze with Gemini & Save", type="primary", use_container_width=True):
        if not api_key:
            st.error("Please add your Gemini API key first.")
            return
        if not scribble.strip():
            st.warning("Type something you ate before analyzing.")
            return

        with st.spinner("Gemini is calculating your macros..."):
            try:
                est, used_model = analyze_food_with_gemini(scribble, api_key)
            except Exception as e:
                st.error(f"Gemini API error: {e}")
                return

        df_log = st.session_state.macro_log.copy()
        df_log["Date"] = pd.to_datetime(df_log["Date"]).dt.date

        new_entry = pd.DataFrame([{
            "Date": target_date,
            "Protein": round(est.protein_g, 1),
            "Carbs": round(est.carbs_g, 1),
            "Fat": round(est.fat_g, 1),
            "Calories": int(est.calories),
            "Notes": est.summary,
        }])

        if mode == "Replace day's total":
            df_log = df_log[df_log["Date"] != target_date]

        st.session_state.macro_log = pd.concat([df_log, new_entry], ignore_index=True)
        st.success(f"Saved! {est.summary} ({est.calories} kcal) — analyzed by `{used_model}`")
        st.rerun()

# --- 6. Header & Button ---
head_col, btn_col = st.columns([3, 1.2])
with head_col:
    st.title("🥗 Daily Macro & Weekly Averages")
with btn_col:
    st.write("")
    if st.button(f"✏️ Edit Day Intake ({date.today().strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()

# --- 7. Prepare Daily Data ---
df = st.session_state.macro_log.copy()
if df.empty:
    st.info("No entries yet. Click **Edit Day Intake** above to scribble what you ate, or upload a CSV in the sidebar.")
    st.stop()

df["Date"] = pd.to_datetime(df["Date"]).dt.date
daily_df = df.groupby("Date", as_index=False).agg({
    "Protein": "sum",
    "Carbs": "sum",
    "Fat": "sum",
    "Calories": "sum",
    "Notes": lambda x: " | ".join(filter(None, x.astype(str))),
})
daily_df["Date"] = pd.to_datetime(daily_df["Date"])
daily_df = daily_df.sort_values("Date")

latest_date = daily_df["Date"].max()
today_row = daily_df[daily_df["Date"] == latest_date].iloc[0]

def get_avg(days):
    cutoff = latest_date - timedelta(days=days - 1)
    subset = daily_df[daily_df["Date"] >= cutoff]
    return subset[["Calories", "Protein", "Carbs", "Fat"]].mean()

w1_avg = get_avg(7)
w2_avg = get_avg(14)
w3_avg = get_avg(21)

weekly_data = pd.DataFrame({
    "Period": ["Last Week Avg (7d)", "2-Week Avg (14d)", "3-Week Avg (21d)"],
    "Calories": [round(w1_avg["Calories"]), round(w2_avg["Calories"]), round(w3_avg["Calories"])],
    "Protein (g)": [round(w1_avg["Protein"], 1), round(w2_avg["Protein"], 1), round(w3_avg["Protein"], 1)],
    "Carbs (g)": [round(w1_avg["Carbs"], 1), round(w2_avg["Carbs"], 1), round(w3_avg["Carbs"], 1)],
    "Fat (g)": [round(w1_avg["Fat"], 1), round(w2_avg["Fat"], 1), round(w3_avg["Fat"], 1)],
})

# --- 8. KPI Cards ---
st.subheader(f"Snapshot for {latest_date.strftime('%Y-%m-%d')} (vs. 3-Week Avg)")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Calories", f"{int(today_row['Calories']):,} kcal", f"{int(today_row['Calories'] - w3_avg['Calories']):+d} kcal", delta_color="inverse")
k2.metric("Protein", f"{today_row['Protein']:.0f} g", f"{today_row['Protein'] - w3_avg['Protein']:+.1f} g")
k3.metric("Carbs", f"{today_row['Carbs']:.0f} g", f"{today_row['Carbs'] - w3_avg['Carbs']:+.1f} g", delta_color="inverse")
k4.metric("Fat", f"{today_row['Fat']:.0f} g", f"{today_row['Fat'] - w3_avg['Fat']:+.1f} g", delta_color="inverse")

if today_row["Notes"]:
    st.caption(f"**AI Breakdown:** {today_row['Notes']}")

st.divider()

# --- 9. Charts ---
col_left, col_right = st.columns([1, 1.4])

with col_left:
    st.subheader("Today's Macro Split (% of Calories)")
    split_df = pd.DataFrame({
        "Macro": ["Protein", "Carbs", "Fat"],
        "Calories": [today_row["Protein"] * 4, today_row["Carbs"] * 4, today_row["Fat"] * 9],
    })
    fig_donut = px.pie(
        split_df, names="Macro", values="Calories", hole=0.55,
        color="Macro",
        color_discrete_map={"Protein": "#2E86AB", "Carbs": "#F6AE2D", "Fat": "#F26419"},
    )
    fig_donut.update_traces(textinfo="percent+label", textfont_size=14)
    fig_donut.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
    st.plotly_chart(fig_donut, use_container_width=True)

with col_right:
    st.subheader("Rolling Averages Comparison (g/day)")
    melted = weekly_data.melt(
        id_vars="Period", value_vars=["Protein (g)", "Carbs (g)", "Fat (g)"],
        var_name="Macro", value_name="Grams",
    )
    fig_bar = px.bar(
        melted, x="Period", y="Grams", color="Macro", barmode="group",
        color_discrete_map={"Protein (g)": "#2E86AB", "Carbs (g)": "#F6AE2D", "Fat (g)": "#F26419"},
    )
    fig_bar.update_layout(xaxis_title="", yaxis_title="Grams per Day", legend_title="", margin=dict(t=10, b=10, l=10, r=10))
    st.plotly_chart(fig_bar, use_container_width=True)

# --- 10. Summary Table & Download ---
st.subheader("Weekly Summary Table")
st.dataframe(weekly_data, hide_index=True, use_container_width=True)

st.download_button(
    label="⬇️ Download Updated Log as CSV",
    data=daily_df.assign(Date=daily_df["Date"].dt.strftime("%Y-%m-%d")).to_csv(index=False).encode("utf-8"),
    file_name="macro_log.csv",
    mime="text/csv",
)
