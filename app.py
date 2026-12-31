import hashlib
import json
import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Daily Macro Dashboard", layout="wide")

DATA_DIR = Path("data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

PROFILES = {
    "Viswanath": {"is_her_profile": False, "floor_kcal": 1700},
    "Her": {"is_her_profile": True, "floor_kcal": 1400},
}

COLUMNS = [
    "date",
    "food_text",
    "calories",
    "protein_g",
    "carbs_g",
    "fat_g",
    "fibre_g",
    "water_l",
    "food_quality_pct",
    "protein_quality_pct",
    "effective_protein_g",
]


def profile_parquet_path(profile: str) -> Path:
    safe = profile.strip().lower().replace(" ", "_")
    return DATA_DIR / f"macro_log_{safe}.parquet"


def load_profile_df(profile: str) -> pd.DataFrame:
    path = profile_parquet_path(profile)
    if path.exists():
        df = pd.read_parquet(path)
    else:
        df = pd.DataFrame(columns=COLUMNS)

    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        for num_col in [
            "calories",
            "protein_g",
            "carbs_g",
            "fat_g",
            "fibre_g",
            "water_l",
            "food_quality_pct",
            "protein_quality_pct",
            "effective_protein_g",
        ]:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce").fillna(0.0)
    return df[COLUMNS]


def save_profile_df(profile: str, df: pd.DataFrame) -> None:
    df = df[COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    df.to_parquet(profile_parquet_path(profile), index=False)


def heuristic_quality_scores(food_text: str, protein_g: float) -> dict:
    """Fallback scorer when GEMINI_API_KEY is unset or unavailable."""
    text = (food_text or "").lower()
    if not text.strip():
        return {
            "food_quality_pct": None,
            "protein_quality_pct": None,
            "effective_protein_g": 0.0,
        }

    whole_hits = sum(
        k in text
        for k in ["egg", "chicken", "fish", "curd", "yogurt", "banana", "milk", "rice", "oats", "veg", "fruit"]
    )
    processed_hits = sum(
        k in text
        for k in ["syrup", "soda", "chips", "biscuit", "cookie", "candy", "instant", "processed", "sauce"]
    )
    food_q = max(0, min(100, 75 + whole_hits * 5 - processed_hits * 20))

    if "whey" in text or "isolate" in text:
        prot_q = 98
    elif "egg" in text or "chicken" in text or "fish" in text or "milk" in text or "curd" in text:
        prot_q = 90
    elif "soy" in text or "tofu" in text or "paneer" in text:
        prot_q = 82
    else:
        prot_q = 65

    eff_pro = round(protein_g * (prot_q / 100.0), 1)
    return {
        "food_quality_pct": int(food_q),
        "protein_quality_pct": int(prot_q),
        "effective_protein_g": eff_pro,
    }


def score_with_gemini(food_text: str, protein_g: float) -> dict:
    """Calls Gemini for structured food/protein quality %, with safe fallback."""
    if not food_text.strip():
        return {
            "food_quality_pct": None,
            "protein_quality_pct": None,
            "effective_protein_g": 0.0,
        }

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return heuristic_quality_scores(food_text, protein_g)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = f"""
Score this daily food log:
Food log: "{food_text}"
Total logged protein (g): {protein_g}

Rules:
1. food_quality_pct (0-100): 100 = whole, unprocessed natural foods; 0 = ultra-processed foods.
2. protein_quality_pct (0-100): 100 = complete amino acid profile & high bioavailability (like whey); lower for incomplete/less absorbable protein sources.

Return ONLY valid JSON:
{{"food_quality_pct": 0, "protein_quality_pct": 0}}
"""
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        data = json.loads(resp.text)
        food_q = max(0, min(100, int(data["food_quality_pct"])))
        prot_q = max(0, min(100, int(data["protein_quality_pct"])))
        eff_pro = round(protein_g * (prot_q / 100.0), 1)
        return {
            "food_quality_pct": food_q,
            "protein_quality_pct": prot_q,
            "effective_protein_g": eff_pro,
        }
    except Exception:
        return heuristic_quality_scores(food_text, protein_g)


def get_cached_quality(profile: str, day_str: str, food_text: str, protein_g: float) -> dict:
    cache = st.session_state.setdefault("quality_cache", {})
    digest = hashlib.sha256(f"{profile}|{day_str}|{food_text}|{protein_g:.1f}".encode()).hexdigest()
    if digest not in cache:
        cache[digest] = score_with_gemini(food_text, protein_g)
    return cache[digest]


def compute_window_stats(df: pd.DataFrame, end_day: date, days: int) -> dict:
    start_day = end_day - timedelta(days=days - 1)
    start_str, end_str = start_day.strftime("%Y-%m-%d"), end_day.strftime("%Y-%m-%d")
    sub = df[(df["date"] >= start_str) & (df["date"] <= end_str)]
    logged_days = sub["date"].nunique()
    if logged_days == 0:
        return {
            "logged_days": 0,
            "calories": 0.0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fibre_g": 0.0,
            "water_l": 0.0,
            "effective_protein_g": 0.0,
        }
    grouped = sub.groupby("date", as_index=False)[
        ["calories", "protein_g", "carbs_g", "fat_g", "fibre_g", "water_l", "effective_protein_g"]
    ].sum()
    means = grouped.mean(numeric_only=True).to_dict()
    means["logged_days"] = int(logged_days)
    return means


def render_low_fuel_banner(calories: float, profile_name: str, is_her_profile: bool, floor_kcal: int) -> None:
    if not (0 < calories < 1200):
        return
    gap = max(0, int(round(floor_kcal - calories)))
    if is_her_profile:
        msg = "You eat like a cat, while you're a human girl—please eat more."
        sub = f"Low-fuel hug alert · ~{gap} kcal shy of a safer {floor_kcal} kcal floor (try 2 eggs + curd rice or a shake)."
        icon = "😿"
    else:
        msg = "You're running below baseline fuel today."
        sub = f"~{gap} kcal shy of your {floor_kcal} kcal target."
        icon = "🪫"

    st.markdown(
        f"""
        <div style="
            display:flex; align-items:center; gap:12px;
            padding:11px 15px; border-radius:10px;
            background:#fff3e6; border:1px solid #f4b886; border-left:5px solid #e07a38;
            color:#4a2511; margin:8px 0 12px 0;
        ">
            <span style="font-size:1.45rem; line-height:1;">{icon}</span>
            <div>
                <div style="font-weight:700; font-size:0.95rem;">{profile_name}: {msg}</div>
                <div style="font-size:0.82rem; opacity:0.9;">{sub}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_compact_tiles(
    day_totals: dict,
    avg30: dict,
    food_q: int | None,
    prot_q: int | None,
    effective_protein_g: float,
) -> None:
    food_q_str = "—" if food_q is None else f"{food_q}%"
    prot_q_str = "—" if prot_q is None else f"{prot_q}%"

    tiles = [
        ("Calorie", f"{day_totals['calories']:.0f} kcal", f"{day_totals['calories'] - avg30['calories']:+.0f} vs 30d", "#16a3d8"),
        ("Protein", f"{day_totals['protein_g']:.1f} g", f"{day_totals['protein_g'] - avg30['protein_g']:+.1f} g vs 30d", "#0b5c9e"),
        ("Carbs", f"{day_totals['carbs_g']:.1f} g", f"{day_totals['carbs_g'] - avg30['carbs_g']:+.1f} g vs 30d", "#0c8fd6"),
        ("Fat", f"{day_totals['fat_g']:.1f} g", f"{day_totals['fat_g'] - avg30['fat_g']:+.1f} g vs 30d", "#083d73"),
        ("Fibre", f"{day_totals['fibre_g']:.1f} g", f"{day_totals['fibre_g'] - avg30['fibre_g']:+.1f} g vs 30d", "#0897b4"),
        ("Water", f"{day_totals['water_l']:.2f} L", f"{day_totals['water_l'] - avg30['water_l']:+.2f} L vs 30d", "#0a84cf"),
        ("Food Quality", food_q_str, "Whole 100% · Ultra 0%", "#0f766e"),
        ("Protein Quality", prot_q_str, f"Eff: {effective_protein_g:.1f} g", "#1d4ed8"),
    ]

    cards_html = "".join(
        f"""
        <div style="
            background:{bg}; color:#fff; border-radius:10px;
            padding:9px 11px; min-height:78px;
            display:flex; flex-direction:column; justify-content:space-between;
        ">
            <div style="font-size:0.72rem; opacity:0.92; font-weight:600;">{title}</div>
            <div style="font-size:1.22rem; font-weight:700; line-height:1.15;">{val}</div>
            <div style="font-size:0.67rem; opacity:0.86; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{sub}</div>
        </div>
        """
        for title, val, sub, bg in tiles
    )

    st.markdown(
        f"""
        <div style="
            display:grid;
            grid-template-columns:repeat(4, minmax(0, 1fr));
            gap:8px;
            margin-top:6px;
        ">
            {cards_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# Sidebar
with st.sidebar:
    st.header("Profile")
    profile = st.selectbox("Active Profile", list(PROFILES.keys()), index=0)
    st.divider()
    st.header("Date & Data")
    selected_day = st.date_input("Selected Day", value=date(2026, 12, 31))
    day_str = selected_day.strftime("%Y-%m-%d")

    df = load_profile_df(profile)
    st.caption(f"Synced ({profile_parquet_path(profile)}) • {len(df)} rows")

    uploaded = st.file_uploader("Merge/Upload Macro CSV", type=["csv"])
    if uploaded is not None:
        inc = pd.read_csv(uploaded)
        df = pd.concat([df, inc], ignore_index=True).drop_duplicates(subset=["date", "food_text"], keep="last")
        save_profile_df(profile, df)
        st.success("CSV merged.")
        st.rerun()

# Header
top_l, top_r = st.columns([4, 1.4])
with top_l:
    st.title(f"Daily Macro Dashboard — {profile}")
with top_r:
    edit_mode = st.button(f"Edit Day Intake ({selected_day.strftime('%b %d')})", use_container_width=True, type="primary")

if edit_mode:
    st.session_state["show_editor"] = True

if st.session_state.get("show_editor", False):
    with st.form("edit_day_form", clear_on_submit=False):
        st.subheader(f"Log / Update {profile} — {day_str}")
        existing_row = df[df["date"] == day_str]
        init_text = existing_row["food_text"].iloc[-1] if not existing_row.empty else ""
        init_cal = float(existing_row["calories"].sum()) if not existing_row.empty else 0.0
        init_pro = float(existing_row["protein_g"].sum()) if not existing_row.empty else 0.0
        init_carb = float(existing_row["carbs_g"].sum()) if not existing_row.empty else 0.0
        init_fat = float(existing_row["fat_g"].sum()) if not existing_row.empty else 0.0
        init_fib = float(existing_row["fibre_g"].sum()) if not existing_row.empty else 0.0
        init_wat = float(existing_row["water_l"].sum()) if not existing_row.empty else 0.0

        food_text = st.text_area("Foods logged", value=init_text, height=70)
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        calories = c1.number_input("Calories (kcal)", min_value=0.0, value=init_cal, step=25.0)
        protein_g = c2.number_input("Protein (g)", min_value=0.0, value=init_pro, step=2.0)
        carbs_g = c3.number_input("Carbs (g)", min_value=0.0, value=init_carb, step=5.0)
        fat_g = c4.number_input("Fat (g)", min_value=0.0, value=init_fat, step=2.0)
        fibre_g = c5.number_input("Fibre (g)", min_value=0.0, value=init_fib, step=1.0)
        water_l = c6.number_input("Water (L)", min_value=0.0, value=init_wat, step=0.25)

        s_col, x_col = st.columns([1, 1])
        if s_col.form_submit_button("Save Day"):
            q = get_cached_quality(profile, day_str, food_text, protein_g)
            new_row = pd.DataFrame(
                [
                    {
                        "date": day_str,
                        "food_text": food_text,
                        "calories": calories,
                        "protein_g": protein_g,
                        "carbs_g": carbs_g,
                        "fat_g": fat_g,
                        "fibre_g": fibre_g,
                        "water_l": water_l,
                        "food_quality_pct": q["food_quality_pct"] or 0,
                        "protein_quality_pct": q["protein_quality_pct"] or 0,
                        "effective_protein_g": q["effective_protein_g"],
                    }
                ]
            )
            df = df[df["date"] != day_str]
            df = pd.concat([df, new_row], ignore_index=True)
            save_profile_df(profile, df)
            st.session_state["show_editor"] = False
            st.rerun()
        if x_col.form_submit_button("Cancel"):
            st.session_state["show_editor"] = False
            st.rerun()

# Compute stats
day_df = df[df["date"] == day_str]
day_food_text = " | ".join(day_df["food_text"].dropna().astype(str).tolist()) if not day_df.empty else ""
day_totals = {
    "calories": float(day_df["calories"].sum()) if not day_df.empty else 0.0,
    "protein_g": float(day_df["protein_g"].sum()) if not day_df.empty else 0.0,
    "carbs_g": float(day_df["carbs_g"].sum()) if not day_df.empty else 0.0,
    "fat_g": float(day_df["fat_g"].sum()) if not day_df.empty else 0.0,
    "fibre_g": float(day_df["fibre_g"].sum()) if not day_df.empty else 0.0,
    "water_l": float(day_df["water_l"].sum()) if not day_df.empty else 0.0,
}
avg30 = compute_window_stats(df, selected_day, 30)
q_scores = get_cached_quality(profile, day_str, day_food_text, day_totals["protein_g"])

left, right = st.columns([1.25, 1], gap="large")

with left:
    st.subheader("Daily Intake")
    st.info(f"**Date:** {day_str}  |  Profile: {profile}")
    render_compact_tiles(
        day_totals=day_totals,
        avg30=avg30,
        food_q=q_scores["food_quality_pct"],
        prot_q=q_scores["protein_quality_pct"],
        effective_protein_g=q_scores["effective_protein_g"],
    )

with right:
    st.subheader(f"Food Intake List ({day_str})")
    if day_df.empty or not day_food_text.strip():
        st.caption(f"No food logged for {profile} on this day yet. Click Edit Day Intake to add meals.")
    else:
        for i, row in day_df.reset_index(drop=True).iterrows():
            st.markdown(
                f"**{i + 1}.** {row['food_text']}  \n"
                f"`{row['calories']:.0f} kcal | P: {row['protein_g']:.1f}g (Eff: {row['effective_protein_g']:.1f}g) | "
                f"C: {row['carbs_g']:.1f}g | F: {row['fat_g']:.1f}g | Fib: {row['fibre_g']:.1f}g | W: {row['water_l']:.2f}L`"
            )

    st.download_button(
        f"Download {profile} Log (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"macro_log_{profile.lower()}.csv",
        mime="text/csv",
        use_container_width=True,
    )

    p_meta = PROFILES[profile]
    render_low_fuel_banner(
        calories=day_totals["calories"],
        profile_name=profile,
        is_her_profile=p_meta["is_her_profile"],
        floor_kcal=p_meta["floor_kcal"],
    )

st.divider()
st.caption("Great things start with baby steps. Starting with 2 eggs a day is the stepping stone to greatness.")
