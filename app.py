import base64
import io
import os
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st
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
        /* Match black inputs, selectbox, file uploader, and buttons to Date tile grey (#5A6068) */
        [data-testid="stDateInput"] input,
        [data-testid="stDateInput"] > div > div,
        [data-testid="stTextInput"] input,
        [data-testid="stSelectbox"] > div > div,
        [data-testid="stFileUploaderDropzone"],
        .stButton > button,
        .stDownloadButton > button {
            background-color: #5A6068 !important;
            border: 1px solid #43484E !important;
            color: #FFFFFF !important;
        }
        [data-testid="stDateInput"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stSelectbox"] > div > div *,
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
DEFAULT_PROFILE = "Default"  # Change this to your name if you want existing rows assigned to it
GUEST_PROFILE = "Guest"
EXPECTED_COLS = [
    "Profile",
    "Date",
    "Protein",
    "Carbs",
    "Fat",
    "Fibre",
    "Water",
    "Calories",
    "Notes",
    "FoodInput",
]


def _normalize_df(df: pd.DataFrame, default_profile: str = DEFAULT_PROFILE) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=EXPECTED_COLS)
    out = df.copy()
    if "Profile" not in out.columns:
        out["Profile"] = default_profile
    out["Profile"] = out["Profile"].fillna(default_profile).astype(str).str.strip()
    out.loc[out["Profile"] == "", "Profile"] = default_profile
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.date
    for col, default in [
        ("Protein", 0.0),
        ("Carbs", 0.0),
        ("Fat", 0.0),
        ("Fibre", 0.0),
        ("Water", 0.0),
        ("Calories", 0),
        ("Notes", ""),
        ("FoodInput", ""),
    ]:
        if col not in out.columns:
            out[col] = default
    out["Protein"] = pd.to_numeric(out["Protein"], errors="coerce").fillna(0.0).astype(float)
    out["Carbs"] = pd.to_numeric(out["Carbs"], errors="coerce").fillna(0.0).astype(float)
    out["Fat"] = pd.to_numeric(out["Fat"], errors="coerce").fillna(0.0).astype(float)
    out["Fibre"] = pd.to_numeric(out["Fibre"], errors="coerce").fillna(0.0).astype(float)
    out["Water"] = pd.to_numeric(out["Water"], errors="coerce").fillna(0.0).astype(float)
    out["Calories"] = pd.to_numeric(out["Calories"], errors="coerce").fillna(0).astype(int)
    out["Notes"] = out["Notes"].fillna("").astype(str)
    out["FoodInput"] = out["FoodInput"].fillna("").astype(str)
    return out[EXPECTED_COLS]


def _df_to_parquet_bytes(df: pd.DataFrame) -> bytes:
    out = _normalize_df(df)
    out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
    buf = io.BytesIO()
    out.to_parquet(buf, index=False)
    return buf.getvalue()


# --- 1. Local Parquet Load & Save Helpers ---
def load_log_local() -> pd.DataFrame:
    if os.path.exists(PARQUET_FILE):
        return _normalize_df(pd.read_parquet(PARQUET_FILE))
    return pd.DataFrame(columns=EXPECTED_COLS)


def save_log_local(df: pd.DataFrame) -> None:
    parent = os.path.dirname(PARQUET_FILE)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(PARQUET_FILE, "wb") as f:
        f.write(_df_to_parquet_bytes(df))


# --- 1b. GitHub Contents API Persistence ---
def _github_cfg():
    token = st.secrets.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    repo = st.secrets.get("GITHUB_REPO") or os.getenv("GITHUB_REPO", "viswanathmatashri-blip/Calorie-track")
    branch = st.secrets.get("GITHUB_BRANCH") or os.getenv("GITHUB_BRANCH", "main")
    path = st.secrets.get("GITHUB_DATA_PATH") or os.getenv("GITHUB_DATA_PATH", "data/macro_log.parquet")
    return token, repo, branch, path


def _gh_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def fetch_github_log() -> tuple[pd.DataFrame, str | None, bool]:
    """Returns (df, sha, synced_from_github)."""
    token, repo, branch, path = _github_cfg()
    if not token:
        return load_log_local(), None, False

    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    r = requests.get(url, headers=_gh_headers(token), params={"ref": branch}, timeout=15)
    if r.status_code == 404:
        return pd.DataFrame(columns=EXPECTED_COLS), None, True
    r.raise_for_status()

    payload = r.json()
    raw = base64.b64decode(payload["content"])
    df = _normalize_df(pd.read_parquet(io.BytesIO(raw)))
    return df, payload.get("sha"), True


def persist_log(df: pd.DataFrame, note: str = "Update macro log") -> tuple[bool, str]:
    """Saves locally and commits to GitHub when GITHUB_TOKEN is configured."""
    normalized = _normalize_df(df)
    save_log_local(normalized)

    token, repo, branch, path = _github_cfg()
    if not token:
        return True, "Saved locally (GITHUB_TOKEN not set)."

    encoded = base64.b64encode(_df_to_parquet_bytes(normalized)).decode("ascii")
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = _gh_headers(token)
    sha = st.session_state.get("parquet_sha")

    for _ in range(3):
        body = {"message": note, "content": encoded, "branch": branch}
        if sha:
            body["sha"] = sha
        r = requests.put(url, headers=headers, json=body, timeout=20)
        if r.status_code == 409:
            _, latest_sha, _ = fetch_github_log()
            sha = latest_sha
            continue
        if r.status_code in (200, 201):
            new_sha = r.json().get("content", {}).get("sha")
            st.session_state["parquet_sha"] = new_sha
            return True, f"Synced to GitHub ({path})."
        return False, f"GitHub sync failed ({r.status_code}): {r.text[:200]}"

    return False, "GitHub sync conflicted after retries."


def init_log_state() -> pd.DataFrame:
    if "macro_df" not in st.session_state or "parquet_sha" not in st.session_state:
        try:
            df_init, sha_init, synced = fetch_github_log()
            save_log_local(df_init)
            st.session_state["macro_df"] = df_init
            st.session_state["parquet_sha"] = sha_init
            st.session_state["gh_status"] = "Synced with GitHub." if synced else "Local only (no token)."
        except Exception as e:
            st.session_state["macro_df"] = load_log_local()
            st.session_state["parquet_sha"] = None
            st.session_state["gh_status"] = f"GitHub load error: {e}"
    if "guest_df" not in st.session_state:
        st.session_state["guest_df"] = pd.DataFrame(columns=EXPECTED_COLS)
    if "profiles" not in st.session_state:
        saved_profiles = sorted(
            {p for p in st.session_state["macro_df"]["Profile"].dropna().astype(str).str.strip().tolist() if p and p != GUEST_PROFILE}
        )
        if DEFAULT_PROFILE not in saved_profiles:
            saved_profiles.insert(0, DEFAULT_PROFILE)
        st.session_state["profiles"] = saved_profiles
    if "active_profile" not in st.session_state:
        st.session_state["active_profile"] = st.session_state["profiles"][0]
    return st.session_state["macro_df"]


# --- 2. Color Palette for Tiles (Toned-Down / Muted Version) ---
TILE_COLORS = {
    "Date": {"bg": "#5A6068", "border": "#43484E", "accent": "#E5E7EB", "text": "#FFFFFF", "sub": "#D1D5DB"},
    "Calorie": {"bg": "#C28E2C", "border": "#9E7221", "accent": "#FEF3C7", "text": "#FFFFFF", "sub": "#FDE68A"},
    "Protein": {"bg": "#634B9E", "border": "#4E3A7E", "accent": "#EDE9FE", "text": "#FFFFFF", "sub": "#DDD6FE"},
    "Carbs": {"bg": "#2B8A7E", "border": "#206B62", "accent": "#CCFBF1", "text": "#FFFFFF", "sub": "#99F6E4"},
    "Fat": {"bg": "#C46D2E", "border": "#9E5522", "accent": "#FFEDD5", "text": "#FFFFFF", "sub": "#FED7AA"},
    "Fibre": {"bg": "#2F8F5B", "border": "#236F46", "accent": "#D1FAE5", "text": "#FFFFFF", "sub": "#A7F3D0"},
    "Water": {"bg": "#2E7FA8", "border": "#226384", "accent": "#E0F2FE", "text": "#FFFFFF", "sub": "#BAE6FD"},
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


def render_macro_dashboard(
    title: str,
    date_label: str,
    date_val: str,
    stats: dict,
    show_deltas: bool = False,
    ref_stats: dict = None,
):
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


# --- 6. Load Data (GitHub-backed with local fallback) ---
all_df = init_log_state()

# --- 6b. Sidebar Profile Switcher & Creation ---
st.sidebar.header("Profile")
profile_options = st.session_state["profiles"] + [GUEST_PROFILE]
if st.session_state["active_profile"] not in profile_options:
    st.session_state["active_profile"] = profile_options[0]

selected_profile = st.sidebar.selectbox(
    "Active Profile",
    options=profile_options,
    index=profile_options.index(st.session_state["active_profile"]),
)
st.session_state["active_profile"] = selected_profile
is_guest = selected_profile == GUEST_PROFILE

with st.sidebar.expander("Create New Profile"):
    new_profile_name = st.text_input("Enter name", placeholder="e.g., Priya, Arun")
    if st.button("Create Profile", use_container_width=True):
        clean_name = new_profile_name.strip()
        if not clean_name:
            st.warning("Enter a valid name.")
        elif clean_name.lower() == GUEST_PROFILE.lower():
            st.warning("Guest is already available in the dropdown.")
        elif clean_name not in st.session_state["profiles"]:
            st.session_state["profiles"].append(clean_name)
            st.session_state["profiles"] = sorted(st.session_state["profiles"])
            st.session_state["active_profile"] = clean_name
            st.rerun()
        else:
            st.session_state["active_profile"] = clean_name
            st.rerun()

if is_guest:
    df = _normalize_df(st.session_state["guest_df"], default_profile=GUEST_PROFILE)
    st.sidebar.info("Guest mode: entries stay in this session only and are not saved to GitHub.")
else:
    df = _normalize_df(all_df[all_df["Profile"] == selected_profile], default_profile=selected_profile)

st.sidebar.divider()
st.sidebar.header("Date & Data")
selected_date = st.sidebar.date_input("Selected Day", value=date.today())
st.sidebar.caption(
    f"Storage: {'Guest (temporary)' if is_guest else st.session_state.get('gh_status', 'Ready')} "
    f"({len(df)} rows for {selected_profile})"
)

if not is_guest and st.sidebar.button("Reload from GitHub", use_container_width=True):
    try:
        df_gh, sha_gh, _ = fetch_github_log()
        save_log_local(df_gh)
        st.session_state["macro_df"] = df_gh
        st.session_state["parquet_sha"] = sha_gh
        st.session_state["gh_status"] = "Synced with GitHub."
        saved_profiles = sorted(
            {p for p in df_gh["Profile"].dropna().astype(str).str.strip().tolist() if p and p != GUEST_PROFILE}
        )
        for p in st.session_state["profiles"]:
            if p not in saved_profiles:
                saved_profiles.append(p)
        st.session_state["profiles"] = sorted(saved_profiles)
        st.sidebar.success("Reloaded latest Parquet from GitHub.")
        st.rerun()
    except Exception as e:
        st.sidebar.error(f"Reload failed: {e}")

st.sidebar.divider()
st.sidebar.subheader("Import CSV")
uploaded_file = st.sidebar.file_uploader("Merge/Upload Macro CSV", type=["csv"])
if uploaded_file is not None:
    if st.sidebar.button(f"Import CSV into {selected_profile}", use_container_width=True):
        loaded = pd.read_csv(uploaded_file)
        loaded["Date"] = pd.to_datetime(loaded["Date"]).dt.date
        if "Profile" not in loaded.columns:
            loaded["Profile"] = selected_profile
        for col, default in [
            ("Protein", 0.0),
            ("Carbs", 0.0),
            ("Fat", 0.0),
            ("Fibre", 0.0),
            ("Water", 0.0),
            ("Notes", ""),
            ("FoodInput", ""),
        ]:
            if col not in loaded.columns:
                loaded[col] = default
        if "Calories" not in loaded.columns:
            loaded["Calories"] = (loaded["Protein"] * 4) + (loaded["Carbs"] * 4) + (loaded["Fat"] * 9)

        if is_guest:
            loaded["Profile"] = GUEST_PROFILE
            merged_guest = _normalize_df(pd.concat([df, loaded[EXPECTED_COLS]], ignore_index=True), GUEST_PROFILE)
            st.session_state["guest_df"] = merged_guest
            st.sidebar.success("Imported into Guest session!")
        else:
            loaded["Profile"] = loaded["Profile"].fillna(selected_profile).astype(str).str.strip()
            merged_all = _normalize_df(pd.concat([all_df, loaded[EXPECTED_COLS]], ignore_index=True))
            ok, msg = persist_log(merged_all, note=f"Import CSV for {selected_profile}")
            st.session_state["macro_df"] = merged_all
            st.session_state["gh_status"] = msg
            if ok:
                st.sidebar.success(msg)
            else:
                st.sidebar.warning(msg)
        st.rerun()

# Clear Logs for Selected Day
st.sidebar.divider()
if st.sidebar.button(f"Clear {selected_profile}'s Logs ({selected_date.strftime('%Y-%m-%d')})", use_container_width=True):
    if is_guest:
        st.session_state["guest_df"] = _normalize_df(df[df["Date"] != selected_date], GUEST_PROFILE)
        st.sidebar.success(f"Cleared Guest logs for {selected_date.strftime('%Y-%m-%d')}.")
    else:
        filtered_all = _normalize_df(
            all_df[~((all_df["Profile"] == selected_profile) & (all_df["Date"] == selected_date))]
        )
        ok, msg = persist_log(
            filtered_all,
            note=f"Clear {selected_profile} logs for {selected_date.strftime('%Y-%m-%d')}",
        )
        st.session_state["macro_df"] = filtered_all
        st.session_state["gh_status"] = msg
        st.sidebar.success(f"Cleared {selected_profile}'s logs for {selected_date.strftime('%Y-%m-%d')}. {msg}")
    st.rerun()


# --- 7. Modal Dialog for "Edit Day Intake" ---
@st.dialog(f"Edit Day Intake — {selected_profile} ({selected_date.strftime('%Y-%m-%d')})")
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

        new_entry = pd.DataFrame(
            [
                {
                    "Profile": selected_profile,
                    "Date": target_date,
                    "Protein": round(est.protein_g, 1),
                    "Carbs": round(est.carbs_g, 1),
                    "Fat": round(est.fat_g, 1),
                    "Fibre": round(est.fibre_g, 1),
                    "Water": round(est.water_l, 2),
                    "Calories": int(est.calories),
                    "Notes": est.summary,
                    "FoodInput": scribble.strip(),
                }
            ]
        )

        if is_guest:
            current_guest = _normalize_df(st.session_state.get("guest_df"), GUEST_PROFILE)
            if mode == "Replace day's total":
                current_guest = current_guest[current_guest["Date"] != target_date]
            st.session_state["guest_df"] = _normalize_df(
                pd.concat([current_guest, new_entry], ignore_index=True), GUEST_PROFILE
            )
            st.success(f"Saved for Guest session! ({est.calories} kcal)")
        else:
            current_all = _normalize_df(st.session_state.get("macro_df", load_log_local()))
            if mode == "Replace day's total":
                current_all = current_all[
                    ~((current_all["Profile"] == selected_profile) & (current_all["Date"] == target_date))
                ]
            updated_all = _normalize_df(pd.concat([current_all, new_entry], ignore_index=True))
            ok, msg = persist_log(
                updated_all,
                note=f"Log intake for {selected_profile} ({target_date.strftime('%Y-%m-%d')})",
            )
            st.session_state["macro_df"] = updated_all
            st.session_state["gh_status"] = msg
            if ok:
                st.success(f"Saved for {selected_profile}! ({est.calories} kcal) — {msg}")
            else:
                st.warning(f"Saved locally, but {msg}")
        st.rerun()


# --- 8. Header & Button ---
head_col, btn_col = st.columns([3, 1.2])
with head_col:
    st.title(f"Daily Macro Dashboard — {selected_profile}")
with btn_col:
    st.write("")
    if st.button(f"Edit Day Intake ({selected_date.strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()

# --- 9. Prepare Daily & Rolling Averages ---
if not df.empty:
    daily_df = df.groupby("Date", as_index=False).agg(
        {
            "Protein": "sum",
            "Carbs": "sum",
            "Fat": "sum",
            "Fibre": "sum",
            "Water": "sum",
            "Calories": "sum",
            "Notes": lambda x: " | ".join(filter(None, x.astype(str))),
        }
    )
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
        date_label=f"Profile: {selected_profile}",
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
            st.write(f"No food logged for **{selected_profile}** on this day yet. Click **Edit Day Intake** to add meals.")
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
                label=f"Download {selected_profile} Log (CSV)",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name=f"macro_log_{selected_profile.lower().replace(' ', '_')}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    with btn_c2:
        if not today_entries.empty:
            if st.button("Clear This Day", use_container_width=True):
                if is_guest:
                    st.session_state["guest_df"] = _normalize_df(df[df["Date"] != selected_date], GUEST_PROFILE)
                else:
                    filtered_all = _normalize_df(
                        all_df[~((all_df["Profile"] == selected_profile) & (all_df["Date"] == selected_date))]
                    )
                    ok, msg = persist_log(
                        filtered_all,
                        note=f"Clear {selected_profile} logs for {selected_date.strftime('%Y-%m-%d')}",
                    )
                    st.session_state["macro_df"] = filtered_all
                    st.session_state["gh_status"] = msg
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
