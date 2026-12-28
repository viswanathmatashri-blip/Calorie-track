import streamlit as st
import pandas as pd
from datetime import date, timedelta
from google import genai
from google.genai import types
from pydantic import BaseModel

st.set_page_config(page_title="Macro Tracker Dashboard", layout="wide")

# --- 1. Fallback Model List ---
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
]

# --- 2. Pydantic Schema (includes Fibre & Water) ---
class MacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    water_l: float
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
        "Analyze the following food and water intake description and estimate the totals for: "
        "protein_g, carbs_g, fat_g, fibre_g, water_l (litres of water/fluids consumed; 0 if not mentioned), "
        "and total calories. Give a brief 1-line summary of the breakdown.\n\n"
        f"Intake: {food_text}"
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
EXPECTED_COLS = ["Date", "Protein", "Carbs", "Fat", "Fibre", "Water", "Calories", "Notes"]
if "macro_log" not in st.session_state:
    st.session_state.macro_log = pd.DataFrame(columns=EXPECTED_COLS)

# Sidebar CSV Upload
st.sidebar.header("Data Source")
uploaded_file = st.sidebar.file_uploader("Upload existing Macro CSV", type=["csv"])
if uploaded_file is not None and st.session_state.macro_log.empty:
    loaded = pd.read_csv(uploaded_file)
    loaded["Date"] = pd.to_datetime(loaded["Date"]).dt.date
    for col, default in [("Protein", 0.0), ("Carbs", 0.0), ("Fat", 0.0), ("Fibre", 0.0), ("Water", 0.0), ("Notes", "")]:
        if col not in loaded.columns:
            loaded[col] = default
    if "Calories" not in loaded.columns:
        loaded["Calories"] = (loaded["Protein"] * 4) + (loaded["Carbs"] * 4) + (loaded["Fat"] * 9)
    st.session_state.macro_log = loaded[EXPECTED_COLS]

# --- 5. Modal Dialog for "Edit Day Intake" ---
@st.dialog(f"Edit Day Intake ({date.today().strftime('%Y-%m-%d')})")
def edit_day_intake_modal():
    target_date = st.date_input("Date", value=date.today())
    scribble = st.text_area(
        "Scribble what you ate and drank today:",
        placeholder="e.g., 2 dosas with sambar, 150g grilled chicken, 1 cup rice, 1 banana, 2.5L water.",
        height=140,
    )
    mode = st.radio(
        "How should this update the day?",
        ["Replace day's total", "Add to day's existing intake"],
        horizontal=True,
    )

    if st.button("Analyze with Gemini & Save", type="primary", use_container_width=True):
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
            "Fibre": round(est.fibre_g, 1),
            "Water": round(est.water_l, 2),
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
    st.title("Daily Macro & Weekly Averages")
with btn_col:
    st.write("")
    if st.button(f"Edit Day Intake ({date.today().strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()

# --- 7. Prepare Daily Data ---
df = st.session_state.macro_log.copy()
if df.empty:
    st.info("No entries yet. Click **Edit Day Intake** above to scribble what you ate, or upload a CSV in the sidebar.")
    st.stop()

# Ensure all required columns exist (prevents KeyError on old session data / CSVs)
for col, default in [("Protein", 0.0), ("Carbs", 0.0), ("Fat", 0.0), ("Fibre", 0.0), ("Water", 0.0), ("Calories", 0), ("Notes", "")]:
    if col not in df.columns:
        df[col] = default

df["Date"] = pd.to_datetime(df["Date"]).dt.date
daily_df = df.groupby("Date", as_index=False).agg({
    "Protein": "sum",
    "Carbs": "sum",
    "Fat": "sum",
    "Fibre": "sum",
    "Water": "sum",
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
    return subset[["Calories", "Protein", "Carbs", "Fat", "Fibre", "Water"]].mean()

w1_avg = get_avg(7)
w2_avg = get_avg(14)
w3_avg = get_avg(21)

weekly_data = pd.DataFrame({
    "Period": ["Last Week Avg (7d)", "2-Week Avg (14d)", "3-Week Avg (21d)"],
    "Calories": [round(w1_avg["Calories"]), round(w2_avg["Calories"]), round(w3_avg["Calories"])],
    "Protein (g)": [round(w1_avg["Protein"], 1), round(w2_avg["Protein"], 1), round(w3_avg["Protein"], 1)],
    "Carbs (g)": [round(w1_avg["Carbs"], 1), round(w2_avg["Carbs"], 1), round(w3_avg["Carbs"], 1)],
    "Fat (g)": [round(w1_avg["Fat"], 1), round(w2_avg["Fat"], 1), round(w3_avg["Fat"], 1)],
    "Fibre (g)": [round(w1_avg["Fibre"], 1), round(w2_avg["Fibre"], 1), round(w3_avg["Fibre"], 1)],
    "Water (L)": [round(w1_avg["Water"], 2), round(w2_avg["Water"], 2), round(w3_avg["Water"], 2)],
})

# --- 8. Split Screen Layout (Left Half: Tiles | Right Half: Summary Table) ---
left_half, right_half = st.columns(2, gap="large")

with left_half:
    st.subheader("Daily Intake")
    # Date Tile
    with st.container(border=True):
        st.metric("Date", latest_date.strftime("%Y-%m-%d"))

    # Row 1: Calorie, Protein, Carbs
    t1, t2, t3 = st.columns(3)
    with t1:
        with st.container(border=True):
            st.metric("Calorie", f"{int(today_row['Calories']):,} kcal", f"{int(today_row['Calories'] - w3_avg['Calories']):+d} kcal", delta_color="inverse")
    with t2:
        with st.container(border=True):
            st.metric("Protein", f"{today_row['Protein']:.1f} g", f"{today_row['Protein'] - w3_avg['Protein']:+.1f} g")
    with t3:
        with st.container(border=True):
            st.metric("Carbs", f"{today_row['Carbs']:.1f} g", f"{today_row['Carbs'] - w3_avg['Carbs']:+.1f} g", delta_color="inverse")

    # Row 2: Fat, Fibre, Water
    t4, t5, t6 = st.columns(3)
    with t4:
        with st.container(border=True):
            st.metric("Fat", f"{today_row['Fat']:.1f} g", f"{today_row['Fat'] - w3_avg['Fat']:+.1f} g", delta_color="inverse")
    with t5:
        with st.container(border=True):
            st.metric("Fibre", f"{today_row['Fibre']:.1f} g", f"{today_row['Fibre'] - w3_avg['Fibre']:+.1f} g")
    with t6:
        with st.container(border=True):
            st.metric("Water", f"{today_row['Water']:.2f} L", f"{today_row['Water'] - w3_avg['Water']:+.2f} L")

    if today_row["Notes"]:
        st.caption(f"**AI Breakdown:** {today_row['Notes']}")

with right_half:
    st.subheader("Weekly Summary Table")
    st.dataframe(weekly_data, hide_index=True, use_container_width=True)

    st.download_button(
        label="Download Updated Log as CSV",
        data=daily_df.assign(Date=daily_df["Date"].dt.strftime("%Y-%m-%d")).to_csv(index=False).encode("utf-8"),
        file_name="macro_log.csv",
        mime="text/csv",
    )
