"""Shared UI components: SVG brand logo, photo hero banners, empty-state illustrations, and Blue-Green-Orange-White theme CSS."""

import base64
import html
from pathlib import Path
import streamlit as st

_FLASH_KEY = "_flash_toasts"
_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

_ICONS = {
    "success": "✅",
    "warning": "⚠️",
    "error": "❌",
    "info": "ℹ️",
}


@st.cache_data(show_spinner=False)
def get_hero_image_data_uri(mtime: float = 0.0) -> str | None:
    """Read `app/assets/hero_station.jpg` and return a base64 data URI (cache busted on file mtime)."""
    _ = mtime
    img_path = _ASSETS_DIR / "hero_station.jpg"
    if not img_path.exists():
        return None
    raw = img_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _hero_uri() -> str | None:
    img_path = _ASSETS_DIR / "hero_station.jpg"
    if not img_path.exists():
        return None
    return get_hero_image_data_uri(img_path.stat().st_mtime)


def get_brand_logo_html(*, dark_bg: bool = False) -> str:
    """Return a crisp single-line SVG emblem (Blue-Green badge + Orange bolt) + EV ChargeHub brand mark."""
    text_main = "#FFFFFF" if dark_bg else "#0F3D6E"
    text_accent = "#86EFAC" if dark_bg else "#16A34A"
    return (
        '<div class="ev-brand-wrap">'
        '<svg width="34" height="34" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<rect width="36" height="36" rx="10" fill="#0F4C81"/>'
        '<path d="M0 24C10 20 24 22 36 14V26C36 31.5228 31.5228 36 26 36H10C4.47715 36 0 31.5228 0 26V24Z" fill="#16A34A"/>'
        '<path d="M20.5 7L11 19.5H17.8L15.2 29L25 16.2H18.2L20.5 7Z" fill="#FB923C"/>'
        '<circle cx="28" cy="8.5" r="2.8" fill="#FFFFFF"/>'
        "</svg>"
        f'<span class="ev-brand-text" style="color:{text_main};">EV <span style="color:{text_accent};">ChargeHub</span></span>'
        "</div>"
    )


def flash_toast(message: str, *, kind: str = "success") -> None:
    """Queue a popup toast notification so it displays right after `st.rerun()`."""
    queue: list[tuple[str, str]] = st.session_state.setdefault(_FLASH_KEY, [])
    queue.append((kind, message))


def show_error_toast(message: str) -> None:
    """Display an immediate error banner and floating toast popup."""
    st.error(message)
    st.toast(message, icon="❌")


def render_flash_toasts() -> None:
    """Render any queued toast notifications from the previous action."""
    queue: list[tuple[str, str]] = st.session_state.pop(_FLASH_KEY, [])
    for kind, message in queue:
        st.toast(message, icon=_ICONS.get(kind, "✅"))


def render_hero_banner(
    title: str,
    subtitle: str,
    badge: str | None = None,
) -> None:
    """Render a crisp Blue -> Green -> Orange gradient hero banner."""
    badge_html = f'<div class="ev-hero-badge">{html.escape(badge)}</div>' if badge else ""
    bg_style = "background: linear-gradient(115deg, #0F4C81 0%, #15803D 55%, #EA580C 100%);"

    st.markdown(
        f'<div class="ev-hero" style="{bg_style}">'
        f"{badge_html}"
        f'<h1 class="ev-hero-title">{html.escape(title)}</h1>'
        f'<p class="ev-hero-sub">{html.escape(subtitle)}</p>'
        "</div>",
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, subtitle: str) -> None:
    """Render a clean minimalist illustrated empty-state card in Blue-Green-Orange-White tones."""
    html_block = (
        '<div class="ev-empty-card">'
        '<svg width="122" height="86" viewBox="0 0 140 100" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<ellipse cx="70" cy="86" rx="54" ry="8" fill="#E0F2FE"/>'
        '<rect x="98" y="25" width="21" height="55" rx="6" fill="#0F4C81"/>'
        '<rect x="102" y="31" width="13" height="13" rx="3" fill="#FFFFFF"/>'
        '<path d="M109.5 33.5L105.8 38H108.5L107.4 41.5L111.2 37H108.5L109.5 33.5Z" fill="#F97316"/>'
        '<path d="M98 54C90 54 88 64 82 64" stroke="#16A34A" stroke-width="2.6" stroke-linecap="round"/>'
        '<path d="M22 66L28 48C30 43 35 40 41 40H67C73 40 78 44 80 49L85 66H22Z" fill="#FFFFFF" stroke="#0F4C81" stroke-width="2.5" stroke-linejoin="round"/>'
        '<path d="M34 49H51V58H30L34 49Z" fill="#DBEAFE"/>'
        '<path d="M55 49H70L75 58H55V49Z" fill="#DBEAFE"/>'
        '<rect x="18" y="62" width="70" height="14" rx="6" fill="#FFFFFF" stroke="#0F4C81" stroke-width="2.5"/>'
        '<circle cx="35" cy="76" r="8" fill="#0F3D6E"/>'
        '<circle cx="35" cy="76" r="3.5" fill="#FB923C"/>'
        '<circle cx="71" cy="76" r="8" fill="#0F3D6E"/>'
        '<circle cx="71" cy="76" r="3.5" fill="#FB923C"/>'
        '<path d="M123 29C129 23 134 25 132 32C130 37 124 36 123 29Z" fill="#22C55E"/>'
        '<path d="M16 44C12 38 16 33 22 36C25 38 22 44 16 44Z" fill="#86EFAC"/>'
        "</svg>"
        f'<div class="ev-empty-title">{html.escape(title)}</div>'
        f'<div class="ev-empty-sub">{html.escape(subtitle)}</div>'
        "</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_battery_soc_bar(
    code: str,
    station_name: str,
    charge_kwh: float,
    capacity_kwh: float,
    status: str,
) -> None:
    """Render a visual Battery State-of-Charge (SoC) progress card with Green/Orange/Blue gradient fill."""
    pct = min(100.0, max(0.0, (charge_kwh / capacity_kwh * 100.0) if capacity_kwh > 0 else 0.0))
    if pct >= 55:
        bar_bg = "linear-gradient(90deg, #0284C7 0%, #16A34A 100%)"
    elif pct >= 25:
        bar_bg = "linear-gradient(90deg, #F97316 0%, #FBBF24 100%)"
    else:
        bar_bg = "linear-gradient(90deg, #DC2626 0%, #F97316 100%)"

    st.markdown(
        '<div class="ev-soc-card">'
        '<div class="ev-soc-top">'
        f'<div><span class="ev-soc-code">🔋 {html.escape(code)}</span> '
        f'<span class="ev-soc-station">· {html.escape(station_name)}</span></div>'
        f'<div class="ev-soc-meta"><strong>{pct:.1f}%</strong> ({charge_kwh:,.1f} / {capacity_kwh:,.1f} kWh) '
        f'<span class="ev-badge ev-badge-blue" style="margin-left:6px;">{html.escape(status.title())}</span></div>'
        "</div>"
        '<div class="ev-soc-track">'
        f'<div class="ev-soc-fill" style="width:{pct:.1f}%; background:{bar_bg};"></div>'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def apply_green_theme_css() -> None:
    """Apply harmonious Green-Orange-Blue-White palette with full-page EV charging photo backdrop."""
    photo_uri = _hero_uri()
    if photo_uri:
        app_bg_css = (
            f"background-image: linear-gradient(135deg, rgba(244, 248, 252, 0.84) 0%, "
            f"rgba(240, 250, 244, 0.78) 55%, rgba(255, 247, 237, 0.80) 100%), url('{photo_uri}');"
            "background-size: cover; background-position: center; background-attachment: fixed;"
        )
    else:
        app_bg_css = "background: linear-gradient(180deg, #F4F8FC 0%, #F7FBF8 55%, #FFFBF7 100%);"

    st.markdown(
        f"<style>.stApp {{ {app_bg_css} }}</style>",
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <style>
        /* Hide default Streamlit top header, toolbar & left sidebar so our custom top header is never covered */
        header[data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
        }

        /* Full-width layout so header items and tables never look cramped or cut off */
        .block-container {
            padding-top: 1rem !important;
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 100% !important;
        }

        /* Keep header buttons crisp on a single line without clipping */
        .ev-header-row button {
            white-space: nowrap !important;
            padding-left: 10px !important;
            padding-right: 10px !important;
            font-size: 0.86rem !important;
        }

        /* Custom SVG Brand mark */
        .ev-brand-wrap {
            display: inline-flex;
            align-items: center;
            gap: 9px;
            line-height: 2.3rem;
            white-space: nowrap;
        }
        .ev-brand-text {
            font-size: 1.22rem;
            font-weight: 800;
            letter-spacing: -0.02em;
        }

        /* Top-right wallet balance pill (Eco Green with subtle border) */
        .ev-wallet-pill {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
            background: linear-gradient(135deg, #ECFDF3 0%, #DCFCE7 100%);
            color: #14532D;
            border: 1.5px solid #86EFAC;
            border-radius: 999px;
            padding: 6px 14px;
            font-weight: 700;
            font-size: 0.88rem;
            white-space: nowrap;
            width: 100%;
            box-sizing: border-box;
            margin-top: 2px;
        }

        /* Subtle Blue -> Green -> Orange header divider */
        .ev-header-divider {
            border: none;
            height: 2px;
            background: linear-gradient(90deg, #2563EB 0%, #16A34A 55%, #F97316 100%);
            opacity: 0.35;
            margin: 0.5rem 0 1.15rem 0;
        }

        /* Hero banner (Blue -> Green -> Warm Orange gradient over panoramic photo) */
        .ev-hero {
            color: #FFFFFF;
            border-radius: 16px;
            padding: 28px 32px;
            margin-bottom: 18px;
            box-shadow: 0 10px 28px rgba(15, 61, 110, 0.16);
        }
        .ev-hero-badge {
            display: inline-block;
            background: rgba(249, 115, 22, 0.88);
            border: 1px solid rgba(255, 255, 255, 0.40);
            color: #FFFFFF;
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            padding: 3px 12px;
            border-radius: 999px;
            margin-bottom: 9px;
        }
        .ev-hero-title {
            margin: 0 !important;
            padding: 0 !important;
            font-size: 1.75rem !important;
            font-weight: 800 !important;
            color: #FFFFFF !important;
            line-height: 1.25 !important;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
        }
        .ev-hero-sub {
            margin: 6px 0 0 0 !important;
            font-size: 0.97rem !important;
            color: #F0F9FF !important;
        }

        /* Empty-state illustrated card (White + Soft Sky-Blue dashed border) */
        .ev-empty-card {
            background: #FFFFFF;
            border: 1.5px dashed #93C5FD;
            border-radius: 14px;
            padding: 28px 20px;
            text-align: center;
            margin: 8px 0 14px 0;
        }
        .ev-empty-title {
            font-size: 1.05rem;
            font-weight: 700;
            color: #0F3D6E;
            margin-top: 8px;
        }
        .ev-empty-sub {
            font-size: 0.9rem;
            color: #475569;
            margin-top: 4px;
        }

        /* Battery SoC visual progress bar card */
        .ev-soc-card {
            background: #FFFFFF;
            border: 1px solid #CBE0F5;
            border-radius: 12px;
            padding: 13px 16px;
            margin-bottom: 10px;
            box-shadow: 0 2px 8px rgba(15, 61, 110, 0.05);
        }
        .ev-soc-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
            flex-wrap: wrap;
            gap: 6px;
        }
        .ev-soc-code {
            font-weight: 700;
            color: #0F3D6E;
            font-size: 0.94rem;
        }
        .ev-soc-station {
            color: #475569;
            font-size: 0.86rem;
        }
        .ev-soc-meta {
            font-size: 0.86rem;
            color: #102A43;
        }
        .ev-soc-track {
            width: 100%;
            height: 11px;
            background: #E8F2FC;
            border-radius: 999px;
            overflow: hidden;
        }
        .ev-soc-fill {
            height: 100%;
            border-radius: 999px;
            transition: width 0.3s ease;
        }

        /* Elevated white search & filter cards with subtle blue-tint border */
        [data-testid="stForm"] {
            background-color: #FFFFFF;
            border: 1px solid #C8DFF3;
            border-radius: 14px;
            padding: 18px 20px;
            box-shadow: 0 6px 20px rgba(15, 61, 110, 0.06);
        }

        /* Metric cards: alternating Blue -> Green -> Orange -> Sky accents */
        [data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #D5E4F2;
            border-top: 3.5px solid #2563EB;
            border-radius: 12px;
            padding: 14px 18px;
            box-shadow: 0 4px 12px rgba(15, 61, 110, 0.05);
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] {
            border-top-color: #16A34A;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] {
            border-top-color: #F97316;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] {
            border-top-color: #0284C7;
        }
        [data-testid="stMetricLabel"] {
            color: #1E3A5F;
            font-weight: 600;
        }

        /* Clean rounded buttons & popovers */
        .stButton > button,
        .stFormSubmitButton > button,
        [data-testid="stPopover"] > button {
            border-radius: 10px !important;
            font-weight: 600 !important;
            transition: all 0.16s ease;
        }

        /* Primary buttons: vibrant Green-to-Blue / warm Orange hover */
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {
            background: linear-gradient(135deg, #16A34A 0%, #15803D 100%) !important;
            border-color: #15803D !important;
            color: #FFFFFF !important;
        }
        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover {
            background: linear-gradient(135deg, #F97316 0%, #EA580C 100%) !important;
            border-color: #EA580C !important;
            color: #FFFFFF !important;
        }

        /* Secondary buttons & dropdowns: clean White with crisp Blue border */
        .stButton > button[kind="secondary"],
        [data-testid="stPopover"] > button {
            background-color: #FFFFFF !important;
            border: 1px solid #BFD8F2 !important;
            color: #0F3D6E !important;
        }
        .stButton > button[kind="secondary"]:hover,
        [data-testid="stPopover"] > button:hover {
            background-color: #EFF6FF !important;
            border-color: #2563EB !important;
            color: #1D4ED8 !important;
        }

        /* Active tab: Blue-Orange accent */
        button[data-baseweb="tab"][aria-selected="true"] {
            color: #EA580C !important;
            font-weight: 700 !important;
        }
        div[data-baseweb="tab-highlight"] {
            background-color: #F97316 !important;
        }

        /* User-friendly styled tables: crisp Sky-Blue header + clear cell borders + subtle Mint/Blue hover */
        .ev-table-wrap {
            width: 100%;
            overflow-x: auto;
            max-height: 440px;
            overflow-y: auto;
            background: #FFFFFF;
            border: 1.5px solid #B8D4EE;
            border-radius: 12px;
            box-shadow: 0 4px 14px rgba(15, 61, 110, 0.06);
            margin-bottom: 0.75rem;
        }
        table.ev-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.89rem;
            color: #102A43;
        }
        table.ev-table thead th {
            position: sticky;
            top: 0;
            z-index: 2;
            background: linear-gradient(180deg, #E8F3FC 0%, #DCECF9 100%);
            color: #0F3D6E;
            font-weight: 700;
            text-align: left;
            padding: 11px 14px;
            border-bottom: 2px solid #93C0E8;
            border-right: 1px solid #C6DDF2;
            white-space: nowrap;
        }
        table.ev-table thead th:last-child {
            border-right: none;
        }
        table.ev-table tbody td {
            padding: 10px 14px;
            border-bottom: 1px solid #D4E4F2;
            border-right: 1px solid #E2EDF7;
            vertical-align: middle;
        }
        table.ev-table tbody td:last-child {
            border-right: none;
        }
        table.ev-table tbody tr:nth-child(even) {
            background-color: #F8FBFE;
        }
        table.ev-table tbody tr:hover {
            background-color: #FFF7ED;
        }
        table.ev-table tbody tr:last-child td {
            border-bottom: none;
        }
        .ev-badge {
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.02em;
        }
        .ev-badge-green  { background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; }
        .ev-badge-amber  { background: #FFEDD5; color: #9A3412; border: 1px solid #FDBA74; }
        .ev-badge-red    { background: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5; }
        .ev-badge-blue   { background: #DBEAFE; color: #1E40AF; border: 1px solid #93C5FD; }
        .ev-badge-gray   { background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }
        </style>
        """,
        unsafe_allow_html=True,
    )
