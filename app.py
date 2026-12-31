import base64
import io
import json
import os
import re
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types
from pydantic import BaseModel

st.set_page_config(page_title="Macro Tracker Dashboard", layout="wide")

# --- 0. Theme Definitions ---
THEMES = {
    "Muted Grey": {
        "app_bg": "#B9BBB6",
        "sidebar_bg": "#A6A9A3",
        "sidebar_text": "#111827",
        "header_bg": "#B9BBB6",
        "main_text": "#111827",
        "sub_text": "#374151",
        "container_bg": "#D7D2CB",
        "container_border": "#8E918B",
        "widget_bg": "#5A6068",
        "widget_border": "#43484E",
        "widget_hover": "#4B5158",
        "widget_text": "#FFFFFF",
        "primary_btn_bg": "#5A6068",
        "primary_btn_border": "#43484E",
        "primary_btn_text": "#FFFFFF",
        "expander_body_bg": "#A6A9A3",
        "tiles": {
            "Date":            {"bg": "#5A6068", "border": "#43484E", "accent": "#E5E7EB", "text": "#FFFFFF", "sub": "#D1D5DB"},
            "Calorie":         {"bg": "#C28E2C", "border": "#9E7221", "accent": "#FEF3C7", "text": "#FFFFFF", "sub": "#FDE68A"},
            "Protein":         {"bg": "#634B9E", "border": "#4E3A7E", "accent": "#EDE9FE", "text": "#FFFFFF", "sub": "#DDD6FE"},
            "Carbs":           {"bg": "#2B8A7E", "border": "#206B62", "accent": "#CCFBF1", "text": "#FFFFFF", "sub": "#99F6E4"},
            "Fat":             {"bg": "#C46D2E", "border": "#9E5522", "accent": "#FFEDD5", "text": "#FFFFFF", "sub": "#FED7AA"},
            "Fibre":           {"bg": "#2F8F5B", "border": "#236F46", "accent": "#D1FAE5", "text": "#FFFFFF", "sub": "#A7F3D0"},
            "Water":           {"bg": "#2E7FA8", "border": "#226384", "accent": "#E0F2FE", "text": "#FFFFFF", "sub": "#BAE6FD"},
            "Food Quality":    {"bg": "#4D7C5D", "border": "#3A5F47", "accent": "#DCFCE7", "text": "#FFFFFF", "sub": "#BBF7D0"},
            "Protein Quality": {"bg": "#7C4D8B", "border": "#603A6D", "accent": "#F3E8FF", "text": "#FFFFFF", "sub": "#E9D5FF"},
        },
    },
    "Dark": {
        "app_bg": "#111315",
        "sidebar_bg": "#181B1F",
        "sidebar_text": "#F3F4F6",
        "header_bg": "#111315",
        "main_text": "#F9FAFB",
        "sub_text": "#9CA3AF",
        "container_bg": "#181B1F",
        "container_border": "#30363D",
        "widget_bg": "#22272E",
        "widget_border": "#373E47",
        "widget_hover": "#2D333B",
        "widget_text": "#F3F4F6",
        "primary_btn_bg": "#E14D63",
        "primary_btn_border": "#C93B50",
        "primary_btn_text": "#FFFFFF",
        "expander_body_bg": "#181B1F",
        "tiles": {
            "Date":            {"bg": "#1E293B", "border": "#334155", "accent": "#94A3B8", "text": "#FFFFFF", "sub": "#94A3B8"},
            "Calorie":         {"bg": "#3A1D22", "border": "#9F3A47", "accent": "#FB7185", "text": "#FFFFFF", "sub": "#FDA4AF"},
            "Protein":         {"bg": "#172536", "border": "#2F6690", "accent": "#60A5FA", "text": "#FFFFFF", "sub": "#93C5FD"},
            "Carbs":           {"bg": "#3B2D10", "border": "#A16207", "accent": "#FBBF24", "text": "#FFFFFF", "sub": "#FDE68A"},
            "Fat":             {"bg": "#3A2012", "border": "#B45309", "accent": "#FB923C", "text": "#FFFFFF", "sub": "#FDBA74"},
            "Fibre":           {"bg": "#122B21", "border": "#1F7A54", "accent": "#34D399", "text": "#FFFFFF", "sub": "#6EE7B7"},
            "Water":           {"bg": "#0F2B36", "border": "#0E7490", "accent": "#22D3EE", "text": "#FFFFFF", "sub": "#67E8F9"},
            "Food Quality":    {"bg": "#142B1E", "border": "#2E7D52", "accent": "#4ADE80", "text": "#FFFFFF", "sub": "#86EFAC"},
            "Protein Quality": {"bg": "#281936", "border": "#7E4EA8", "accent": "#C084FC", "text": "#FFFFFF", "sub": "#D8B4FE"},
        },
    },
    "Blue Aqua": {
        "app_bg": "#FFFFFF",
        "sidebar_bg": "#14619E",
        "sidebar_text": "#FFFFFF",
        "header_bg": "#FFFFFF",
        "main_text": "#0F2942",
        "sub_text": "#476582",
        "container_bg": "#F4FAFE",
        "container_border": "#BAE6FD",
        "widget_bg": "#0F4C81",
        "widget_border": "#0A3A63",
        "widget_hover": "#165D9A",
        "widget_text": "#FFFFFF",
        "primary_btn_bg": "#1DA1F2",
        "primary_btn_border": "#1583C9",
        "primary_btn_text": "#FFFFFF",
        "expander_body_bg": "#12568C",
        "tiles": {
            "Date":            {"bg": "#14619E", "border": "#0F4C81", "accent": "#DBEAFE", "text": "#FFFFFF", "sub": "#BFDBFE"},
            "Calorie":         {"bg": "#3CCBF7", "border": "#1BB6E8", "accent": "#ECFEFF", "text": "#FFFFFF", "sub": "#CFFAFE"},
            "Protein":         {"bg": "#1769AA", "border": "#114F82", "accent": "#DBEAFE", "text": "#FFFFFF", "sub": "#BFDBFE"},
            "Carbs":           {"bg": "#1AA6E8", "border": "#1285BD", "accent": "#E0F2FE", "text": "#FFFFFF", "sub": "#BAE6FD"},
            "Fat":             {"bg": "#0E4B7D", "border": "#0A385E", "accent": "#DBEAFE", "text": "#FFFFFF", "sub": "#93C5FD"},
            "Fibre":           {"bg": "#00A3C4", "border": "#00829E", "accent": "#CFFAFE", "text": "#FFFFFF", "sub": "#A5F3FC"},
            "Water":           {"bg": "#0EA5E9", "border": "#0284C7", "accent": "#E0F2FE", "text": "#FFFFFF", "sub": "#BAE6FD"},
            "Food Quality":    {"bg": "#0D9488", "border": "#0F766E", "accent": "#CCFBF1", "text": "#FFFFFF", "sub": "#99F6E4"},
            "Protein Quality": {"bg": "#4F46E5", "border": "#4338CA", "accent": "#E0E7FF", "text": "#FFFFFF", "sub": "#C7D2FE"},
        },
    },
}

if "theme_name" not in st.session_state or st.session_state["theme_name"] not in THEMES:
    qp_theme = st.query_params.get("theme")
    st.session_state["theme_name"] = qp_theme if qp_theme in THEMES else "Muted Grey"

THEME = THEMES[st.session_state["theme_name"]]
TILE_COLORS = THEME["tiles"]


def apply_theme_css(t: dict):
    st.markdown(
        f"""
        <style>
            .stApp {{
                background-color: {t['app_bg']};
                color: {t['main_text']};
            }}
            [data-testid="stSidebar"] {{
                background-color: {t['sidebar_bg']};
                color: {t['sidebar_text']};
            }}
            [data-testid="stSidebar"] h1,
            [data-testid="stSidebar"] h2,
            [data-testid="stSidebar"] h3,
            [data-testid="stSidebar"] p,
            [data-testid="stSidebar"] label,
            [data-testid="stSidebar"] span,
            [data-testid="stSidebar"] .stCaption {{
                color: {t['sidebar_text']} !important;
            }}
            header[data-testid="stHeader"] {{
                background-color: {t['header_bg']};
            }}
            .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label, .stApp span {{
                color: {t['main_text']};
            }}
            [data-testid="stVerticalBlockBorderWrapper"] {{
                background-color: {t['container_bg']};
                border-color: {t['container_border']} !important;
            }}
            [data-testid="stDateInput"] input,
            [data-testid="stDateInput"] > div > div,
            [data-testid="stTextInput"] input,
            [data-testid="stSelectbox"] > div > div,
            [data-testid="stFileUploaderDropzone"],
            .stButton > button,
            .stDownloadButton > button,
            [data-testid="stPopover"] > button {{
                background-color: {t['widget_bg']} !important;
                border: 1px solid {t['widget_border']} !important;
                color: {t['widget_text']} !important;
            }}
            [data-testid="stDateInput"] input,
            [data-testid="stTextInput"] input,
            [data-testid="stSelectbox"] > div > div *,
            [data-testid="stFileUploaderDropzone"] *,
            .stButton > button *,
            .stDownloadButton > button *,
            [data-testid="stPopover"] > button * {{
                color: {t['widget_text']} !important;
            }}
            [data-testid="stFileUploaderDropzone"] button {{
                background-color: {t['widget_border']} !important;
                border-color: {t['widget_border']} !important;
            }}
            .stButton > button[kind="primary"] {{
                background-color: {t['primary_btn_bg']} !important;
                border: 1px solid {t['primary_btn_border']} !important;
                color: {t['primary_btn_text']} !important;
            }}
            .stButton > button[kind="primary"] * {{
                color: {t['primary_btn_text']} !important;
            }}
            .stButton > button:hover,
            .stDownloadButton > button:hover,
            [data-testid="stPopover"] > button:hover,
            [data-testid="stFileUploaderDropzone"]:hover {{
                background-color: {t['widget_hover']} !important;
            }}
            [data-testid="stPopoverBody"] {{
                background-color: #E7E5E0 !important;
                border: 1px solid #8E918B !important;
                color: #111827 !important;
            }}
            [data-testid="stPopoverBody"] label,
            [data-testid="stPopoverBody"] span,
            [data-testid="stPopoverBody"] p {{
                color: #111827 !important;
                font-weight: 600 !important;
            }}
            [data-testid="stPopoverBody"] [role="radiogroup"] label {{
                padding: 4px 8px;
                border-radius: 6px;
            }}
            [data-testid="stPopoverBody"] [role="radiogroup"] label:has(input[value="Muted Grey"]) > div:first-child {{
                border-color: #6B7280 !important;
                background-color: #6B7280 !important;
            }}
            [data-testid="stPopoverBody"] [role="radiogroup"] label:has(input[value="Dark"]) > div:first-child {{
                border-color: #111827 !important;
                background-color: #111827 !important;
            }}
            [data-testid="stPopoverBody"] [role="radiogroup"] label:has(input[value="Blue Aqua"]) > div:first-child {{
                border-color: #0EA5E9 !important;
                background-color: #0EA5E9 !important;
            }}
            [data-testid="stPopoverBody"] [role="radiogroup"] input[type="radio"] {{
                accent-color: #111827;
            }}
            [data-testid="stExpander"] summary,
            [data-testid="stExpander"] details > summary {{
                background-color: {t['widget_bg']} !important;
                border: 1px solid {t['widget_border']} !important;
                border-radius: 8px !important;
                color: {t['widget_text']} !important;
            }}
            [data-testid="stExpander"] summary *,
            [data-testid="stExpander"] summary svg {{
                color: {t['widget_text']} !important;
                fill: {t['widget_text']} !important;
            }}
            [data-testid="stExpander"] summary:hover {{
                background-color: {t['widget_hover']} !important;
            }}
            [data-testid="stExpander"] [data-testid="stExpanderDetails"] {{
                background-color: {t['expander_body_bg']} !important;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


apply_theme_css(THEME)

GUEST_PROFILE = "Guest"
LEGACY_LOCAL_PARQUET = "macro_log.parquet"
PROMPT_FILE = "prompt.txt"
EXPECTED_COLS = [
    "Date",
    "Protein",
    "Carbs",
    "Fat",
    "Fibre",
    "Water",
    "Calories",
    "FoodQuality",
    "ProteinQuality",
    "EffectiveProtein",
    "Notes",
    "FoodInput",
]


def slugify_profile(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return slug or "profile"


def profile_local_path(profile: str) -> str:
    return f"macro_log_{slugify_profile(profile)}.parquet"


def profile_github_path(profile: str) -> str:
    base_dir = (st.secrets.get("GITHUB_DATA_DIR") or os.getenv("GITHUB_DATA_DIR") or "data").strip("/")
    return f"{base_dir}/macro_log_{slugify_profile(profile)}.parquet"


def profiles_index_github_path() -> str:
    base_dir = (st.secrets.get("GITHUB_DATA_DIR") or os.getenv("GITHUB_DATA_DIR") or "data").strip("/")
    return f"{base_dir}/profiles.json"


def legacy_github_path() -> str:
    return st.secrets.get("GITHUB_DATA_PATH") or os.getenv("GITHUB_DATA_PATH") or "data/macro_log.parquet"


def _normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=EXPECTED_COLS)
    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.date
    for col, default in [
        ("Protein", 0.0),
        ("Carbs", 0.0),
        ("Fat", 0.0),
        ("Fibre", 0.0),
        ("Water", 0.0),
        ("Calories", 0),
        ("FoodQuality", 0.0),
        ("ProteinQuality", 0.0),
        ("EffectiveProtein", 0.0),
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
    out["FoodQuality"] = pd.to_numeric(out["FoodQuality"], errors="coerce").fillna(0.0).clip(0.0, 100.0).astype(float)
    out["ProteinQuality"] = pd.to_numeric(out["ProteinQuality"], errors="coerce").fillna(0.0).clip(0.0, 100.0).astype(float)
    out["EffectiveProtein"] = pd.to_numeric(out["EffectiveProtein"], errors="coerce").fillna(0.0).astype(float)
    out["Notes"] = out["Notes"].fillna("").astype(str)
    out["FoodInput"] = out["FoodInput"].fillna("").astype(str)
    return out[EXPECTED_COLS]


def _df_to_parquet_bytes(df: pd.DataFrame) -> bytes:
    out = _normalize_df(df)
    out["Date"] = pd.to_datetime(out["Date"]).dt.strftime("%Y-%m-%d")
    buf = io.BytesIO()
    out.to_parquet(buf, index=False)
    return buf.getvalue()


# --- 1. GitHub Contents API Helpers ---
def _github_cfg():
    token = st.secrets.get("GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    repo = st.secrets.get("GITHUB_REPO") or os.getenv("GITHUB_REPO", "viswanathmatashri-blip/Calorie-track")
    branch = st.secrets.get("GITHUB_BRANCH") or os.getenv("GITHUB_BRANCH", "main")
    return token, repo, branch


def _gh_headers(token: str | None) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def gh_get_file(path: str) -> tuple[bytes | None, str | None]:
    token, repo, branch = _github_cfg()
    url = f"[https://api.github.com/repos/](https://api.github.com/repos/){repo}/contents/{path}"
    r = requests.get(url, headers=_gh_headers(token), params={"ref": branch}, timeout=15)
    if r.status_code == 404:
        return None, None
    r.raise_for_status()
    payload = r.json()
    return base64.b64decode(payload["content"]), payload.get("sha")


def gh_put_file(path: str, content_bytes: bytes, sha: str | None, note: str) -> tuple[bool, str | None, str]:
    token, repo, branch = _github_cfg()
    if not token:
        return True, sha, "Saved locally (GITHUB_TOKEN not set)."

    encoded = base64.b64encode(content_bytes).decode("ascii")
    url = f"[https://api.github.com/repos/](https://api.github.com/repos/){repo}/contents/{path}"
    headers = _gh_headers(token)
    cur_sha = sha

    for _ in range(3):
        body = {"message": note, "content": encoded, "branch": branch}
        if cur_sha:
            body["sha"] = cur_sha
        r = requests.put(url, headers=headers, json=body, timeout=20)
        if r.status_code == 409:
            _, cur_sha = gh_get_file(path)
            continue
        if r.status_code in (200, 201):
            new_sha = r.json().get("content", {}).get("sha")
            return True, new_sha, f"Synced to GitHub ({path})."
        return False, cur_sha, f"GitHub sync failed ({r.status_code}): {r.text[:200]}"

    return False, cur_sha, "GitHub sync conflicted after retries."


def gh_delete_file(path: str, sha: str | None, note: str) -> tuple[bool, str]:
    token, repo, branch = _github_cfg()
    if not token:
        return True, "Removed locally."
    if not sha:
        _, sha = gh_get_file(path)
    if not sha:
        return True, "Already absent on GitHub."
    url = f"[https://api.github.com/repos/](https://api.github.com/repos/){repo}/contents/{path}"
    r = requests.delete(
        url,
        headers=_gh_headers(token),
        json={"message": note, "sha": sha, "branch": branch},
        timeout=20,
    )
    if r.status_code in (200, 404):
        return True, f"Deleted {path} on GitHub."
    return False, f"Delete failed ({r.status_code}): {r.text[:200]}"


@st.cache_data(ttl=300, show_spinner=False)
def load_footer_facts_from_github(repo: str, branch: str, has_token: bool) -> list[str]:
    fallback = [
        "Eating dal for protein is like drinking beer for hydration",
        "Almonds are not a protein snack. If you eat enough almonds to hit 30 g of protein, you’ll also hit your calorie limit for the week.",
        "Calling sprouts a protein source is like calling 5000 steps strength training",
        "Chickpeas for protein is like installing a check valve for throttling",
    ]
    try:
        raw, _ = gh_get_file("facts.txt")
        if raw is None:
            return fallback
        lines = [
            line.strip().strip('"').strip("'")
            for line in raw.decode("utf-8").splitlines()
            if line.strip()
        ]
        return lines or fallback
    except Exception:
        if os.path.exists("facts.txt"):
            with open("facts.txt", "r", encoding="utf-8") as f:
                lines = [
                    line.strip().strip('"').strip("'")
                    for line in f.read().splitlines()
                    if line.strip()
                ]
            if lines:
                return lines
        return fallback


# --- 2. Profile Index & Per-Profile Parquet I/O (including Guest) ---
def load_profiles_index() -> tuple[list[str], str | None]:
    raw, sha = gh_get_file(profiles_index_github_path())
    if raw is not None:
        data = json.loads(raw.decode("utf-8"))
        names = [
            str(n).strip()
            for n in data.get("profiles", [])
            if str(n).strip()
            and str(n).strip() != GUEST_PROFILE
            and str(n).strip().lower() != "default"
        ]
        return sorted(set(names)), sha

    local_idx = "profiles.json"
    if os.path.exists(local_idx):
        with open(local_idx, "r", encoding="utf-8") as f:
            data = json.load(f)
        names = [
            str(n).strip()
            for n in data.get("profiles", [])
            if str(n).strip()
            and str(n).strip() != GUEST_PROFILE
            and str(n).strip().lower() != "default"
        ]
        return sorted(set(names)), None
    return [], None


def save_profiles_index(profiles: list[str]) -> str:
    clean = sorted(
        {
            p.strip()
            for p in profiles
            if p.strip() and p.strip() != GUEST_PROFILE and p.strip().lower() != "default"
        }
    )
    payload = json.dumps({"profiles": clean}, indent=2).encode("utf-8")
    with open("profiles.json", "wb") as f:
        f.write(payload)
    sha = st.session_state.get("profiles_sha")
    _, new_sha, msg = gh_put_file(profiles_index_github_path(), payload, sha, "Update profiles index")
    st.session_state["profiles_sha"] = new_sha
    return msg


def load_profile_df(profile: str) -> tuple[pd.DataFrame, str | None, str]:
    local_path = profile_local_path(profile)
    gh_path = profile_github_path(profile)

    try:
        raw, sha = gh_get_file(gh_path)
        if raw is not None:
            df = _normalize_df(pd.read_parquet(io.BytesIO(raw)))
            with open(local_path, "wb") as f:
                f.write(_df_to_parquet_bytes(df))
            return df, sha, f"Synced ({gh_path})"
    except Exception as e:
        if os.path.exists(local_path):
            return _normalize_df(pd.read_parquet(local_path)), None, f"Local fallback ({e})"
        return pd.DataFrame(columns=EXPECTED_COLS), None, f"GitHub error: {e}"

    if os.path.exists(local_path):
        return _normalize_df(pd.read_parquet(local_path)), None, f"Local ({local_path})"
    return pd.DataFrame(columns=EXPECTED_COLS), None, f"New ({gh_path})"


def save_profile_df(profile: str, df: pd.DataFrame, note: str = "Update macro log") -> tuple[bool, str]:
    normalized = _normalize_df(df)
    local_path = profile_local_path(profile)
    with open(local_path, "wb") as f:
        f.write(_df_to_parquet_bytes(normalized))

    gh_path = profile_github_path(profile)
    sha_map = st.session_state.setdefault("profile_shas", {})
    ok, new_sha, msg = gh_put_file(gh_path, _df_to_parquet_bytes(normalized), sha_map.get(profile), note)
    sha_map[profile] = new_sha
    return ok, msg


def get_legacy_unassigned_df() -> tuple[pd.DataFrame, str | None, str]:
    try:
        raw, sha = gh_get_file(legacy_github_path())
        if raw is not None:
            df = _normalize_df(pd.read_parquet(io.BytesIO(raw)))
            if not df.empty:
                return df, sha, f"GitHub ({legacy_github_path()})"
    except Exception:
        pass

    if os.path.exists(LEGACY_LOCAL_PARQUET):
        df = _normalize_df(pd.read_parquet(LEGACY_LOCAL_PARQUET))
        if not df.empty:
            return df, None, f"Local ({LEGACY_LOCAL_PARQUET})"
    return pd.DataFrame(columns=EXPECTED_COLS), None, ""


def init_state():
    if "profiles" not in st.session_state:
        try:
            names, idx_sha = load_profiles_index()
        except Exception:
            names, idx_sha = [], None
        st.session_state["profiles"] = names
        st.session_state["profiles_sha"] = idx_sha

    st.session_state.setdefault("profile_dfs", {})
    st.session_state.setdefault("profile_shas", {})
    st.session_state.setdefault("profile_status", {})
    st.session_state.setdefault("quick_estimate", None)
    st.session_state.setdefault("daily_feedback_cache", {})

    if "active_profile" not in st.session_state:
        if st.session_state["profiles"]:
            st.session_state["active_profile"] = st.session_state["profiles"][0]
        else:
            st.session_state["active_profile"] = GUEST_PROFILE


# --- 3. Tile Rendering ---
def render_tile(label: str, value: str, subtext: str = "", compact: bool = False):
    c = TILE_COLORS[label]
    if compact:
        pad = "9px 11px"
        radius = "10px"
        margin_b = "8px"
        lbl_size = "0.72rem"
        val_size = "1.18rem"
        sub_size = "0.68rem"
        val_mt = "2px"
        sub_mt = "2px"
    else:
        pad = "14px 16px"
        radius = "12px"
        margin_b = "10px"
        lbl_size = "0.82rem"
        val_size = "1.55rem"
        sub_size = "0.78rem"
        val_mt = "4px"
        sub_mt = "4px"

    sub_html = (
        f"<div style='font-size:{sub_size}; color:{c['sub']}; margin-top:{sub_mt};'>{subtext}</div>"
        if subtext
        else ""
    )
    st.markdown(
        f"""
        <div style="
            background-color:{c['bg']};
            border:1.5px solid {c['border']};
            border-radius:{radius};
            padding:{pad};
            margin-bottom:{margin_b};
            box-shadow: 0 3px 10px rgba(0, 0, 0, 0.08);
        ">
            <div style="font-size:{lbl_size}; font-weight:600; color:{c['accent']}; letter-spacing:0.02em;">
                {label}
            </div>
            <div style="font-size:{val_size}; font-weight:700; color:{c['text']}; margin-top:{val_mt};">
                {value}
            </div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_daily_macro_dashboard(
    title: str,
    date_label: str,
    date_val: str,
    stats: dict,
    show_deltas: bool = False,
    ref_stats: dict = None,
):
    st.subheader(title)
    render_tile("Date", date_val, date_label, compact=True)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        delta = f"{int(stats['Calories'] - ref_stats['Calories']):+d} vs 30d" if show_deltas and ref_stats else ""
        render_tile("Calorie", f"{int(stats['Calories']):,} kcal", delta, compact=True)
    with c2:
        delta = f"{stats['Protein'] - ref_stats['Protein']:+.1f}g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Protein", f"{stats['Protein']:.1f} g", delta, compact=True)
    with c3:
        delta = f"{stats['Carbs'] - ref_stats['Carbs']:+.1f}g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Carbs", f"{stats['Carbs']:.1f} g", delta, compact=True)
    with c4:
        delta = f"{stats['Fat'] - ref_stats['Fat']:+.1f}g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Fat", f"{stats['Fat']:.1f} g", delta, compact=True)

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        delta = f"{stats['Fibre'] - ref_stats['Fibre']:+.1f}g vs 30d" if show_deltas and ref_stats else ""
        render_tile("Fibre", f"{stats['Fibre']:.1f} g", delta, compact=True)
    with c6:
        delta = f"{stats['Water'] - ref_stats['Water']:+.2f}L vs 30d" if show_deltas and ref_stats else ""
        render_tile("Water", f"{stats['Water']:.2f} L", delta, compact=True)
    with c7:
        fq = float(stats.get("FoodQuality", 0.0))
        render_tile("Food Quality", f"{fq:.0f}%", "Whole vs processed", compact=True)
    with c8:
        pq = float(stats.get("ProteinQuality", 0.0))
        eff_p = float(stats.get("EffectiveProtein", 0.0))
        render_tile("Protein Quality", f"{pq:.0f}%", f"Effective: {eff_p:.1f} g", compact=True)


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


# --- 4. Fallback Model List & Prompt Loader ---
FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]

DEFAULT_ANALYZE_PROMPT = (
    "Analyze the following food and water intake description. Strictly respect the exact weights/quantities "
    "specified (e.g., if '100 gm' is written, calculate strictly for 100 g total cooked dish weight, NOT a full bowl/serving).\n"
    "Break down mixed dishes into approximate ingredient weights internally before summing totals for:\n"
    "- protein_g, carbs_g, fat_g, fibre_g, water_l (litres of water/fluids consumed; 0 if not mentioned), and total calories.\n"
    "- food_quality_pct (0 to 100): 100% if completely whole, natural, minimally processed foods; "
    "0% if fully ultra-processed/junk food. Assign a calorie-weighted % across the meal.\n"
    "- protein_quality_pct (0 to 100): 100% for maximum absorbability & complete amino acid profile "
    "(e.g., whey protein, whole eggs, milk/casein), reducing % according to lower bioavailability/digestibility "
    "and limiting amino acids (e.g., chicken/fish ~90-95%, soy/tofu ~80-85%, dal/lentils/beans ~55-70%, grains/wheat/nuts ~40-55%). "
    "Assign a protein-gram-weighted average % for the meal (0 if no meaningful protein).\n"
    "- summary: a brief 1-line summary of the breakdown.\n\n"
    "Intake: {food_text}"
)


def load_prompt_template(path: str = PROMPT_FILE) -> str:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            if content:
                return content
        except Exception:
            pass
    return DEFAULT_ANALYZE_PROMPT


# --- 5. Pydantic Schemas ---
class MacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    water_l: float
    calories: int
    food_quality_pct: float
    protein_quality_pct: float
    summary: str


class QuickMacroEstimate(BaseModel):
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    water_l: float
    calories: int
    notes: str
    assumptions: list[str]


class DailyFeedback(BaseModel):
    verdict: str
    pros: str
    cons: str
    to_improve: str


# --- 6. Initialize API Key ---
api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.warning("Add your API key in Streamlit Secrets (or sidebar) to enable food parsing.")
    api_key = st.sidebar.text_input("Or paste API Key", type="password")


def analyze_food(food_text: str, key: str) -> MacroEstimate:
    client = genai.Client(api_key=key)
    template = load_prompt_template()
    if "{food_text}" in template:
        prompt = template.format(food_text=food_text)
    else:
        prompt = f"{template}\n\nIntake: {food_text}"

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


def estimate_food_quick(food_text: str, key: str) -> QuickMacroEstimate:
    client = genai.Client(api_key=key)
    prompt = (
        "Estimate approximate calories and macros for the food/drink description below WITHOUT logging it. "
        "Strictly respect any explicit gram/ml weights given. "
        "Return protein_g, carbs_g, fat_g, fibre_g, water_l, calories, concise notes, and a list of "
        "specific assumptions (portion sizes, raw vs cooked weight, oil/cooking method, brand/type).\n\n"
        f"Food: {food_text}"
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=QuickMacroEstimate,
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
            return QuickMacroEstimate.model_validate_json(response.text)
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"Could not estimate macros right now. Please try again. ({last_error})")


def generate_daily_feedback(stats: dict, meals_list: list[str], key: str) -> DailyFeedback:
    client = genai.Client(api_key=key)
    meals_text = "; ".join(meals_list)
    prompt = (
        "Review this single day's food intake and macros, then give a concise, practical assessment.\n"
        f"Meals: {meals_text}\n"
        f"Totals: {int(stats['Calories'])} kcal | Protein: {stats['Protein']:.1f}g "
        f"(Effective: {stats['EffectiveProtein']:.1f}g, Quality: {stats['ProteinQuality']:.0f}%) | "
        f"Carbs: {stats['Carbs']:.1f}g | Fat: {stats['Fat']:.1f}g | "
        f"Fibre: {stats['Fibre']:.1f}g | Water: {stats['Water']:.2f}L | "
        f"Food Quality: {stats['FoodQuality']:.0f}%\n\n"
        "Return:\n"
        "- verdict: 1 short phrase summarizing the day (e.g., 'Balanced meal with all macros' or 'High-protein, low-calorie start').\n"
        "- pros: 1 concise sentence on what went well.\n"
        "- cons: 1 concise sentence on what is lacking or off.\n"
        "- to_improve: 1 concise, actionable suggestion for the rest of the day or tomorrow."
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=DailyFeedback,
        temperature=0.3,
    )

    last_error = None
    for model_name in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            return DailyFeedback.model_validate_json(response.text)
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"Could not generate daily feedback. ({last_error})")


# --- 7. Init State & Profile Switcher ---
init_state()

st.sidebar.header("Profile")
profile_options = [p for p in st.session_state["profiles"] if p.lower() != "default"] + [GUEST_PROFILE]
if st.session_state["active_profile"] not in profile_options:
    st.session_state["active_profile"] = profile_options[0]

selected_profile = st.sidebar.selectbox(
    "Active Profile",
    options=profile_options,
    index=profile_options.index(st.session_state["active_profile"]),
)
st.session_state["active_profile"] = selected_profile
is_guest = selected_profile == GUEST_PROFILE

legacy_df, legacy_sha, legacy_src = get_legacy_unassigned_df()

with st.sidebar.expander("Create Profile ID"):
    new_profile_name = st.text_input("Enter name", placeholder="")
    allocate_legacy = False
    remove_legacy_after = False
    if not legacy_df.empty:
        st.caption(f"Found {len(legacy_df)} unassigned rows in {legacy_src}.")
        allocate_legacy = st.checkbox("Allocate existing Parquet data to this ID", value=True)
        if allocate_legacy:
            remove_legacy_after = st.checkbox("Move (delete legacy file after allocating)", value=True)

    if st.button("Create Profile", use_container_width=True):
        clean_name = new_profile_name.strip()
        if not clean_name:
            st.warning("Enter a name.")
        elif clean_name.lower() == GUEST_PROFILE.lower():
            st.warning("Guest is already in the list.")
        elif clean_name.lower() == "default":
            st.warning("Default is not supported.")
        else:
            profiles = [p for p in st.session_state["profiles"] if p.lower() != "default"]
            if clean_name not in profiles:
                profiles.append(clean_name)
                profiles = sorted(profiles)
                st.session_state["profiles"] = profiles
                save_profiles_index(profiles)

            existing_df, sha_val, status_msg = load_profile_df(clean_name)
            st.session_state["profile_shas"][clean_name] = sha_val

            if allocate_legacy and not legacy_df.empty:
                merged = _normalize_df(pd.concat([existing_df, legacy_df], ignore_index=True))
                ok, msg = save_profile_df(clean_name, merged, note=f"Allocate legacy Parquet to {clean_name}")
                st.session_state["profile_dfs"][clean_name] = merged
                st.session_state["profile_status"][clean_name] = msg
                if ok and remove_legacy_after:
                    if os.path.exists(LEGACY_LOCAL_PARQUET):
                        os.remove(LEGACY_LOCAL_PARQUET)
                    if legacy_sha:
                        gh_delete_file(legacy_github_path(), legacy_sha, f"Move legacy Parquet to {clean_name}")
            else:
                if clean_name not in st.session_state["profile_dfs"]:
                    save_profile_df(clean_name, existing_df, note=f"Create profile {clean_name}")
                    st.session_state["profile_dfs"][clean_name] = existing_df
                    st.session_state["profile_status"][clean_name] = status_msg

            st.session_state["active_profile"] = clean_name
            st.rerun()

if selected_profile not in st.session_state["profile_dfs"]:
    loaded_df, sha_val, status_msg = load_profile_df(selected_profile)
    st.session_state["profile_dfs"][selected_profile] = loaded_df
    st.session_state["profile_shas"][selected_profile] = sha_val
    st.session_state["profile_status"][selected_profile] = status_msg
df = _normalize_df(st.session_state["profile_dfs"][selected_profile])
status_text = st.session_state["profile_status"].get(selected_profile, "Ready")

st.sidebar.divider()
st.sidebar.header("Date & Data")
selected_date = st.sidebar.date_input("Selected Day", value=date.today())
st.sidebar.caption(f"{status_text} • {len(df)} rows")

if st.sidebar.button("Reload Profile from GitHub", use_container_width=True):
    loaded_df, sha_val, status_msg = load_profile_df(selected_profile)
    st.session_state["profile_dfs"][selected_profile] = loaded_df
    st.session_state["profile_shas"][selected_profile] = sha_val
    st.session_state["profile_status"][selected_profile] = status_msg
    st.rerun()

st.sidebar.divider()
st.sidebar.subheader("Import CSV")
uploaded_file = st.sidebar.file_uploader("Merge/Upload Macro CSV", type=["csv"])
if uploaded_file is not None:
    if st.sidebar.button(f"Import CSV into {selected_profile}", use_container_width=True):
        loaded = pd.read_csv(uploaded_file)
        loaded["Date"] = pd.to_datetime(loaded["Date"]).dt.date
        if "Calories" not in loaded.columns:
            p = pd.to_numeric(loaded.get("Protein", 0.0), errors="coerce").fillna(0.0)
            c = pd.to_numeric(loaded.get("Carbs", 0.0), errors="coerce").fillna(0.0)
            f = pd.to_numeric(loaded.get("Fat", 0.0), errors="coerce").fillna(0.0)
            loaded["Calories"] = (p * 4) + (c * 4) + (f * 9)
        merged = _normalize_df(pd.concat([df, loaded], ignore_index=True))
        ok, msg = save_profile_df(selected_profile, merged, note=f"Import CSV for {selected_profile}")
        st.session_state["profile_dfs"][selected_profile] = merged
        st.session_state["profile_status"][selected_profile] = msg
        st.sidebar.success(msg) if ok else st.sidebar.warning(msg)
        st.rerun()

st.sidebar.divider()
if st.sidebar.button(f"Clear {selected_profile}'s Logs ({selected_date.strftime('%Y-%m-%d')})", use_container_width=True):
    filtered = _normalize_df(df[df["Date"] != selected_date])
    ok, msg = save_profile_df(
        selected_profile, filtered, note=f"Clear {selected_profile} logs for {selected_date.strftime('%Y-%m-%d')}"
    )
    st.session_state["profile_dfs"][selected_profile] = filtered
    st.session_state["profile_status"][selected_profile] = msg
    st.rerun()


# --- 8. Modal Dialogs ---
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

        protein_g = round(est.protein_g, 1)
        fq_pct = round(max(0.0, min(100.0, est.food_quality_pct)), 1)
        pq_pct = round(max(0.0, min(100.0, est.protein_quality_pct)), 1)
        eff_protein = round(protein_g * (pq_pct / 100.0), 1)

        new_entry = pd.DataFrame(
            [
                {
                    "Date": target_date,
                    "Protein": protein_g,
                    "Carbs": round(est.carbs_g, 1),
                    "Fat": round(est.fat_g, 1),
                    "Fibre": round(est.fibre_g, 1),
                    "Water": round(est.water_l, 2),
                    "Calories": int(est.calories),
                    "FoodQuality": fq_pct,
                    "ProteinQuality": pq_pct,
                    "EffectiveProtein": eff_protein,
                    "Notes": est.summary,
                    "FoodInput": scribble.strip(),
                }
            ]
        )

        current_df = _normalize_df(st.session_state["profile_dfs"][selected_profile])
        if mode == "Replace day's total":
            current_df = current_df[current_df["Date"] != target_date]

        updated_df = _normalize_df(pd.concat([current_df, new_entry], ignore_index=True))
        ok, msg = save_profile_df(
            selected_profile,
            updated_df,
            note=f"Log intake for {selected_profile} ({target_date.strftime('%Y-%m-%d')})",
        )
        st.session_state["profile_dfs"][selected_profile] = updated_df
        st.session_state["profile_status"][selected_profile] = msg
        st.success(f"Saved! ({est.calories} kcal) — {msg}") if ok else st.warning(msg)
        st.rerun()


@st.dialog("Quick Macro Estimator (No Log)")
def quick_estimator_modal():
    food_query = st.text_area(
        "Enter any food or meal to estimate:",
        placeholder="e.g., 2 paneer parathas with butter, 1 cup curd, 1 scoop whey",
        height=130,
    )
    if st.button("Estimate Macros", type="primary", use_container_width=True):
        if not api_key:
            st.error("Please add your API key first.")
            return
        if not food_query.strip():
            st.warning("Enter a food description first.")
            return

        with st.spinner("Estimating macros & assumptions..."):
            try:
                est = estimate_food_quick(food_query.strip(), api_key)
            except Exception as e:
                st.error(f"Error: {e}")
                return

        st.session_state["quick_estimate"] = {
            "query": food_query.strip(),
            "calories": int(est.calories),
            "protein_g": round(est.protein_g, 1),
            "carbs_g": round(est.carbs_g, 1),
            "fat_g": round(est.fat_g, 1),
            "fibre_g": round(est.fibre_g, 1),
            "water_l": round(est.water_l, 2),
            "notes": est.notes.strip(),
            "assumptions": [a.strip() for a in est.assumptions if a.strip()],
        }
        st.rerun()


# --- 9. Header, Theme Popover & Compact Action Icons ---
head_col, theme_col, edit_col, est_col = st.columns([4.7, 0.45, 0.45, 0.45], vertical_alignment="center")
with head_col:
    st.title(f"Daily Macro Dashboard — {selected_profile}")
with theme_col:
    with st.popover("🎨", help="Switch theme"):
        theme_names = list(THEMES.keys())
        chosen_theme = st.radio(
            "Theme",
            options=theme_names,
            index=theme_names.index(st.session_state["theme_name"]),
            label_visibility="collapsed",
        )
        if chosen_theme != st.session_state["theme_name"]:
            st.session_state["theme_name"] = chosen_theme
            st.query_params["theme"] = chosen_theme
            st.rerun()
with edit_col:
    if st.button("✏️", help=f"Edit Day Intake ({selected_date.strftime('%b %d')})", type="primary", use_container_width=True):
        edit_day_intake_modal()
with est_col:
    if st.button("🧮", help="Quick Macro Estimator (shows below Food Intake List)", use_container_width=True):
        quick_estimator_modal()

# --- 10. Prepare Daily & Rolling Averages ---
def _aggregate_day(group: pd.DataFrame) -> pd.Series:
    total_cal = float(group["Calories"].sum())
    total_prot = float(group["Protein"].sum())
    total_eff_prot = float(group["EffectiveProtein"].sum())

    if total_cal > 0:
        fq = float((group["FoodQuality"] * group["Calories"]).sum() / total_cal)
    else:
        fq = float(group["FoodQuality"].mean()) if len(group) else 0.0

    if total_prot > 0:
        if total_eff_prot > 0:
            pq = (total_eff_prot / total_prot) * 100.0
        else:
            pq = float((group["ProteinQuality"] * group["Protein"]).sum() / total_prot)
    else:
        pq = 0.0

    return pd.Series(
        {
            "Protein": total_prot,
            "Carbs": float(group["Carbs"].sum()),
            "Fat": float(group["Fat"].sum()),
            "Fibre": float(group["Fibre"].sum()),
            "Water": float(group["Water"].sum()),
            "Calories": int(total_cal),
            "FoodQuality": round(max(0.0, min(100.0, fq)), 1),
            "ProteinQuality": round(max(0.0, min(100.0, pq)), 1),
            "EffectiveProtein": round(total_eff_prot, 1),
            "Notes": " | ".join(filter(None, group["Notes"].astype(str))),
        }
    )


if not df.empty:
    daily_df = df.groupby("Date", as_index=False).apply(_aggregate_day, include_groups=False)
    daily_df["Date"] = pd.to_datetime(daily_df["Date"])
    daily_df = daily_df.sort_values("Date")
else:
    daily_df = pd.DataFrame(columns=EXPECTED_COLS)

selected_ts = pd.to_datetime(selected_date)
day_subset = daily_df[daily_df["Date"] == selected_ts]

if not day_subset.empty:
    today_stats = day_subset.iloc[0].to_dict()
else:
    today_stats = {
        "Calories": 0,
        "Protein": 0.0,
        "Carbs": 0.0,
        "Fat": 0.0,
        "Fibre": 0.0,
        "Water": 0.0,
        "FoodQuality": 0.0,
        "ProteinQuality": 0.0,
        "EffectiveProtein": 0.0,
    }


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

# --- 11. TOP ROW: Compact Daily Tiles (Left) | Food Intake List + Alert + Feedback Table (Right) ---
top_left, top_right = st.columns(2, gap="large")

with top_left:
    render_daily_macro_dashboard(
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
            st.write(f"No food logged for **{selected_profile}** on this day yet. Click **✏️** to add meals.")
        else:
            for idx, (_, row) in enumerate(today_entries.iterrows(), start=1):
                item_text = str(row["FoodInput"]).strip() or str(row["Notes"]).strip() or "Logged entry"
                st.markdown(
                    f"**{idx}.** {item_text}  \n"
                    f"<span style='color:{THEME['sub_text']}; font-size:0.85rem;'>"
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
                file_name=f"macro_log_{slugify_profile(selected_profile)}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    with btn_c2:
        if not today_entries.empty:
            if st.button("Clear This Day", use_container_width=True):
                filtered = _normalize_df(df[df["Date"] != selected_date])
                ok, msg = save_profile_df(
                    selected_profile,
                    filtered,
                    note=f"Clear {selected_profile} logs for {selected_date.strftime('%Y-%m-%d')}",
                )
                st.session_state["profile_dfs"][selected_profile] = filtered
                st.session_state["profile_status"][selected_profile] = msg
                st.rerun()

    quick_est = st.session_state.get("quick_estimate")
    if quick_est:
        with st.container(border=True):
            hdr_l, hdr_r = st.columns([4, 1], vertical_alignment="center")
            with hdr_l:
                st.markdown("**Quick Macro Estimate**")
                st.caption(quick_est["query"])
            with hdr_r:
                if st.button("Clear", key="clear_quick_est", use_container_width=True):
                    st.session_state["quick_estimate"] = None
                    st.rerun()

            st.markdown(
                f"**{quick_est['calories']} kcal** &nbsp;|&nbsp; "
                f"P: {quick_est['protein_g']:.1f}g &nbsp;|&nbsp; "
                f"C: {quick_est['carbs_g']:.1f}g &nbsp;|&nbsp; "
                f"F: {quick_est['fat_g']:.1f}g &nbsp;|&nbsp; "
                f"Fib: {quick_est['fibre_g']:.1f}g &nbsp;|&nbsp; "
                f"W: {quick_est['water_l']:.2f}L"
            )
            if quick_est.get("notes"):
                st.markdown(f"**Notes:** {quick_est['notes']}")
            if quick_est.get("assumptions"):
                st.markdown("**Assumptions:**")
                for a in quick_est["assumptions"]:
                    st.markdown(f"- {a}")

    if 0 < int(today_stats.get("Calories", 0)) < 1000:
        st.markdown(
            """
            <div style="
                background-color:#D92D20;
                border:1.5px solid #991B1B;
                border-left:5px solid #7F1D1D;
                border-radius:12px;
                padding:14px 16px;
                margin-top:12px;
                color:#FFFFFF;
                font-size:0.98rem;
                font-weight:600;
                line-height:1.45;
            ">
                😿 Low-Fuel Alert: You eat like a cat, while you're a human —please eat more.
            </div>
            """,
            unsafe_allow_html=True,
        )

    # --- Daily Intake Review Table (below Food Intake List & Low-Fuel Alert) ---
    if not today_entries.empty and api_key:
        cache_key = (
            f"{selected_profile}|{selected_date.strftime('%Y-%m-%d')}|"
            f"{int(today_stats['Calories'])}|{round(today_stats['Protein'], 1)}|{len(today_entries)}"
        )
        fb_cache = st.session_state.setdefault("daily_feedback_cache", {})
        if cache_key not in fb_cache:
            meals_list = [
                str(r["FoodInput"]).strip() or str(r["Notes"]).strip() or "Logged entry"
                for _, r in today_entries.iterrows()
            ]
            try:
                with st.spinner("Generating daily nutrition note..."):
                    fb = generate_daily_feedback(today_stats, meals_list, api_key)
                fb_cache[cache_key] = fb.model_dump()
            except Exception as e:
                fb_cache[cache_key] = None
                st.caption(f"Daily note unavailable: {e}")

        fb_data = fb_cache.get(cache_key)
        if fb_data:
            st.markdown(
                f"""
                <div style="
                    margin-top:12px;
                    background-color:{THEME['container_bg']};
                    border:1.5px solid {THEME['container_border']};
                    border-radius:10px;
                    overflow:hidden;
                ">
                    <table style="width:100%; border-collapse:collapse; font-size:0.86rem; color:{THEME['main_text']};">
                        <thead>
                            <tr style="background-color:{THEME['widget_bg']}; color:{THEME['widget_text']};">
                                <th colspan="2" style="text-align:left; padding:8px 12px; font-weight:700;">
                                    Daily Note — {fb_data['verdict']}
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr style="border-top:1px solid {THEME['container_border']};">
                                <td style="padding:7px 12px; font-weight:700; width:105px; vertical-align:top; color:#15803D;">Pros</td>
                                <td style="padding:7px 12px; vertical-align:top;">{fb_data['pros']}</td>
                            </tr>
                            <tr style="border-top:1px solid {THEME['container_border']};">
                                <td style="padding:7px 12px; font-weight:700; vertical-align:top; color:#B91C1C;">Cons</td>
                                <td style="padding:7px 12px; vertical-align:top;">{fb_data['cons']}</td>
                            </tr>
                            <tr style="border-top:1px solid {THEME['container_border']};">
                                <td style="padding:7px 12px; font-weight:700; vertical-align:top; color:#1D4ED8;">To improve</td>
                                <td style="padding:7px 12px; vertical-align:top;">{fb_data['to_improve']}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                """,
                unsafe_allow_html=True,
            )

st.divider()

# --- 12. BOTTOM ROW: Weekly Avg Tiles (Left) | Monthly Avg Tiles (Right) — Intact ---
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

# --- 13. Rotating Footer Facts (from GitHub repo root facts.txt, same branch) ---
gh_token, gh_repo, gh_branch = _github_cfg()
FOOTER_FACTS = load_footer_facts_from_github(gh_repo, gh_branch, bool(gh_token))

components.html(
    f"""
    <div id="macro-fact-ticker" style="
        text-align: center;
        font-style: italic;
        font-weight: 500;
        font-family: 'Source Sans Pro', sans-serif;
        font-size: 1.35rem;
        line-height: 1.45;
        color: {THEME['main_text']};
        padding: 16px 18px 8px 18px;
        min-height: 64px;
        transition: opacity 0.35s ease;
    "></div>
    <script>
    (function() {{
        const facts = {json.dumps(FOOTER_FACTS)};
        const el = document.getElementById('macro-fact-ticker');
        let idx = 0;
        function showFact() {{
            el.style.opacity = 0;
            setTimeout(() => {{
                el.textContent = facts[idx];
                el.style.opacity = 1;
                idx = (idx + 1) % facts.length;
            }}, 300);
        }}
        showFact();
        setInterval(showFact, 5500);
    }})();
    </script>
    """,
    height=92,
)
