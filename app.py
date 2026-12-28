import streamlit as st
import pandas as pd
from datetime import date, timedelta
from google import genai
from google.genai import types
from pydantic import BaseModel

st.set_page_config(page_title="Macro Tracker Dashboard", layout="wide")

# --- 1. Color Palette for Tiles ---
TILE_COLORS = {
    "Date":    {"bg": "#1F2937", "border": "#4B5563", "accent": "#E5E7EB"},
    "Calorie": {"bg": "#3B1D1D", "border": "#EF4444", "accent": "#FCA5A5"},
    "Protein": {"bg": "#162A3A", "border": "#3B82F6", "accent": "#93C5FD"},
    "Carbs":   {"bg": "#3A2E14", "border": "#F59E0B", "accent": "#FCD34D"},
    "Fat":     {"bg": "#3A2014", "border": "#F97316", "accent": "#FDBA74"},
    "Fibre":   {"bg": "#163024", "border": "#10B981", "accent": "#6EE7B7"},
    "Water":   {"bg": "#122C34", "border": "#06B6D4", "accent": "#67E8F9"},
}

def render_tile(label: str, value: str, subtext: str = ""):
    c = TILE_COLORS[label]
    sub_html = f"<div style='font-size:0.78rem; color:#D1D5DB; margin-top:4px;'>{subtext}</div>" if subtext else ""
    st.markdown(
        f"""
        <div style="
            background-color:{c['bg']};
            border:1.5px solid {c['border']};
            border-radius:10px;
            padding:14px 16px;
            margin-bottom:10px;
        ">
            <div style="font-size:0.82rem; font-weight:600; color:{c['accent']}; text-transform:uppercase; letter-spacing:0.04em;">
                {label}
            </div>
            <div style="font-size:1.55rem; font-weight:700; color:#F9FAFB; margin-top:4px;">
                {value}
            </div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_macro_dashboard(title: str, date_label: str, date_val: str, stats: dict, show_deltas: bool = False, ref_stats: dict = None):
    st.subheader(title)
    render_tile("Date", date_val, date_label)

    # Row 1: Calorie, Protein, Carbs
    c1, c2, c3 = st.columns(3)
    with c1:
        delta = f"{int(stats['Calories'] - ref_stats['Calories']):+d} kcal vs 30d" if show_deltas and ref_stats else ""
        render_tile("Calorie", f"{int(stats['Calories']):,} kcal", delta)
    with c2:
        delta = f"{stats['Protein'] - ref_stats['Protein']:+.1f} g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Protein", f"{stats['Protein']:.1f} g", delta)
    with c3:
        delta = f"{stats['Carbs'] - ref_stats['Carbs']:+.1f} g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Carbs", f"{stats['Carbs']:.1f} g", delta)

    # Row 2: Fat, Fibre, Water
    c4, c5, c6 = st.columns(3)
    with c4:
        delta = f"{stats['Fat'] - ref_stats['Fat']:+.1f} g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Fat", f"{stats['Fat']:.1f} g", delta)
    with c5:
        delta = f"{stats['Fibre'] - ref_stats['Fibre']:+.1f} g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Fibre", f"{stats['Fibre']:.1f} g", delta)
    with c6:
        delta = f"{stats['Water'] - ref_stats['Water']:+.2f} L vs 30d" if show_deltas and ref_stats else ""
        render_tile("Water", f"{stats['Water']:.2f} L", delta)

# --- 2. Fallback Model List ---
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
]

# --- 3. Pydantic Schema ---
class MacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    water_l: float
    calories: int
    summary: str

# --- 4. Initialize Gemini API Key ---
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

# --- 5. Initialize Data Storage ---
EXPECTED_COLS = ["Date", "Protein", "Carbs", "Fat", "Fibre", "Water", "Calories", "Notes", "FoodInput"]
if "macro_log" not in st.session_state:
    st.session_state.macro_log = pd.DataFrame(columns=EXPECTED_COLS)

# Sidebar CSV Upload
st.sidebar.header("Data Source")
uploaded_file = st.sidebar.file_uploader("Upload existing Macro CSV", type=["csv"])
if uploaded_file is not None and st.session_state.macro_log.empty:
    loaded = pd.read_csv(uploaded_file)
    loaded["Date"] = pd.to_datetime(loaded["Date"]).dt.date
    for col, default in [
        ("Protein", 0.0), ("Carbs", 0.0), ("Fat", 0.0),
        ("Fibre", 0.0), ("Water", 0.0), ("Notes", ""), ("FoodInput", "")
    ]:
        if col not in loaded.columns:
            loaded[col] = default
    if "Calories" not in loaded.columns:
        loaded["Calories"] = (loaded["Protein"] * 4) + (loaded["Carbs"] * 4) + (loaded["Fat"] * 9)
    st.session_state.macro_log = loaded[EXPECTED_COLS]

# --- 6. Modal Dialog for "Edit Day Intake" ---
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
        for col, default in [("FoodInput", ""), ("Notes", "")]:
            if col not in df_log.columns:
                df_log[col] = default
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
            "FoodInput": scribble.strip(),
        }])

        if mode == "Replace day's total":
            df_log = df_log[df_log["Date"] != target_date]

        st.session_state.macro_log = pd.concat([df_log, new_entry], ignore_index=True)
        st.success(f"Saved! {est.summary} ({est.calories} kcal) — analyzed by `{used_model}`")
        st.rerun()

# --- 7. Header & Button ---
head_col, btn_col = st.columns([3, 1.2])
with head_col:
    st.title("Daily Macro & Averages Dashboard")
with btn_col:
    st.write("")
    if st.button(f"Edit Day Intake ({date.today().strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()

# --- 8. Prepare Daily Data ---
df = st.session_state.macro_log.copy()
if df.empty:
    st.info("No entries yet. Click **Edit Day Intake** above to scribble what you ate, or upload a CSV in the sidebar.")
    st.stop()

for col, default in [
    ("Protein", 0.0), ("Carbs", 0.0), ("Fat", 0.0),
    ("Fibre", 0.0), ("Water", 0.0), ("Calories", 0), ("Notes", ""), ("FoodInput", "")
]:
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
latest_date_obj = latest_date.date()
today_row = daily_df[daily_df["Date"] == latest_date].iloc[0].to_dict()

def get_avg_dict(days: int) -> tuple[dict, int]:
    cutoff = latest_date - timedelta(days=days - 1)
    subset = daily_df[daily_df["Date"] >= cutoff]
    means = subset[["Calories", "Protein", "Carbs", "Fat", "Fibre", "Water"]].mean().to_dict()
    return means, len(subset)

week_avg, week_days = get_avg_dict(7)
month_avg, month_days = get_avg_dict(30)

# --- 9. TOP ROW: Daily Tiles (Left) | Food Intake List (Right) ---
top_left, top_right = st.columns(2, gap="large")

with top_left:
    render_macro_dashboard(
        title="Daily Intake",
        date_label="Latest Logged Day",
        date_val=latest_date.strftime("%Y-%m-%d"),
        stats=today_row,
        show_deltas=True,
        ref_stats=month_avg,
    )

with top_right:
    st.subheader(f"Food Intake List ({latest_date.strftime('%Y-%m-%d')})")
    today_entries = df[df["Date"] == latest_date_obj]

    with st.container(border=True):
        if today_entries.empty:
            st.write("No food items recorded for this day.")
        else:
            for idx, (_, row) in enumerate(today_entries.iterrows(), start=1):
                item_text = str(row["FoodInput"]).strip() or str(row["Notes"]).strip() or "Logged entry"
                st.markdown(
                    f"**{idx}.** {item_text}  \n"
                    f"<span style='color:#9CA3AF; font-size:0.85rem;'>"
                    f"{int(row['Calories'])} kcal &nbsp;|&nbsp; P: {row['Protein']:.1f}g &nbsp;|&nbsp; "
                    f"C: {row['Carbs']:.1f}g &nbsp;|&nbsp; F: {row['Fat']:.1f}g &nbsp;|&nbsp; "
                    f"Fib: {row['Fibre']:.1f}g &nbsp;|&nbsp; W: {row['Water']:.2f}L"
                    f"</span>",
                    unsafe_allow_html=True,
                )
                if idx < len(today_entries):
                    st.divider()

    st.download_button(
        label="Download Full Log as CSV",
        data=daily_df.assign(Date=daily_df["Date"].dt.strftime("%Y-%m-%d")).to_csv(index=False).encode("utf-8"),
        file_name="macro_log.csv",
        mime="text/csv",
    )

st.divider()

# --- 10. BOTTOM ROW: Weekly Avg Tiles (Left) | Monthly Avg Tiles (Right) ---
bot_left, bot_right = st.columns(2, gap="large")

with bot_left:
    week_start = (latest_date - timedelta(days=6)).strftime("%b %d")
    week_end = latest_date.strftime("%b %d, %Y")
    render_macro_dashboard(
        title="Weekly Average (7-Day)",
        date_label=f"Based on {week_days} logged day(s)",
        date_val=f"{week_start} – {week_end}",
        stats=week_avg,
    )

with bot_right:
    month_start = (latest_date - timedelta(days=29)).strftime("%b %d")
    month_end = latest_date.strftime("%b %d, %Y")
    render_macro_dashboard(
        title="Monthly Average (30-Day)",
        date_label=f"Based on {month_days} logged day(s)",
        date_val=f"{month_start} – {month_end}",
        stats=month_avg,
    )
