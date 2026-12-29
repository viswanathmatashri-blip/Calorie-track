import os
import streamlit as st
import pandas as pd
from datetime import date, timedelta
from google import genai
from google.genai import types
from pydantic import BaseModel

st.set_page_config(page_title="Macro Tracker Dashboard", layout="wide")

# --- Background & Widget Styling (#B9BBB6 / Date Tile #5A6068) ---
st.markdown(
    """
    <style>
        /* Main app background */
        .stApp {
            background-color: #B9BBB6;
            color: #111827;
        }
        /* Sidebar background (slightly darker for subtle contrast) */
        [data-testid="stSidebar"] {
            background-color: #A6A9A3;
            color: #111827;
        }
        /* Top header bar background */
        header[data-testid="stHeader"] {
            background-color: #B9BBB6;
        }
        /* Keep headings, labels, and markdown readable on light grey */
        .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label, .stApp span {
            color: #111827;
        }
        /* Bordered container background */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #D7D2CB;
        }
        /* Match black inputs, file uploader, and buttons to Date tile grey (#5A6068) */
        [data-testid="stDateInput"] input,
        [data-testid="stDateInput"] > div > div,
        [data-testid="stFileUploaderDropzone"],
        .stButton > button,
        .stDownloadButton > button {
            background-color: #5A6068 !important;
            border: 1px solid #43484E !important;
            color: #FFFFFF !important;
        }
        [data-testid="stDateInput"] input,
        [data-testid="stFileUploaderDropzone"] *,
        .stButton > button *,
        .stDownloadButton > button * {
            color: #FFFFFF !important;
        }
        [data-testid="stFileUploaderDropzone"] button {
            background-color: #43484E !important;
            border-color: #374151 !important;
        }
        .stButton > button:hover,
        .stDownloadButton > button:hover,
        [data-testid="stFileUploaderDropzone"]:hover {
            background-color: #4B5158 !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

PARQUET_FILE = "macro_log.parquet"
EXPECTED_COLS = ["Date", "Protein", "Carbs", "Fat", "Fibre", "Water", "Calories", "Notes", "FoodInput"]

# --- 1. Parquet Load & Save Helpers ---
def load_log() -> pd.DataFrame:
    if os.path.exists(PARQUET_FILE):
        df = pd.read_parquet(PARQUET_FILE)
        df["Date"] = pd.to_datetime(df["Date"]).dt.date
        for col, default in [
            ("Protein", 0.0), ("Carbs", 0.0), ("Fat", 0.0),
            ("Fibre", 0.0), ("Water", 0.0), ("Calories", 0),
            ("Notes", ""), ("FoodInput", "")
        ]:
            if col not in df.columns:
                df[col] = default
        return df[EXPECTED_COLS]
    return pd.DataFrame(columns=EXPECTED_COLS)

def save_log(df: pd.DataFrame):
    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
    out["Protein"] = pd.to_numeric(out["Protein"], errors="coerce").fillna(0.0).astype(float)
    out["Carbs"] = pd.to_numeric(out["Carbs"], errors="coerce").fillna(0.0).astype(float)
    out["Fat"] = pd.to_numeric(out["Fat"], errors="coerce").fillna(0.0).astype(float)
    out["Fibre"] = pd.to_numeric(out["Fibre"], errors="coerce").fillna(0.0).astype(float)
    out["Water"] = pd.to_numeric(out["Water"], errors="coerce").fillna(0.0).astype(float)
    out["Calories"] = pd.to_numeric(out["Calories"], errors="coerce").fillna(0).astype(int)
    out["Notes"] = out["Notes"].astype(str)
    out["FoodInput"] = out["FoodInput"].astype(str)
    out[EXPECTED_COLS].to_parquet(PARQUET_FILE, index=False)

# --- 2. Color Palette for Tiles (Toned-Down / Muted Version) ---
TILE_COLORS = {
    "Date":    {"bg": "#5A6068", "border": "#43484E", "accent": "#E5E7EB", "text": "#FFFFFF", "sub": "#D1D5DB"},  # Muted slate
    "Calorie": {"bg": "#C28E2C", "border": "#9E7221", "accent": "#FEF3C7", "text": "#FFFFFF", "sub": "#FDE68A"},  # Muted amber
    "Protein": {"bg": "#634B9E", "border": "#4E3A7E", "accent": "#EDE9FE", "text": "#FFFFFF", "sub": "#DDD6FE"},  # Muted violet
    "Carbs":   {"bg": "#2B8A7E", "border": "#206B62", "accent": "#CCFBF1", "text": "#FFFFFF", "sub": "#99F6E4"},  # Muted teal
    "Fat":     {"bg": "#C46D2E", "border": "#9E5522", "accent": "#FFEDD5", "text": "#FFFFFF", "sub": "#FED7AA"},  # Muted orange
    "Fibre":   {"bg": "#2F8F5B", "border": "#236F46", "accent": "#D1FAE5", "text": "#FFFFFF", "sub": "#A7F3D0"},  # Muted emerald
    "Water":   {"bg": "#2E7FA8", "border": "#226384", "accent": "#E0F2FE", "text": "#FFFFFF", "sub": "#BAE6FD"},  # Muted sky blue
}

def render_tile(label: str, value: str, subtext: str = ""):
    c = TILE_COLORS[label]
    sub_html = f"<div style='font-size:0.78rem; color:{c['sub']}; margin-top:4px;'>{subtext}</div>" if subtext else ""
    st.markdown(
        f"""
        <div style="
            background-color:{c['bg']};
            border:1.5px solid {c['border']};
            border-radius:12px;
            padding:14px 16px;
            margin-bottom:10px;
            box-shadow: 0 3px 10px rgba(0, 0, 0, 0.08);
        ">
            <div style="font-size:0.82rem; font-weight:600; color:{c['accent']}; letter-spacing:0.02em;">
                {label}
            </div>
            <div style="font-size:1.55rem; font-weight:700; color:{c['text']}; margin-top:4px;">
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

# --- 3. Fallback Model List ---
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
]

# --- 4. Pydantic Schema ---
class MacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    water_l: float
    calories: int
    summary: str

# --- 5. Initialize API Key ---
api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.warning("Add your API key in Streamlit Secrets (or sidebar) to enable food parsing.")
    api_key = st.sidebar.text_input("Or paste API Key", type="password")

def analyze_food(food_text: str, key: str) -> MacroEstimate:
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
            return MacroEstimate.model_validate_json(response.text)
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"Could not analyze intake right now. Please try again. ({last_error})")

# --- 6. Load Data from Parquet ---
df = load_log()

# Sidebar Controls
st.sidebar.header("Date & Data")
selected_date = st.sidebar.date_input("Selected Day", value=date.today())

st.sidebar.divider()
st.sidebar.subheader("Import CSV")
uploaded_file = st.sidebar.file_uploader("Merge/Upload Macro CSV", type=["csv"])
if uploaded_file is not None:
    if st.sidebar.button("Import CSV into Parquet", use_container_width=True):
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
        df = pd.concat([df, loaded[EXPECTED_COLS]], ignore_index=True)
        save_log(df)
        st.sidebar.success("Imported and saved to macro_log.parquet!")
        st.rerun()

# Clear Logs for Selected Day
st.sidebar.divider()
if st.sidebar.button(f"Clear Logs for {selected_date.strftime('%Y-%m-%d')}", use_container_width=True):
    df = df[df["Date"] != selected_date]
    save_log(df)
    st.sidebar.success(f"Cleared all logs for {selected_date.strftime('%Y-%m-%d')}.")
    st.rerun()

# --- 7. Modal Dialog for "Edit Day Intake" ---
@st.dialog(f"Edit Day Intake ({selected_date.strftime('%Y-%m-%d')})")
def edit_day_intake_modal():
    target_date = st.date_input("Date", value=selected_date)
    scribble = st.text_area(
        "Scribble what you ate and drank:",
        placeholder="e.g., 2 dosas with sambar, 150g grilled chicken, 1 cup rice, 1 banana, 2.5L water.",
        height=140,
    )
    mode = st.radio(
        "How should this update the day?",
        ["Add to day's existing intake", "Replace day's total"],
        horizontal=True,
    )

    if st.button("Analyze & Save", type="primary", use_container_width=True):
        if not api_key:
            st.error("Please add your API key first.")
            return
        if not scribble.strip():
            st.warning("Type something you ate before analyzing.")
            return

        with st.spinner("Calculating..."):
            try:
                est = analyze_food(scribble, api_key)
            except Exception as e:
                st.error(f"Error: {e}")
                return

        current_df = load_log()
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
            current_df = current_df[current_df["Date"] != target_date]

        updated_df = pd.concat([current_df, new_entry], ignore_index=True)
        save_log(updated_df)
        st.success(f"Saved! ({est.calories} kcal)")
        st.rerun()

# --- 8. Header & Button ---
head_col, btn_col = st.columns([3, 1.2])
with head_col:
    st.title("Daily Macro & Averages Dashboard")
with btn_col:
    st.write("")
    if st.button(f"Edit Day Intake ({selected_date.strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()

# --- 9. Prepare Daily & Rolling Averages ---
if not df.empty:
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
else:
    daily_df = pd.DataFrame(columns=EXPECTED_COLS)

selected_ts = pd.to_datetime(selected_date)
day_subset = daily_df[daily_df["Date"] == selected_ts]

if not day_subset.empty:
    today_stats = day_subset.iloc[0].to_dict()
else:
    today_stats = {"Calories": 0, "Protein": 0.0, "Carbs": 0.0, "Fat": 0.0, "Fibre": 0.0, "Water": 0.0}

def get_avg_dict(days: int) -> tuple[dict, int]:
    if daily_df.empty:
        return {"Calories": 0, "Protein": 0.0, "Carbs": 0.0, "Fat": 0.0, "Fibre": 0.0, "Water": 0.0}, 0
    cutoff = selected_ts - timedelta(days=days - 1)
    subset = daily_df[(daily_df["Date"] >= cutoff) & (daily_df["Date"] <= selected_ts)]
    if subset.empty:
        return {"Calories": 0, "Protein": 0.0, "Carbs": 0.0, "Fat": 0.0, "Fibre": 0.0, "Water": 0.0}, 0
    means = subset[["Calories", "Protein", "Carbs", "Fat", "Fibre", "Water"]].mean().to_dict()
    return means, len(subset)

week_avg, week_days = get_avg_dict(7)
month_avg, month_days = get_avg_dict(30)

# --- 10. TOP ROW: Daily Tiles (Left) | Food Intake List (Right) ---
top_left, top_right = st.columns(2, gap="large")

with top_left:
    render_macro_dashboard(
        title="Daily Intake",
        date_label="Selected Day (auto-defaults to today)",
        date_val=selected_date.strftime("%Y-%m-%d"),
        stats=today_stats,
        show_deltas=(month_days > 0),
        ref_stats=month_avg if month_days > 0 else None,
    )

with top_right:
    st.subheader(f"Food Intake List ({selected_date.strftime('%Y-%m-%d')})")
    today_entries = df[df["Date"] == selected_date]

    with st.container(border=True):
        if today_entries.empty:
            st.write("No food logged for this day yet. Click **Edit Day Intake** to add your meals.")
        else:
            for idx, (_, row) in enumerate(today_entries.iterrows(), start=1):
                item_text = str(row["FoodInput"]).strip() or str(row["Notes"]).strip() or "Logged entry"
                st.markdown(
                    f"**{idx}.** {item_text}  \n"
                    f"<span style='color:#374151; font-size:0.85rem;'>"
                    f"{int(row['Calories'])} kcal &nbsp;|&nbsp; P: {row['Protein']:.1f}g &nbsp;|&nbsp; "
                    f"C: {row['Carbs']:.1f}g &nbsp;|&nbsp; F: {row['Fat']:.1f}g &nbsp;|&nbsp; "
                    f"Fib: {row['Fibre']:.1f}g &nbsp;|&nbsp; W: {row['Water']:.2f}L"
                    f"</span>",
                    unsafe_allow_html=True,
                )
                if idx < len(today_entries):
                    st.divider()

    btn_c1, btn_c2 = st.columns(2)
    with btn_c1:
        if not daily_df.empty:
            st.download_button(
                label="Download Log (CSV)",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name="macro_log.csv",
                mime="text/csv",
                use_container_width=True,
            )
    with btn_c2:
        if not today_entries.empty:
            if st.button("Clear This Day", use_container_width=True):
                df = df[df["Date"] != selected_date]
                save_log(df)
                st.rerun()

st.divider()

# --- 11. BOTTOM ROW: Weekly Avg Tiles (Left) | Monthly Avg Tiles (Right) ---
bot_left, bot_right = st.columns(2, gap="large")

with bot_left:
    week_start = (selected_ts - timedelta(days=6)).strftime("%b %d")
    week_end = selected_ts.strftime("%b %d, %Y")
    render_macro_dashboard(
        title="Weekly Average (7-Day)",
        date_label=f"Based on {week_days} logged day(s)",
        date_val=f"{week_start} – {week_end}",
        stats=week_avg,
    )

with bot_right:
    month_start = (selected_ts - timedelta(days=29)).strftime("%b %d")
    month_end = selected_ts.strftime("%b %d, %Y")
    render_macro_dashboard(
        title="Monthly Average (30-Day)",
        date_label=f"Based on {month_days} logged day(s)",
        date_val=f"{month_start} – {month_end}",
        stats=month_avg,
    )
