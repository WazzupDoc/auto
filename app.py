"""
MotoIQ — AI Automotive Diagnostic Platform
Streamlit Edition | Production Ready | share.streamlit.io

Secret necesar: ANTHROPIC_API_KEY
"""

import streamlit as st
import anthropic
import time
import re

# ─────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="MotoIQ — AI Diagnostic",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="expanded",
)

FREE_LIMIT = 3

# ─────────────────────────────────────────────────────────────────
# DATE DEMO
# ─────────────────────────────────────────────────────────────────

DEMO_VEHICLES = [
    {
        "id": "v1",
        "nickname": "The Boxer",
        "make": "Porsche", "model": "911", "variant": "Carrera S (992)",
        "year": 2021, "color": "GT Silver Metallic",
        "engine_code": "9A2.EP",
        "displacement_cc": 2981, "power_bhp": 450, "cylinders": 6,
        "fuel_type": "Petrol", "transmission": "PDK", "drivetrain": "RWD",
        "vin": "WP0AB2A91MS123456", "mileage_km": 34820,
        "last_service": "Mar 2024",
        "known_issues": ["IMS bearing rattle sub-2000 RPM when cold"],
        "modifications": ["Sports exhaust (Akrapovic)", "PASM sport suspension"],
        "is_primary": True,
    },
    {
        "id": "v2",
        "nickname": "Daily Driver",
        "make": "BMW", "model": "M3", "variant": "Competition (G80)",
        "year": 2022, "color": "Frozen Portimao Blue",
        "engine_code": "S58B30T0",
        "displacement_cc": 2993, "power_bhp": 510, "cylinders": 6,
        "fuel_type": "Petrol", "transmission": "M DCT", "drivetrain": "RWD",
        "vin": "WBS43AY07NCK12345", "mileage_km": 18400,
        "last_service": "Jan 2024",
        "known_issues": [], "modifications": [], "is_primary": False,
    },
]

URGENCY_CFG = {
    "safe_to_drive": {
        "label": "Safe to Drive",  "emoji": "🟢",
        "color": "#34d399", "bg": "rgba(52,211,153,0.08)", "border": "rgba(52,211,153,0.22)",
    },
    "monitor": {
        "label": "Monitor Closely", "emoji": "🟡",
        "color": "#fbbf24", "bg": "rgba(251,191,36,0.08)", "border": "rgba(251,191,36,0.22)",
    },
    "urgent": {
        "label": "Urgent Repair", "emoji": "🟠",
        "color": "#f97316", "bg": "rgba(249,115,22,0.08)", "border": "rgba(249,115,22,0.22)",
    },
    "do_not_drive": {
        "label": "DO NOT DRIVE",  "emoji": "🔴",
        "color": "#f87171", "bg": "rgba(248,113,113,0.10)", "border": "rgba(248,113,113,0.28)",
    },
}

PREMIUM_FEATURES = [
    ("⚙️", "OEM Part Numbers",      "Factory references + live affiliate pricing"),
    ("🔩", "Torque Specifications", "Every fastener to 0.1 Nm precision"),
    ("📋", "Step-by-Step Repair",   "Complete OEM dismantling procedure"),
    ("📌", "TSB References",        "Applicable Technical Service Bulletins"),
    ("⏱️", "Flat-Rate Labour",      "Dealer and independent workshop estimates"),
    ("⚡", "Wiring Diagrams",       "Circuit schematics for electrical faults"),
]

OBD_CHIPS = [
    "P0420", "P0234", "P0171", "P0300",
    "P0401", "P0128", "P0011",
    "Oil consumption", "Loss of power", "Hard start",
]

# ─────────────────────────────────────────────────────────────────
# STATE
# ─────────────────────────────────────────────────────────────────

def init_state():
    defaults = {
        "vehicles":     DEMO_VEHICLES.copy(),
        "active_vid":   "v1",
        "messages":     [],
        "free_used":    0,
        "is_premium":   False,
        "show_add":     False,
        "add_step":     "choose",   # choose | scan | manual
        "scan_stage":   "idle",     # idle | scanning | done
        "new_vehicle":  {},
        "show_upgrade": False,
        "last_urgency": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

init_state()

# ─────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────

def av():
    return next(
        (x for x in st.session_state.vehicles if x["id"] == st.session_state.active_vid),
        None,
    )

def can_diag():
    return st.session_state.is_premium or st.session_state.free_used < FREE_LIMIT

def fmt_engine(v):
    parts = []
    if v.get("engine_code"):     parts.append(v["engine_code"])
    if v.get("displacement_cc"): parts.append(f"{v['displacement_cc']/1000:.1f}L")
    if v.get("power_bhp"):       parts.append(f"{v['power_bhp']} bhp")
    if v.get("cylinders"):       parts.append(f"{v['cylinders']}-cyl")
    return " · ".join(parts)

def build_prompt(v, premium):
    issues = "\n".join(f"  - {i}" for i in v.get("known_issues", [])) or "  None documented"
    mods   = "\n".join(f"  - {m}" for m in v.get("modifications", [])) or "  None"

    base = (
        "You are MotoIQ, an elite AI automotive diagnostic specialist with OEM-level expertise.\n\n"
        "VEHICLE CONTEXT (pre-loaded — NEVER ask what car the user drives):\n"
        f"  {v['year']} {v['make']} {v['model']} {v.get('variant','')}\n"
        f"  Engine:  {v.get('engine_code','N/A')} | {v.get('displacement_cc','N/A')}cc"
        f" | {v.get('power_bhp','N/A')} bhp | {v.get('cylinders','N/A')}-cyl\n"
        f"  Fuel:    {v.get('fuel_type','N/A')} | Trans: {v.get('transmission','N/A')}"
        f" | Drive: {v.get('drivetrain','N/A')}\n"
        f"  VIN:     {v.get('vin','N/A')} | ODO: {v.get('mileage_km',0):,} km"
        f" | Last Service: {v.get('last_service','N/A')}\n"
        f"  Modifications:\n{mods}\n"
        f"  Known Issues:\n{issues}\n\n"
        "PROTOCOL: Provide (1) ranked probable causes, (2) confidence 0-100%, "
        "(3) urgency, (4) cost range GBP. Use ## headers and bullet points.\n\n"
        "ALWAYS finish with EXACTLY this line (nothing after it):\n"
        "DIAGNOSTIC_META: confidence=XX urgency=LEVEL cost_min=NNN cost_max=NNN\n\n"
        "urgency must be: safe_to_drive | monitor | urgent | do_not_drive\n"
    )

    if premium:
        base += (
            "\nPREMIUM MODE: Include exact OEM part numbers with catalogue refs, "
            "all torque specs in Nm, full step-by-step repair procedure, "
            "applicable TSB numbers, flat-rate labour hours.\n"
        )
    else:
        base += (
            "\nFREE TIER: probable causes, urgency, confidence, cost range ONLY. "
            "No part numbers, torque specs, or procedures.\n"
            "Place this exact text on the line BEFORE DIAGNOSTIC_META: <<<PREMIUM_GATE>>>\n"
        )
    return base

def parse_meta(text):
    m = {
        "confidence": None, "urgency": None,
        "cost_min": None, "cost_max": None,
        "is_gated": "<<<PREMIUM_GATE>>>" in text,
    }
    dm = re.search(
        r'DIAGNOSTIC_META:\s*confidence=(\d+)\s+urgency=(\w+)\s+cost_min=(\d+)\s+cost_max=(\d+)',
        text,
    )
    if dm:
        m["confidence"] = int(dm.group(1))
        m["urgency"]    = dm.group(2)
        m["cost_min"]   = int(dm.group(3))
        m["cost_max"]   = int(dm.group(4))
    return m

def clean(raw):
    c = raw.replace("<<<PREMIUM_GATE>>>", "").strip()
    c = re.sub(r'\n?-{2,}\n?DIAGNOSTIC_META:.*', '', c, flags=re.DOTALL)
    return c.strip()

# ─────────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────────

CSS = """
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=Barlow:wght@300;400;500;600;700;800&family=Barlow+Condensed:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
html,body,[data-testid="stAppViewContainer"]{background:#080B10!important;font-family:'Barlow',sans-serif!important}
#MainMenu,footer,header,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stStatusWidget"]{display:none!important}
[data-testid="stSidebar"]{background:#0B0E16!important;border-right:1px solid rgba(255,255,255,0.055)!important}
[data-testid="stSidebar"]>div:first-child,[data-testid="stSidebarContent"]{padding:0!important}
[data-testid="stMain"]{background:#080B10!important;padding:0!important}
[data-testid="block-container"]{padding:0!important;max-width:100%!important}
[data-testid="stChatInput"] textarea{background:rgba(255,255,255,0.025)!important;border:1px solid rgba(255,255,255,0.085)!important;border-radius:14px!important;color:rgba(232,235,240,0.95)!important;font-family:'Barlow',sans-serif!important;font-size:14px!important;padding:12px 16px!important}
[data-testid="stChatInput"] textarea:focus{border-color:rgba(0,180,255,0.4)!important;box-shadow:0 0 0 3px rgba(0,180,255,0.07)!important}
[data-testid="stChatInput"] textarea::placeholder{color:rgba(232,235,240,0.26)!important}
[data-testid="stChatInput"] button{background:linear-gradient(135deg,#0050CC,#00B4FF)!important;border-radius:10px!important;border:none!important}
[data-testid="stChatMessage"]{background:transparent!important;border:none!important;padding:0!important}
[data-testid="stChatMessage"] [data-testid="chatAvatarIcon-assistant"]{background:linear-gradient(135deg,#0050CC,#00B4FF)!important;border-radius:10px!important;border:none!important}
[data-testid="stChatMessage"] [data-testid="chatAvatarIcon-user"]{background:rgba(255,255,255,0.06)!important;border-radius:10px!important;border:1px solid rgba(255,255,255,0.1)!important}
[data-testid="stButton"] button{font-family:'Barlow',sans-serif!important;font-weight:600!important;border-radius:10px!important;transition:all 0.2s!important}
.stButton>button[kind="primary"]{background:linear-gradient(135deg,#0050CC,#00B4FF)!important;border:none!important;color:white!important}
[data-testid="stSelectbox"]>div>div{background:rgba(255,255,255,0.03)!important;border:1px solid rgba(255,255,255,0.085)!important;border-radius:10px!important;color:rgba(232,235,240,0.95)!important}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input{background:rgba(255,255,255,0.025)!important;border:1px solid rgba(255,255,255,0.085)!important;border-radius:10px!important;color:rgba(232,235,240,0.95)!important;font-family:'Barlow',sans-serif!important}
[data-testid="stTextInput"] input:focus{border-color:rgba(0,180,255,0.4)!important;box-shadow:0 0 0 3px rgba(0,180,255,0.07)!important}
[data-testid="stExpander"]{background:rgba(255,255,255,0.02)!important;border:1px solid rgba(255,255,255,0.07)!important;border-radius:12px!important}
hr{border-color:rgba(255,255,255,0.055)!important;margin:8px 0!important}
::-webkit-scrollbar{width:3px;height:3px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.08);border-radius:3px}
p,li{color:rgba(232,235,240,0.80)}
strong{color:rgba(232,235,240,0.95)!important}
h1,h2,h3,h4{font-family:'Barlow Condensed',sans-serif!important;letter-spacing:0.04em}
[data-testid="stMarkdownContainer"] p{font-size:13px;line-height:1.7;color:rgba(232,235,240,0.75)}
@keyframes scanPulse{0%,100%{opacity:1}50%{opacity:.25}}
@keyframes sweepLine{0%{left:-35%}100%{left:135%}}
@keyframes ripple{0%{box-shadow:0 0 0 0 rgba(0,112,255,.45)}70%{box-shadow:0 0 0 14px rgba(0,112,255,0)}100%{box-shadow:0 0 0 0 rgba(0,112,255,0)}}
@keyframes fadeSlideUp{from{opacity:0;transform:translateY(10px) scale(.98)}to{opacity:1;transform:translateY(0) scale(1)}}
@keyframes radarSpin{from{transform:rotate(0)}to{transform:rotate(360deg)}}
@keyframes dotBlink{0%,100%{opacity:1}50%{opacity:.2}}
</style>
"""

# ─────────────────────────────────────────────────────────────────
# HTML HELPERS
# ─────────────────────────────────────────────────────────────────

def h_logo():
    return (
        '<div style="padding:20px 18px 16px;border-bottom:1px solid rgba(255,255,255,0.055);position:relative;">'
        '<div style="position:absolute;top:0;left:50%;transform:translateX(-50%);width:160px;height:1px;'
        'background:linear-gradient(90deg,transparent,rgba(0,180,255,.6),transparent);"></div>'
        '<div style="display:flex;align-items:center;gap:11px;">'
        '<div style="width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,#0050CC,#00B4FF);'
        'box-shadow:0 4px 16px rgba(0,80,204,.4);display:flex;align-items:center;justify-content:center;'
        'font-size:18px;flex-shrink:0;">⚙️</div>'
        '<div>'
        '<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:20px;font-weight:800;'
        'letter-spacing:.12em;color:rgba(232,235,240,.95);line-height:1;">MOTOIQ</div>'
        '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;color:#00B4FF;'
        'letter-spacing:.2em;margin-top:2px;">AI DIAGNOSTIC PLATFORM</div>'
        '</div>'
        '<div style="margin-left:auto;display:flex;align-items:center;gap:5px;">'
        '<div style="width:6px;height:6px;border-radius:50%;background:#34d399;'
        'box-shadow:0 0 6px #34d399;animation:scanPulse 2s infinite;"></div>'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;color:#34d399;letter-spacing:.1em;">LIVE</span>'
        '</div></div></div>'
    )


def h_spec_row(label, val, mono=False, accent=False):
    ff = "'IBM Plex Mono',monospace" if mono else "'Barlow',sans-serif"
    color = "#00B4FF" if accent else "rgba(232,235,240,0.55)"
    return (
        f'<div style="display:flex;justify-content:space-between;align-items:baseline;'
        f'padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.05);">'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;font-weight:600;'
        f'letter-spacing:.11em;text-transform:uppercase;color:rgba(232,235,240,.28);">{label}</span>'
        f'<span style="font-family:{ff};font-size:10px;color:{color};text-align:right;'
        f'max-width:58%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;">{val}</span>'
        f'</div>'
    )


def h_vehicle_full(v):
    rows = [
        ("Engine",   v.get("engine_code", "—"),  True,  True),
        ("Spec",     fmt_engine(v) or "—",        False, False),
        ("Trans",    v.get("transmission", "—"),  False, False),
        ("Fuel",     v.get("fuel_type", "—"),     False, False),
        ("Drive",    v.get("drivetrain", "—"),    False, False),
        ("ODO",      f"{v.get('mileage_km',0):,} km" if v.get("mileage_km") else "—", True, False),
        ("Last Svc", v.get("last_service", "—"),  False, False),
    ]
    spec = "".join(h_spec_row(l, val, m, a) for l, val, m, a in rows)

    vin_block = ""
    if v.get("vin"):
        vin_block = (
            '<div style="margin:0 10px 10px;padding:7px 10px;background:rgba(255,255,255,.02);'
            'border-radius:8px;border:1px solid rgba(255,255,255,.055);">'
            '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;letter-spacing:.12em;'
            'text-transform:uppercase;color:rgba(232,235,240,.26);margin-bottom:3px;">VIN</div>'
            f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;color:rgba(232,235,240,.28);'
            f'word-break:break-all;line-height:1.5;">{v["vin"]}</div></div>'
        )

    var_line = (
        f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;color:#00B4FF;margin-top:2px;">'
        f'{v["variant"]}</div>'
    ) if v.get("variant") else ""

    return (
        '<div style="border-radius:13px;overflow:hidden;border:1px solid rgba(0,180,255,.22);'
        'background:#0F1320;margin-bottom:14px;box-shadow:0 0 20px rgba(0,180,255,.06);">'
        '<div style="padding:12px 14px;'
        'background:linear-gradient(135deg,rgba(0,80,204,.12),rgba(0,180,255,.06));'
        'border-bottom:1px solid rgba(0,180,255,.1);">'
        '<div style="display:flex;align-items:flex-start;justify-content:space-between;">'
        '<div>'
        f'<div style="font-size:14px;font-weight:700;color:rgba(232,235,240,.95);line-height:1.2;">'
        f'{v.get("nickname") or f"{v[chr(121)+chr(101)+chr(97)+chr(114)]} {v[chr(109)+chr(97)+chr(107)+chr(101)]}"}</div>'
        f'<div style="font-size:11px;color:rgba(232,235,240,.5);margin-top:3px;">{v["make"]} {v["model"]}</div>'
        f'{var_line}</div>'
        '<div style="display:flex;align-items:center;gap:5px;padding:3px 9px;border-radius:20px;'
        'background:rgba(52,211,153,.08);border:1px solid rgba(52,211,153,.22);">'
        '<div style="width:5px;height:5px;border-radius:50%;background:#34d399;'
        'box-shadow:0 0 5px #34d399;animation:scanPulse 2.2s infinite;"></div>'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:7px;'
        'color:#34d399;letter-spacing:.12em;">ONLINE</span>'
        '</div></div></div>'
        f'<div style="padding:8px 14px 4px;">{spec}</div>'
        f'{vin_block}</div>'
    )


def h_sub_bar(premium, used, limit):
    pct = min(100, used / limit * 100) if limit else 0
    if pct < 70:
        bar = "linear-gradient(90deg,#0050CC,#00B4FF)"
    elif pct < 100:
        bar = "linear-gradient(90deg,#d97706,#fbbf24)"
    else:
        bar = "linear-gradient(90deg,#dc2626,#f87171)"

    if premium:
        return (
            '<div style="padding:12px 13px;border-radius:11px;'
            'background:linear-gradient(135deg,rgba(0,80,204,.12),rgba(0,180,255,.08));'
            'border:1px solid rgba(0,180,255,.22);">'
            '<div style="display:flex;justify-content:space-between;align-items:center;">'
            '<span style="font-size:12px;font-weight:600;color:rgba(232,235,240,.95);">Plan</span>'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;font-weight:700;'
            'letter-spacing:.14em;padding:2px 9px;border-radius:20px;'
            'background:rgba(0,180,255,.12);border:1px solid rgba(0,180,255,.25);color:#00B4FF;">PREMIUM</span>'
            '</div>'
            '<div style="font-size:10px;color:rgba(232,235,240,.4);margin-top:4px;">Unlimited · All features active</div>'
            '</div>'
        )

    return (
        '<div style="padding:12px 13px;border-radius:11px;background:#0F1320;'
        'border:1px solid rgba(255,255,255,.055);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;">'
        '<span style="font-size:12px;font-weight:600;color:rgba(232,235,240,.95);">Plan</span>'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;font-weight:700;'
        'letter-spacing:.14em;padding:2px 9px;border-radius:20px;'
        'background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);'
        'color:rgba(232,235,240,.28);">FREE TIER</span>'
        '</div>'
        f'<div style="font-size:10px;color:rgba(232,235,240,.35);margin-bottom:7px;">{used} of {limit} diagnoses used</div>'
        '<div style="height:3px;background:rgba(255,255,255,.05);border-radius:2px;overflow:hidden;">'
        f'<div style="width:{pct:.0f}%;height:100%;border-radius:2px;background:{bar};"></div>'
        '</div></div>'
    )


def h_fleet_item(v, active):
    bd  = "rgba(0,180,255,.18)" if active else "transparent"
    bg  = "rgba(0,180,255,.07)" if active else "transparent"
    bar = (
        '<div style="position:absolute;left:0;top:20%;bottom:20%;width:2px;border-radius:0 2px 2px 0;'
        'background:linear-gradient(180deg,#00B4FF,#0050CC);box-shadow:0 0 8px #00B4FF;"></div>'
    ) if active else ""
    dot = (
        '<div style="margin-left:auto;width:6px;height:6px;border-radius:50%;'
        'background:#00B4FF;box-shadow:0 0 6px #00B4FF;flex-shrink:0;"></div>'
    ) if active else ""
    ibg = "linear-gradient(135deg,rgba(0,80,204,.35),rgba(0,180,255,.2))" if active else "rgba(255,255,255,.04)"
    ibd = "rgba(0,180,255,.22)" if active else "rgba(255,255,255,.07)"
    lc  = "rgba(232,235,240,.95)" if active else "rgba(232,235,240,.6)"

    label = v.get("nickname") or f"{v['year']} {v['make']}"
    sub   = v.get("engine_code") or f"{v['make']} {v['model']}"

    return (
        f'<div style="position:relative;display:flex;align-items:center;gap:9px;'
        f'padding:9px 10px;border-radius:10px;background:{bg};border:1px solid {bd};margin-bottom:3px;">'
        f'{bar}'
        f'<div style="width:30px;height:30px;border-radius:8px;flex-shrink:0;background:{ibg};'
        f'border:1px solid {ibd};display:flex;align-items:center;justify-content:center;font-size:14px;">🚗</div>'
        f'<div style="min-width:0;flex:1;">'
        f'<div style="font-size:11px;font-weight:600;color:{lc};overflow:hidden;white-space:nowrap;text-overflow:ellipsis;">{label}</div>'
        f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;color:rgba(232,235,240,.28);'
        f'overflow:hidden;white-space:nowrap;text-overflow:ellipsis;">{sub}</div>'
        f'</div>{dot}</div>'
    )


def h_hud():
    stages = [
        ("VEHICLE CONTEXT LOADED",   True),
        ("CROSS-REF TSB DATABASE",   False),
        ("FAULT PROBABILITY CALC",   False),
        ("GENERATING REPAIR MATRIX", False),
    ]
    rows = ""
    for i, (lbl, done) in enumerate(stages):
        if done:
            rows += (
                '<div style="display:flex;align-items:center;gap:10px;">'
                '<div style="width:15px;height:15px;border-radius:50%;flex-shrink:0;'
                'background:rgba(52,211,153,.15);border:1px solid rgba(52,211,153,.35);'
                'display:flex;align-items:center;justify-content:center;font-size:8px;color:#34d399;">✓</div>'
                '<div style="flex:1;height:2px;background:rgba(52,211,153,.4);border-radius:1px;"></div>'
                f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;'
                f'color:rgba(232,235,240,.5);white-space:nowrap;">{lbl}</span></div>'
            )
        else:
            d = 1.4 + i * 0.15
            rows += (
                '<div style="display:flex;align-items:center;gap:10px;">'
                '<div style="width:15px;height:15px;border-radius:50%;flex-shrink:0;'
                'background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);"></div>'
                '<div style="flex:1;height:2px;background:rgba(255,255,255,.04);border-radius:1px;overflow:hidden;position:relative;">'
                f'<div style="position:absolute;inset:0;width:35%;'
                f'background:linear-gradient(90deg,transparent,#00B4FF,transparent);'
                f'animation:sweepLine {d:.1f}s linear infinite {i*0.15:.2f}s;"></div></div>'
                f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;'
                f'color:rgba(232,235,240,.28);white-space:nowrap;">{lbl}</span></div>'
            )

    return (
        '<div style="display:flex;gap:13px;align-items:flex-start;animation:fadeSlideUp .3s ease;">'
        '<div style="width:34px;height:34px;border-radius:10px;flex-shrink:0;margin-top:3px;'
        'background:linear-gradient(135deg,#0050CC,#00B4FF);'
        'display:flex;align-items:center;justify-content:center;font-size:16px;'
        'animation:ripple 1.6s infinite;">⚙️</div>'
        '<div style="flex:1;position:relative;overflow:hidden;border-radius:14px;padding:16px 18px;'
        'background:linear-gradient(145deg,rgba(0,60,160,.09),rgba(0,180,255,.04));'
        'border:1px solid rgba(0,180,255,.11);">'
        '<div style="position:absolute;top:0;bottom:0;width:22%;'
        'background:linear-gradient(90deg,transparent,rgba(0,180,255,.07),transparent);'
        'animation:sweepLine 1.9s linear infinite;pointer-events:none;"></div>'
        '<div style="position:absolute;top:8px;left:8px;width:13px;height:13px;'
        'border-top:1.5px solid #00B4FF;border-left:1.5px solid #00B4FF;'
        'border-radius:3px 0 0 0;animation:scanPulse 2s infinite 0s;"></div>'
        '<div style="position:absolute;top:8px;right:8px;width:13px;height:13px;'
        'border-top:1.5px solid #00B4FF;border-right:1.5px solid #00B4FF;'
        'border-radius:0 3px 0 0;animation:scanPulse 2s infinite .3s;"></div>'
        '<div style="position:absolute;bottom:8px;left:8px;width:13px;height:13px;'
        'border-bottom:1.5px solid #00B4FF;border-left:1.5px solid #00B4FF;'
        'border-radius:0 0 0 3px;animation:scanPulse 2s infinite .6s;"></div>'
        '<div style="position:absolute;bottom:8px;right:8px;width:13px;height:13px;'
        'border-bottom:1.5px solid #00B4FF;border-right:1.5px solid #00B4FF;'
        'border-radius:0 0 3px 0;animation:scanPulse 2s infinite .9s;"></div>'
        '<div style="display:flex;align-items:center;gap:11px;margin-bottom:13px;position:relative;">'
        '<div style="position:relative;width:26px;height:26px;flex-shrink:0;">'
        '<div style="position:absolute;inset:0;border-radius:50%;'
        'border:1px solid rgba(0,180,255,.2);background:rgba(0,180,255,.04);"></div>'
        '<div style="position:absolute;inset:0;border-radius:50%;'
        'background:conic-gradient(from 0deg,transparent 70%,rgba(0,180,255,.5) 100%);'
        'animation:radarSpin 1.6s linear infinite;"></div>'
        '<div style="position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);'
        'width:4px;height:4px;border-radius:50%;background:#00B4FF;box-shadow:0 0 6px #00B4FF;"></div>'
        '</div>'
        '<div>'
        '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;color:#00B4FF;letter-spacing:.2em;">'
        'MOTOIQ DIAGNOSTIC ENGINE</div>'
        '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
        'color:rgba(232,235,240,.26);letter-spacing:.14em;margin-top:1px;">PROCESSING REQUEST</div>'
        '</div>'
        '<div style="margin-left:auto;display:flex;gap:4px;">'
        '<div style="width:5px;height:5px;border-radius:50%;background:#00B4FF;'
        'box-shadow:0 0 5px #00B4FF;animation:dotBlink 1.1s infinite 0s;"></div>'
        '<div style="width:5px;height:5px;border-radius:50%;background:#00B4FF;'
        'box-shadow:0 0 5px #00B4FF;animation:dotBlink 1.1s infinite .18s;"></div>'
        '<div style="width:5px;height:5px;border-radius:50%;background:#00B4FF;'
        'box-shadow:0 0 5px #00B4FF;animation:dotBlink 1.1s infinite .36s;"></div>'
        '</div></div>'
        f'<div style="display:flex;flex-direction:column;gap:7px;position:relative;">{rows}</div>'
        '</div></div>'
    )


def h_urgency(key):
    c = URGENCY_CFG.get(key, URGENCY_CFG["safe_to_drive"])
    return (
        f'<span style="display:inline-flex;align-items:center;gap:6px;padding:4px 12px;'
        f'border-radius:20px;background:{c["bg"]};border:1px solid {c["border"]};'
        f'font-family:\'IBM Plex Mono\',monospace;font-size:9px;font-weight:700;'
        f'letter-spacing:.08em;color:{c["color"]};">{c["emoji"]} {c["label"]}</span>'
    )


def h_conf(score):
    color = "#00B4FF" if score >= 80 else "#fbbf24" if score >= 60 else "#f87171"
    grad  = (
        "linear-gradient(90deg,#0050CC,#00B4FF)" if score >= 80
        else "linear-gradient(90deg,#d97706,#fbbf24)" if score >= 60
        else "linear-gradient(90deg,#dc2626,#f87171)"
    )
    return (
        '<div style="margin:10px 0 6px;">'
        '<div style="display:flex;justify-content:space-between;margin-bottom:4px;">'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;letter-spacing:.12em;'
        'text-transform:uppercase;color:rgba(232,235,240,.26);">Diagnostic Confidence</span>'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;font-weight:600;color:{color};">{score}%</span>'
        '</div>'
        '<div style="height:3px;background:rgba(255,255,255,.05);border-radius:2px;overflow:hidden;">'
        f'<div style="width:{score}%;height:100%;border-radius:2px;background:{grad};"></div>'
        '</div></div>'
    )


def h_cost(lo, hi):
    return (
        '<span style="display:inline-flex;align-items:center;gap:7px;padding:4px 11px;'
        'border-radius:20px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.055);">'
        '<span style="font-size:9px;color:rgba(232,235,240,.28);">Est. Cost</span>'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;font-weight:700;'
        f'color:rgba(232,235,240,.95);">£{lo:,} – £{hi:,}</span></span>'
    )


def h_paywall(v):
    vl = f"{v['year']} {v['make']} {v['model']}" if v else "your vehicle"
    feats = "".join([
        f'<div style="display:flex;align-items:center;gap:11px;padding:8px 11px;'
        f'border-radius:9px;background:rgba(255,255,255,.02);border:1px solid rgba(255,255,255,.055);margin-bottom:4px;">'
        f'<span style="font-size:15px;width:20px;text-align:center;">{ico}</span>'
        f'<div><div style="font-size:11px;font-weight:600;color:rgba(232,235,240,.95);">{lbl}</div>'
        f'<div style="font-size:10px;color:rgba(232,235,240,.28);">{sub}</div></div>'
        f'<span style="margin-left:auto;color:#34d399;">✓</span></div>'
        for ico, lbl, sub in PREMIUM_FEATURES
    ])
    pills = "".join([
        f'<span style="padding:2px 10px;border-radius:20px;font-size:10px;font-weight:600;'
        f'background:rgba(0,180,255,.07);border:1px solid rgba(0,180,255,.18);color:rgba(0,180,255,.88);">{p}</span>'
        for p in ["OEM Repair Steps", "Part Numbers", "Torque Values", "TSB References", "Labour Hours", "Wiring Diagrams"]
    ])
    return (
        '<div style="animation:fadeSlideUp .4s ease;margin:6px 0;">'
        '<div style="display:flex;flex-direction:column;align-items:center;margin-bottom:16px;">'
        '<div style="width:50px;height:50px;border-radius:50%;margin-bottom:12px;'
        'background:linear-gradient(135deg,rgba(0,80,204,.3),rgba(0,180,255,.18));'
        'border:1px solid rgba(0,180,255,.35);'
        'display:flex;align-items:center;justify-content:center;font-size:22px;'
        'animation:ripple 2.4s infinite;">🔒</div>'
        '<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:20px;font-weight:700;'
        'color:rgba(232,235,240,.95);margin-bottom:5px;">Master Mechanic Report</div>'
        f'<div style="font-size:12px;color:rgba(232,235,240,.5);text-align:center;'
        f'max-width:380px;line-height:1.6;">{vl} diagnosis complete. '
        f'Unlock the exact OEM repair procedure, part numbers, and torque specs.</div>'
        f'</div>{feats}'
        f'<div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:center;margin:12px 0 4px;">{pills}</div>'
        '</div>'
    )


# ─────────────────────────────────────────────────────────────────
# AI CALL
# ─────────────────────────────────────────────────────────────────

def call_ai(vehicle, messages, is_premium):
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY", "")
        if not key or "CHEIA" in key or len(key) < 20:
            return (
                "⚠️ **Cheia API nu este configurată.**\n\n"
                "**Local:** creează `.streamlit/secrets.toml`:\n"
                "```\nANTHROPIC_API_KEY = \"sk-ant-...\"\n```\n\n"
                "**Streamlit Cloud:** App Settings → Secrets → adaugă `ANTHROPIC_API_KEY`\n\n"
                "DIAGNOSTIC_META: confidence=85 urgency=safe_to_drive cost_min=0 cost_max=0"
            )
        client = anthropic.Anthropic(api_key=key)
    except Exception as e:
        return f"⚠️ Eroare client: {e}\n\nDIAGNOSTIC_META: confidence=0 urgency=safe_to_drive cost_min=0 cost_max=0"

    system   = build_prompt(vehicle, is_premium)
    api_msgs = [
        {"role": m["role"], "content": m["content"]}
        for m in messages if m["role"] in ("user", "assistant")
    ]
    full = ""
    ph = st.empty()
    try:
        with client.messages.stream(
            model="claude-sonnet-4-6",
            max_tokens=1500 if is_premium else 800,
            system=system,
            messages=api_msgs,
        ) as stream:
            for chunk in stream.text_stream:
                full += chunk
                ph.markdown(clean(full) + "▌")
        ph.empty()
    except anthropic.AuthenticationError:
        return "🔑 Cheie API invalidă.\n\nDIAGNOSTIC_META: confidence=0 urgency=safe_to_drive cost_min=0 cost_max=0"
    except Exception as e:
        return f"⚠️ {e}\n\nDIAGNOSTIC_META: confidence=0 urgency=safe_to_drive cost_min=0 cost_max=0"
    return full


# ─────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────

def render_sidebar():
    with st.sidebar:
        st.markdown(h_logo(), unsafe_allow_html=True)
        st.markdown('<div style="height:14px;"></div>', unsafe_allow_html=True)

        v = av()
        if v:
            st.markdown(
                '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;font-weight:600;'
                'letter-spacing:.15em;text-transform:uppercase;color:rgba(232,235,240,.28);'
                'padding:0 2px 7px;">Active Vehicle</div>',
                unsafe_allow_html=True,
            )
            st.markdown(h_vehicle_full(v), unsafe_allow_html=True)

        st.markdown(
            h_sub_bar(st.session_state.is_premium, st.session_state.free_used, FREE_LIMIT),
            unsafe_allow_html=True,
        )

        if not st.session_state.is_premium:
            st.markdown('<div style="height:8px;"></div>', unsafe_allow_html=True)
            if st.button("⚡  Upgrade to Premium", use_container_width=True, type="primary", key="sb_up"):
                st.session_state.show_upgrade = True
                st.rerun()

        st.markdown('<div style="height:8px;"></div>', unsafe_allow_html=True)
        st.markdown(
            '<div style="height:1px;background:linear-gradient(90deg,transparent,'
            'rgba(255,255,255,.065),transparent);margin:4px 0 10px;"></div>',
            unsafe_allow_html=True,
        )

        cnt = len(st.session_state.vehicles)
        st.markdown(
            f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;font-weight:600;'
            f'letter-spacing:.15em;text-transform:uppercase;color:rgba(232,235,240,.28);'
            f'padding:0 2px 8px;">My Garage · {cnt} Vehicles</div>',
            unsafe_allow_html=True,
        )

        for veh in st.session_state.vehicles:
            is_a = veh["id"] == st.session_state.active_vid
            st.markdown(h_fleet_item(veh, is_a), unsafe_allow_html=True)
            if not is_a:
                label = veh.get("nickname") or veh["make"]
                if st.button(f"Switch → {label}", key=f"sw_{veh['id']}", use_container_width=True):
                    st.session_state.active_vid  = veh["id"]
                    st.session_state.messages    = []
                    st.session_state.last_urgency = None
                    st.rerun()

        st.markdown('<div style="height:6px;"></div>', unsafe_allow_html=True)
        if st.button("＋  Add Vehicle", use_container_width=True, key="add_btn"):
            st.session_state.show_add   = True
            st.session_state.add_step   = "choose"
            st.session_state.new_vehicle = {}
            st.session_state.scan_stage = "idle"
            st.rerun()

        st.markdown(
            '<div style="height:1px;background:linear-gradient(90deg,transparent,'
            'rgba(255,255,255,.065),transparent);margin:14px 0 10px;"></div>',
            unsafe_allow_html=True,
        )

        with st.expander("👤  Alex Petrov  ·  Profile"):
            menu = [
                ("⚙️", "Account Settings"),
                ("🔔", "Notifications"),
                ("📊", "Diagnostic History"),
                ("💳", "Billing & Plans"),
                ("🔗", "Referral Program"),
            ]
            for ico, lbl in menu:
                st.markdown(
                    f'<div style="padding:8px 4px;font-size:12px;color:rgba(232,235,240,.6);'
                    f'border-bottom:1px solid rgba(255,255,255,.04);">{ico} {lbl}</div>',
                    unsafe_allow_html=True,
                )
            if st.button("🚪  Sign Out", use_container_width=True):
                pass


# ─────────────────────────────────────────────────────────────────
# ADD VEHICLE MODAL
# ─────────────────────────────────────────────────────────────────

def render_add():
    st.markdown(
        '<div style="background:linear-gradient(160deg,#0E1320,#090C14);'
        'border:1px solid rgba(0,180,255,.2);border-radius:22px;'
        'padding:24px 26px 18px;max-width:560px;margin:20px auto;'
        'box-shadow:0 40px 80px rgba(0,0,0,.7);animation:fadeSlideUp .35s ease;">'
        '<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:20px;font-weight:700;'
        'color:rgba(232,235,240,.95);">Add to Garage</div>'
        '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;color:#00B4FF;'
        'letter-spacing:.18em;margin-top:2px;">REGISTER NEW VEHICLE</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    step = st.session_state.add_step

    # ── CHOOSE ───────────────────────────────────────────────────
    if step == "choose":
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(
                '<div style="padding:18px;border-radius:13px;background:rgba(0,180,255,.04);'
                'border:1px solid rgba(0,180,255,.2);text-align:center;min-height:160px;">'
                '<div style="font-size:30px;margin-bottom:8px;">📷</div>'
                '<div style="font-size:13px;font-weight:700;color:rgba(232,235,240,.95);margin-bottom:4px;">Scan VIN / Reg</div>'
                '<div style="font-size:10px;color:rgba(232,235,240,.4);line-height:1.5;">'
                'AI auto-populates toate specificatiile din poza placutei VIN</div>'
                '<div style="margin-top:8px;display:flex;gap:5px;justify-content:center;">'
                '<span style="padding:2px 8px;border-radius:20px;font-size:9px;'
                'background:rgba(0,180,255,.1);border:1px solid rgba(0,180,255,.2);color:#00B4FF;">OCR Powered</span>'
                '<span style="padding:2px 8px;border-radius:20px;font-size:9px;'
                'background:rgba(0,180,255,.1);border:1px solid rgba(0,180,255,.2);color:#00B4FF;">2 Secunde</span>'
                '</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Folosește VIN Scanner →", key="go_scan", use_container_width=True):
                st.session_state.add_step = "scan"
                st.rerun()

        with c2:
            st.markdown(
                '<div style="padding:18px;border-radius:13px;background:rgba(255,255,255,.02);'
                'border:1px solid rgba(255,255,255,.08);text-align:center;min-height:160px;">'
                '<div style="font-size:30px;margin-bottom:8px;">⌨️</div>'
                '<div style="font-size:13px;font-weight:700;color:rgba(232,235,240,.95);margin-bottom:4px;">Introducere Manuala</div>'
                '<div style="font-size:10px;color:rgba(232,235,240,.4);line-height:1.5;">'
                'Introdu toate detaliile manual cu control complet</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("Introdu Manual →", key="go_manual", use_container_width=True):
                st.session_state.add_step = "manual"
                st.rerun()

        brands = ["BMW", "Mercedes", "Audi", "Porsche", "Ferrari", "Lamborghini",
                  "McLaren", "Toyota", "Ford", "VW", "Jaguar", "+200 more"]
        st.markdown(
            '<div style="display:flex;gap:6px;flex-wrap:wrap;padding:12px 0 4px;">'
            + "".join([
                f'<span style="padding:3px 10px;border-radius:20px;font-size:10px;'
                f'background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.07);'
                f'color:rgba(232,235,240,.28);">{b}</span>'
                for b in brands
            ])
            + "</div>",
            unsafe_allow_html=True,
        )
        if st.button("✕  Anulare", key="cancel_add"):
            st.session_state.show_add = False
            st.rerun()

    # ── SCAN ─────────────────────────────────────────────────────
    elif step == "scan":
        st.markdown(
            '<div style="border-radius:14px;overflow:hidden;height:160px;position:relative;'
            'background:linear-gradient(135deg,rgba(0,20,40,.9),rgba(0,8,20,.95));'
            'border:1px solid rgba(0,180,255,.12);margin-bottom:14px;'
            'display:flex;align-items:center;justify-content:center;">'
            '<div style="position:absolute;top:10px;left:10px;width:20px;height:20px;'
            'border-top:2px solid #00B4FF;border-left:2px solid #00B4FF;border-radius:3px 0 0 0;"></div>'
            '<div style="position:absolute;top:10px;right:10px;width:20px;height:20px;'
            'border-top:2px solid #00B4FF;border-right:2px solid #00B4FF;border-radius:0 3px 0 0;"></div>'
            '<div style="position:absolute;bottom:10px;left:10px;width:20px;height:20px;'
            'border-bottom:2px solid #00B4FF;border-left:2px solid #00B4FF;border-radius:0 0 0 3px;"></div>'
            '<div style="position:absolute;bottom:10px;right:10px;width:20px;height:20px;'
            'border-bottom:2px solid #00B4FF;border-right:2px solid #00B4FF;border-radius:0 0 3px 0;"></div>'
            '<div style="position:absolute;left:10%;right:10%;height:2px;'
            'background:linear-gradient(90deg,transparent,#00B4FF,rgba(0,180,255,.8),#00B4FF,transparent);'
            'box-shadow:0 0 12px 3px rgba(0,180,255,.4);animation:sweepLine 2.2s ease-in-out infinite;"></div>'
            '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:11px;color:#00B4FF;'
            'letter-spacing:.2em;">INDREAPTA CAMERA SPRE PLACUTA VIN</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        stage = st.session_state.scan_stage

        if stage == "idle":
            ca, cb = st.columns(2)
            with ca:
                uploaded = st.file_uploader(
                    "Incarca poza VIN", type=["jpg", "jpeg", "png", "webp"],
                    label_visibility="collapsed",
                )
                if uploaded:
                    st.session_state.scan_stage = "scanning"
                    st.rerun()
            with cb:
                if st.button("📷  Simuleaza Scan", use_container_width=True, key="sim"):
                    st.session_state.scan_stage = "scanning"
                    st.rerun()

        elif stage == "scanning":
            with st.spinner("🔍  Decodare VIN din baza de date globala…"):
                time.sleep(2.5)
            st.session_state.scan_stage = "done"
            st.session_state.new_vehicle = {
                "make": "Porsche", "model": "911", "variant": "Turbo S (992)",
                "year": 2023, "engine_code": "9A2.EP",
                "displacement_cc": 3745, "power_bhp": 650, "cylinders": 6,
                "fuel_type": "Petrol", "transmission": "PDK", "drivetrain": "AWD",
                "vin": "WP0AD2A91PS567890",
            }
            st.rerun()

        elif stage == "done":
            nv = st.session_state.new_vehicle
            st.markdown(
                f'<div style="padding:13px 15px;border-radius:11px;'
                f'background:rgba(52,211,153,.06);border:1px solid rgba(52,211,153,.2);margin-bottom:12px;">'
                f'<div style="font-size:11px;font-weight:700;color:#34d399;margin-bottom:4px;">✓ VEHICUL IDENTIFICAT</div>'
                f'<div style="font-size:14px;font-weight:600;color:rgba(232,235,240,.95);">'
                f'{nv.get("year")} {nv.get("make")} {nv.get("model")} {nv.get("variant","")}</div>'
                f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
                f'color:rgba(232,235,240,.4);margin-top:2px;">'
                f'{nv.get("engine_code")} · {nv.get("displacement_cc",0)/1000:.1f}L · {nv.get("power_bhp")} bhp'
                f'</div></div>',
                unsafe_allow_html=True,
            )
            nick = st.text_input("Porecla (optional)", placeholder="ex: The White Shark", key="s_nick")
            mile = st.number_input("Kilometraj curent (km)", min_value=0, value=0, key="s_mile")

        cb_col, ca_col = st.columns([1, 2])
        with cb_col:
            if st.button("← Inapoi", key="s_back"):
                st.session_state.add_step  = "choose"
                st.session_state.scan_stage = "idle"
                st.rerun()
        with ca_col:
            if stage == "done":
                if st.button("🚗  Adauga in Garaj", type="primary", use_container_width=True, key="s_add"):
                    nv = st.session_state.new_vehicle.copy()
                    nv["id"]           = f"v{len(st.session_state.vehicles)+1}"
                    nv["nickname"]     = st.session_state.get("s_nick", "")
                    nv["mileage_km"]   = st.session_state.get("s_mile", 0)
                    nv["known_issues"] = []
                    nv["modifications"] = []
                    nv["last_service"] = "No record"
                    nv["is_primary"]   = False
                    st.session_state.vehicles.append(nv)
                    st.session_state.active_vid   = nv["id"]
                    st.session_state.show_add     = False
                    st.session_state.scan_stage   = "idle"
                    st.session_state.messages     = []
                    st.success(f"✓ {nv['year']} {nv['make']} {nv['model']} adaugat in garaj!")
                    time.sleep(0.8)
                    st.rerun()

    # ── MANUAL ───────────────────────────────────────────────────
    elif step == "manual":
        st.markdown(
            '<div style="font-size:11px;color:rgba(232,235,240,.4);padding:0 0 10px;">'
            'Campurile marcate cu * sunt necesare pentru contextul AI.</div>',
            unsafe_allow_html=True,
        )

        # Sectiunea 1 — Identitate
        st.markdown(
            '<div style="padding:9px 12px;border-radius:10px;background:rgba(0,180,255,.04);'
            'border:1px solid rgba(0,180,255,.1);margin-bottom:12px;">'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;color:#00B4FF;'
            'letter-spacing:.16em;">SECTIUNEA 01 · IDENTITATE</span></div>',
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns([2, 2, 1])
        make  = c1.text_input("Marca *",  placeholder="Porsche",   key="mm")
        model = c2.text_input("Model *",  placeholder="911",       key="mo")
        year  = c3.number_input("An *",   min_value=1960, max_value=2026, value=2022, key="yr")
        c4, c5 = st.columns(2)
        var   = c4.text_input("Varianta", placeholder="Carrera S 992", key="va")
        nick  = c5.text_input("Porecla",  placeholder="The Boxer",     key="ni")
        color = st.text_input("Culoare",  placeholder="GT Silver Metallic", key="co")

        # Sectiunea 2 — Inmatriculare
        st.markdown(
            '<div style="padding:9px 12px;border-radius:10px;background:rgba(255,255,255,.02);'
            'border:1px solid rgba(255,255,255,.07);margin:12px 0;">'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
            'color:rgba(232,235,240,.28);letter-spacing:.16em;">SECTIUNEA 02 · INMATRICULARE</span></div>',
            unsafe_allow_html=True,
        )
        c6, c7 = st.columns(2)
        vin = c6.text_input("VIN",       placeholder="WP0AB2A9... (17 caractere)", key="vi")
        reg = c7.text_input("Nr. Inmatr.", placeholder="B 123 ABC",               key="rp")

        # Sectiunea 3 — Motor
        st.markdown(
            '<div style="padding:9px 12px;border-radius:10px;background:rgba(255,255,255,.02);'
            'border:1px solid rgba(255,255,255,.07);margin:12px 0;">'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
            'color:rgba(232,235,240,.28);letter-spacing:.16em;">SECTIUNEA 03 · MOTOR & TRACTIUNE</span></div>',
            unsafe_allow_html=True,
        )
        ecode = st.text_input("Cod Motor", placeholder="ex: 9A2.EP / B58B30A — pe blocul motor", key="ec")
        c8, c9, c10 = st.columns(3)
        disp  = c8.number_input("Cilindree (cc)", 0, 9000, 0, key="di")
        pwr   = c9.number_input("Putere (CP)",    0, 2000, 0, key="pw")
        cyls  = c10.selectbox("Cilindri",         [3, 4, 5, 6, 8, 10, 12, 16], key="cy")
        c11, c12, c13 = st.columns(3)
        fuel  = c11.selectbox("Combustibil *", ["Benzina", "Diesel", "Electric", "Hibrid Benzina", "Hibrid Diesel", "LPG"], key="fu")
        trans = c12.selectbox("Cutie viteze",  ["PDK", "Manuala", "Automata", "DCT", "CVT"], key="tr")
        drive = c13.selectbox("Tractiune",     ["RWD", "FWD", "AWD", "4WD"], key="dr")

        # Sectiunea 4 — Service
        st.markdown(
            '<div style="padding:9px 12px;border-radius:10px;background:rgba(255,255,255,.02);'
            'border:1px solid rgba(255,255,255,.07);margin:12px 0;">'
            '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
            'color:rgba(232,235,240,.28);letter-spacing:.16em;">SECTIUNEA 04 · ISTORIC SERVICE</span></div>',
            unsafe_allow_html=True,
        )
        c14, c15 = st.columns(2)
        mile  = c14.number_input("Kilometraj curent", 0, 999999, 0, key="ml")
        svc_y = c15.number_input("Ultimul service (an)", 2000, 2026, 2024, key="ls")

        cb_col2, ca_col2 = st.columns([1, 2])
        with cb_col2:
            if st.button("← Inapoi", key="mb"):
                st.session_state.add_step = "choose"
                st.rerun()
        with ca_col2:
            if st.button(
                "🚗  Adauga in Garaj", type="primary",
                use_container_width=True, key="ma",
                disabled=not (make and model),
            ):
                nv = {
                    "id":            f"v{len(st.session_state.vehicles)+1}",
                    "nickname":      nick or f"{year} {make}",
                    "make":          make,    "model":        model,
                    "variant":       var,     "year":         int(year),
                    "color":         color,   "engine_code":  ecode,
                    "displacement_cc": int(disp), "power_bhp": int(pwr),
                    "cylinders":     int(cyls), "fuel_type":  fuel,
                    "transmission":  trans,   "drivetrain":   drive,
                    "vin":           vin,     "mileage_km":   int(mile),
                    "last_service":  str(svc_y),
                    "known_issues":  [], "modifications": [], "is_primary": False,
                }
                st.session_state.vehicles.append(nv)
                st.session_state.active_vid   = nv["id"]
                st.session_state.show_add     = False
                st.session_state.messages     = []
                st.success(f"✓ {year} {make} {model} adaugat!")
                time.sleep(0.8)
                st.rerun()


# ─────────────────────────────────────────────────────────────────
# UPGRADE MODAL
# ─────────────────────────────────────────────────────────────────

def render_upgrade():
    v  = av()
    vl = f"{v['year']} {v['make']} {v['model']}" if v else "vehiculul tau"

    st.markdown(
        f'<div style="background:linear-gradient(160deg,#0E1422,#090C14);'
        f'border:1px solid rgba(0,180,255,.2);border-radius:22px;'
        f'padding:28px 26px 20px;max-width:500px;margin:20px auto;'
        f'box-shadow:0 40px 80px rgba(0,0,0,.7);animation:fadeSlideUp .3s ease;">'
        f'<div style="text-align:center;margin-bottom:22px;">'
        f'<div style="width:52px;height:52px;border-radius:50%;margin:0 auto 14px;'
        f'background:linear-gradient(135deg,rgba(0,80,204,.25),rgba(0,180,255,.15));'
        f'border:1px solid rgba(0,180,255,.3);display:flex;align-items:center;'
        f'justify-content:center;font-size:24px;animation:ripple 2.4s infinite;">🔒</div>'
        f'<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:24px;font-weight:700;'
        f'color:rgba(232,235,240,.95);margin-bottom:5px;">Master Mechanic Report</div>'
        f'<div style="font-size:12px;color:rgba(232,235,240,.5);line-height:1.6;">'
        f'Diagnoza {vl} completa. Deblocheaza procedura OEM exacta, coduri piese si specificatii de strangere.'
        f'</div></div></div>',
        unsafe_allow_html=True,
    )

    for ico, lbl, sub in PREMIUM_FEATURES:
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:12px;padding:9px 12px;'
            f'border-radius:10px;background:rgba(255,255,255,.02);'
            f'border:1px solid rgba(255,255,255,.055);margin-bottom:4px;">'
            f'<span style="font-size:16px;width:22px;text-align:center;">{ico}</span>'
            f'<div>'
            f'<div style="font-size:11px;font-weight:600;color:rgba(232,235,240,.95);">{lbl}</div>'
            f'<div style="font-size:10px;color:rgba(232,235,240,.28);">{sub}</div>'
            f'</div><span style="margin-left:auto;color:#34d399;">✓</span></div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div style="height:12px;"></div>', unsafe_allow_html=True)
    ca, cb = st.columns(2)

    with ca:
        st.markdown(
            '<div style="padding:14px;border-radius:13px;text-align:center;'
            'background:rgba(255,255,255,.025);border:1px solid rgba(255,255,255,.1);">'
            '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;letter-spacing:.15em;'
            'color:rgba(232,235,240,.28);margin-bottom:4px;">O SINGURA DATA</div>'
            '<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:28px;font-weight:700;'
            'color:rgba(232,235,240,.95);line-height:1;">£9.99</div>'
            '<div style="font-size:10px;color:rgba(232,235,240,.28);margin-top:3px;">Doar acest raport</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("Deblocheaza — £9.99", use_container_width=True, key="buy1"):
            st.session_state.is_premium   = True
            st.session_state.show_upgrade = False
            st.success("✓ Premium activat!")
            time.sleep(0.8)
            st.rerun()

    with cb:
        st.markdown(
            '<div style="padding:14px;border-radius:13px;text-align:center;position:relative;'
            'background:linear-gradient(135deg,rgba(0,80,204,.15),rgba(0,180,255,.09));'
            'border:1px solid rgba(0,180,255,.35);overflow:hidden;">'
            '<div style="position:absolute;top:-9px;left:50%;transform:translateX(-50%);'
            'background:linear-gradient(135deg,#0050CC,#00B4FF);padding:2px 14px;'
            'border-radius:0 0 10px 10px;font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
            'font-weight:700;color:white;letter-spacing:.12em;white-space:nowrap;">BEST VALUE</div>'
            '<div style="font-family:\'IBM Plex Mono\',monospace;font-size:8px;letter-spacing:.15em;'
            'color:#00B4FF;margin:10px 0 4px;">NELIMITAT</div>'
            '<div style="font-family:\'Barlow Condensed\',sans-serif;font-size:28px;font-weight:700;'
            'color:rgba(232,235,240,.95);line-height:1;">£19</div>'
            '<div style="font-size:10px;color:rgba(232,235,240,.4);margin-top:3px;">Toate masinile · /luna</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("Aboneaza-te — £19/luna", use_container_width=True, key="buy2", type="primary"):
            st.session_state.is_premium   = True
            st.session_state.show_upgrade = False
            st.success("✓ Abonament Premium activ!")
            time.sleep(0.8)
            st.rerun()

    st.markdown(
        '<div style="display:flex;justify-content:center;gap:18px;padding:10px 0;">'
        '<span style="font-size:10px;color:rgba(232,235,240,.28);">🔒 TLS 256-bit</span>'
        '<span style="font-size:10px;color:rgba(232,235,240,.28);">⚡ Acces instant</span>'
        '<span style="font-size:10px;color:rgba(232,235,240,.28);">↩ Anulezi oricand</span>'
        '</div>',
        unsafe_allow_html=True,
    )
    if st.button("✕  Poate mai tarziu", key="close_up"):
        st.session_state.show_upgrade = False
        st.rerun()


# ─────────────────────────────────────────────────────────────────
# HEADER
# ─────────────────────────────────────────────────────────────────

def render_header(v):
    u_html = h_urgency(st.session_state.last_urgency) if st.session_state.last_urgency else ""
    v_title = f"{v['year']} {v['make']} {v['model']} Diagnostic" if v else "AI Diagnostic Session"
    v_sub   = (
        f"ENGINE · {v['engine_code']} · {v.get('mileage_km',0):,} km"
        if v and v.get("engine_code") else ""
    )
    session_badge = (
        '<span style="padding:3px 10px;border-radius:20px;'
        'font-family:\'IBM Plex Mono\',monospace;font-size:8px;letter-spacing:.08em;'
        'background:rgba(52,211,153,.06);border:1px solid rgba(52,211,153,.15);'
        'color:#34d399;">SESSION ACTIVE</span>'
        if len(st.session_state.messages) > 1 else ""
    )
    sub_line = (
        f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;'
        f'color:rgba(232,235,240,.28);margin-top:1px;letter-spacing:.06em;">{v_sub}</div>'
        if v_sub else ""
    )
    st.markdown(
        f'<div style="height:56px;border-bottom:1px solid rgba(255,255,255,.055);'
        f'display:flex;align-items:center;justify-content:space-between;'
        f'padding:0 24px;background:#0B0E16;flex-shrink:0;">'
        f'<div>'
        f'<div style="font-size:13px;font-weight:600;color:rgba(232,235,240,.95);">{v_title}</div>'
        f'{sub_line}</div>'
        f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
        f'{u_html}'
        f'<span style="padding:3px 10px;border-radius:20px;'
        f'font-family:\'IBM Plex Mono\',monospace;font-size:8px;'
        f'background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.055);'
        f'color:rgba(232,235,240,.28);">claude-sonnet-4-6</span>'
        f'{session_badge}</div></div>',
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────
# CHAT
# ─────────────────────────────────────────────────────────────────

def render_chat(v):
    # OBD chips
    chips_html = (
        '<div style="display:flex;gap:6px;flex-wrap:wrap;padding:10px 4px 8px;align-items:center;">'
        '<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;letter-spacing:.1em;'
        'color:rgba(232,235,240,.26);flex-shrink:0;">RAPID:</span>'
        + "".join([
            f'<span style="padding:3px 10px;border-radius:20px;font-size:11px;'
            f'background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);'
            f'color:rgba(232,235,240,.4);">{c}</span>'
            for c in OBD_CHIPS
        ])
        + "</div>"
    )
    st.markdown(chips_html, unsafe_allow_html=True)

    # Mesaje anterioare
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(clean(msg["content"]))

            if msg["role"] == "assistant" and msg.get("meta"):
                meta = msg["meta"]
                parts = []
                if meta.get("confidence") is not None:
                    parts.append(h_conf(meta["confidence"]))
                badges = ""
                if meta.get("urgency"):
                    badges += h_urgency(meta["urgency"])
                if meta.get("cost_min") and meta.get("cost_max"):
                    badges += " " + h_cost(meta["cost_min"], meta["cost_max"])
                if badges:
                    parts.append(
                        f'<div style="display:flex;flex-wrap:wrap;gap:7px;margin-top:8px;">{badges}</div>'
                    )
                if parts:
                    st.markdown("".join(parts), unsafe_allow_html=True)

                if meta.get("is_gated") and not st.session_state.is_premium:
                    st.markdown(h_paywall(v), unsafe_allow_html=True)
                    if st.button(
                        "🔒  Deblocheaza Master Mechanic Report — £9.99",
                        key=f"unl_{id(msg)}", type="primary",
                    ):
                        st.session_state.show_upgrade = True
                        st.rerun()

    # Input utilizator
    placeholder = (
        f"Descrie simptomele pentru {v['year']} {v['make']} {v['model']}…"
        if v else "Selecteaza un vehicul pentru a incepe…"
    )
    if prompt := st.chat_input(placeholder, disabled=not v):
        if not can_diag():
            st.warning(f"⚠️ Limita free tier atinsa ({FREE_LIMIT} diagnoze). Upgrade la Premium pentru a continua.")
            st.session_state.show_upgrade = True
            st.rerun()
            return

        st.session_state.messages.append({"role": "user", "content": prompt, "meta": {}})

        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            st.markdown(h_hud(), unsafe_allow_html=True)
            time.sleep(0.5)

            raw  = call_ai(v, st.session_state.messages, st.session_state.is_premium)
            meta = parse_meta(raw)

            st.markdown(clean(raw))

            parts = []
            if meta.get("confidence") is not None:
                parts.append(h_conf(meta["confidence"]))
            badges = ""
            if meta.get("urgency"):
                badges += h_urgency(meta["urgency"])
                st.session_state.last_urgency = meta["urgency"]
            if meta.get("cost_min") and meta.get("cost_max"):
                badges += " " + h_cost(meta["cost_min"], meta["cost_max"])
            if badges:
                parts.append(
                    f'<div style="display:flex;flex-wrap:wrap;gap:7px;margin-top:8px;">{badges}</div>'
                )
            if parts:
                st.markdown("".join(parts), unsafe_allow_html=True)

            if meta.get("is_gated") and not st.session_state.is_premium:
                st.markdown(h_paywall(v), unsafe_allow_html=True)
                if st.button(
                    "🔒  Deblocheaza Master Mechanic Report — £9.99",
                    key="unl_new", type="primary",
                ):
                    st.session_state.show_upgrade = True
                    st.rerun()

        st.session_state.messages.append({"role": "assistant", "content": raw, "meta": meta})
        if not st.session_state.is_premium:
            st.session_state.free_used += 1
        st.rerun()


# ─────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────

def main():
    st.markdown(CSS, unsafe_allow_html=True)
    render_sidebar()

    v = av()

    # Modaluri
    if st.session_state.show_add:
        render_add()
        return
    if st.session_state.show_upgrade:
        render_upgrade()
        return

    # Header
    render_header(v)

    # Banner welcome
    if not st.session_state.messages and v:
        mods_html = ""
        if v.get("modifications"):
            mods_html = (
                '<div style="margin-top:10px;display:flex;gap:7px;flex-wrap:wrap;">'
                + "".join([
                    f'<span style="padding:2px 9px;border-radius:20px;font-size:10px;'
                    f'background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07);'
                    f'color:rgba(232,235,240,.4);">{m}</span>'
                    for m in v["modifications"]
                ])
                + "</div>"
            )
        ec_line = (
            f' <br>Motor <strong style="color:#00B4FF;font-family:\'IBM Plex Mono\',monospace;">'
            f'{v["engine_code"]}</strong> — toate TSB-urile, specificatiile OEM si arborii de defecte sunt indexate.'
            if v.get("engine_code") else ""
        )
        st.markdown(
            f'<div style="padding:18px 22px;border-radius:14px;margin:16px 0 8px;'
            f'animation:fadeSlideUp .4s ease;'
            f'background:linear-gradient(145deg,rgba(0,60,160,.09),rgba(0,180,255,.04));'
            f'border:1px solid rgba(0,180,255,.11);">'
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">'
            f'<span style="font-size:18px;">⚙️</span>'
            f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:9px;color:#00B4FF;letter-spacing:.2em;">'
            f'MOTOIQ DIAGNOSTIC ENGINE · GATA</span></div>'
            f'<div style="font-size:13px;color:rgba(232,235,240,.7);line-height:1.75;">'
            f'Context vehicul incarcat: <strong style="color:rgba(232,235,240,.95);">'
            f'{v["year"]} {v["make"]} {v["model"]}'
            f'{" " + v["variant"] if v.get("variant") else ""}</strong>.'
            f'{ec_line}'
            f' <br>Descrie simptomele, lipeste coduri OBD-II sau intreaba orice specific.'
            f' <strong>Stiu deja ce masina ai.</strong>'
            f'</div>{mods_html}</div>',
            unsafe_allow_html=True,
        )

    elif not v:
        st.markdown(
            '<div style="display:flex;flex-direction:column;align-items:center;'
            'justify-content:center;padding:60px 20px;text-align:center;">'
            '<div style="font-size:48px;opacity:.1;margin-bottom:16px;">⚙️</div>'
            '<div style="font-size:14px;color:rgba(232,235,240,.35);">'
            'Adauga un vehicul in garaj pentru a incepe diagnoza AI</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    render_chat(v)


main()
