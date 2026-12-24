"""Streamlit SOC triage dashboard with mandatory human approval (HITL)."""
from __future__ import annotations

import json
import time
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
TRIAGED = RESULTS / "alerts_triaged.jsonl"
APPROVALS = RESULTS / "approvals.jsonl"
RED, ORANGE, YELLOW, GREEN = "#d32f2f", "#f57c00", "#fbc02d", "#388e3c"

# --- Animated dotted globe (decorative header, generated SVG, no external assets) ---
_CONTINENTS = [
    # North America + Greenland (lon, lat)
    [(-168, 66), (-140, 70), (-125, 71), (-110, 68), (-95, 80), (-85, 70), (-80, 73),
     (-75, 62), (-65, 50), (-70, 44), (-75, 38), (-80, 32), (-81, 26), (-84, 30),
     (-90, 29), (-97, 26), (-97, 16), (-94, 17), (-87, 13), (-83, 9), (-79, 9),
     (-83, 15), (-90, 14), (-95, 16), (-105, 20), (-110, 24), (-114, 29), (-117, 33),
     (-122, 37), (-124, 46), (-130, 54), (-150, 60), (-165, 60)],
    [(-55, 60), (-40, 65), (-30, 68), (-20, 70), (-20, 76), (-30, 82), (-55, 80), (-60, 72)],
    # South America
    [(-79, 9), (-75, 11), (-68, 11), (-60, 8), (-52, 5), (-44, -2), (-35, -8), (-39, -13),
     (-40, -22), (-48, -28), (-52, -33), (-58, -39), (-65, -41), (-65, -45), (-67, -50),
     (-68, -54), (-71, -54), (-74, -50), (-73, -44), (-72, -38), (-71, -30), (-70, -20),
     (-70, -18), (-75, -15), (-79, -8), (-81, -4), (-80, 1), (-77, 4)],
    # Africa
    [(-17, 15), (-10, 31), (-5, 35), (10, 37), (20, 32), (30, 31), (35, 28), (38, 22),
     (40, 15), (43, 12), (48, 11), (51, 12), (48, 5), (42, -2), (40, -10), (37, -18),
     (35, -24), (33, -26), (28, -33), (20, -35), (17, -32), (15, -27), (13, -18),
     (12, -10), (13, -5), (9, 0), (9, 4), (4, 6), (-2, 5), (-8, 5), (-13, 8), (-17, 12)],
    # Eurasia + UK + Japan + Indonesia
    [(-9, 43), (-2, 49), (0, 51), (5, 53), (8, 55), (8, 57), (18, 56), (21, 60), (25, 66),
     (30, 70), (45, 68), (60, 69), (75, 73), (90, 75), (105, 77), (120, 73), (135, 72),
     (150, 70), (165, 69), (178, 65), (178, 62), (162, 60), (156, 52), (142, 50), (141, 46),
     (135, 44), (130, 42), (127, 40), (122, 38), (120, 34), (122, 30), (118, 25), (110, 20),
     (108, 15), (106, 9), (103, 6), (100, 8), (98, 13), (92, 16), (88, 22), (86, 20),
     (80, 15), (77, 8), (72, 20), (68, 23), (66, 25), (61, 25), (57, 26), (56, 27),
     (52, 26), (50, 29), (48, 30), (44, 29), (43, 12), (41, 16), (39, 21), (35, 28),
     (36, 36), (30, 36), (27, 37), (23, 36), (19, 40), (15, 44), (12, 44), (8, 44),
     (3, 43), (0, 39), (-2, 37), (-9, 37)],
    [(-8, 50), (-3, 53), (-5, 56), (-8, 58), (-10, 54)],
    [(130, 31), (135, 34), (138, 36), (140, 38), (141, 41), (142, 44), (140, 45), (138, 38), (133, 34)],
    [(95, 5), (100, 0), (105, -5), (110, -7), (115, -8), (120, -10), (125, -8), (120, -1), (110, 2), (100, 5)],
    # Australia + Madagascar + New Zealand
    [(113, -22), (114, -28), (115, -34), (118, -35), (124, -33), (129, -32), (132, -32),
     (135, -35), (138, -35), (140, -38), (145, -38), (150, -37), (153, -32), (153, -27),
     (150, -22), (146, -19), (142, -11), (142, -14), (139, -17), (136, -15), (135, -12),
     (132, -11), (130, -12), (126, -14), (122, -17), (118, -20)],
    [(44, -16), (49, -14), (50, -20), (47, -24), (45, -25), (44, -20)],
    [(167, -45), (172, -41), (174, -39), (176, -37), (175, -40), (172, -43), (169, -46)],
]


def _in_polygon(lon, lat, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


@lru_cache(maxsize=1)
def _globe_html() -> str:
    """Self-contained animated dotted-globe SVG (decorative, seamless pan loop)."""
    dots = []
    for lat in range(-57, 81, 3):
        for lon in range(-180, 180, 3):
            if any(_in_polygon(lon, lat, p) for p in _CONTINENTS):
                x = (lon + 180) * 2
                y = (80 - lat) * 2
                dots.append(f'<circle cx="{x}" cy="{y}" r="1.7"/>')
    stars = []
    for i in range(90):
        sx = (i * 137) % 720
        sy = (i * 89) % 300
        if abs(sx - 360) > 150 or abs(sy - 150) > 150:
            stars.append(f'<circle cx="{sx}" cy="{sy}" r="1" fill="#ffffff" opacity="0.35"/>')
    arcs = (
        '<path d="M180 110 Q260 40 360 95" fill="none" stroke="#22d3ee" stroke-opacity="0.55" stroke-width="1.2"/>'
        '<path d="M360 95 Q470 60 540 130" fill="none" stroke="#22d3ee" stroke-opacity="0.45" stroke-width="1.2"/>'
        '<path d="M220 210 Q330 260 450 215" fill="none" stroke="#34d399" stroke-opacity="0.5" stroke-width="1.2"/>'
        '<circle cx="180" cy="110" r="4" fill="#67e8f9"><animate attributeName="opacity" values="1;0.25;1" dur="2.4s" repeatCount="indefinite"/></circle>'
        '<circle cx="360" cy="95" r="4" fill="#67e8f9"><animate attributeName="opacity" values="0.25;1;0.25" dur="3s" repeatCount="indefinite"/></circle>'
        '<circle cx="540" cy="130" r="4" fill="#34d399"><animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/></circle>'
        '<circle cx="450" cy="215" r="4" fill="#34d399"><animate attributeName="opacity" values="0.3;1;0.3" dur="2.8s" repeatCount="indefinite"/></circle>'
    )
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<style>body{margin:0;background:#06080f;display:flex;justify-content:center}</style>'
        '</head><body>'
        '<svg viewBox="0 0 720 300" width="100%" height="300" role="img" aria-label="Globe animé">'
        '<defs>'
        '<radialGradient id="sea" cx="35%" cy="32%" r="85%">'
        '<stop offset="0%" stop-color="#0d4258"/><stop offset="55%" stop-color="#082433"/>'
        '<stop offset="100%" stop-color="#04121d"/></radialGradient>'
        '<clipPath id="globeClip"><circle cx="360" cy="150" r="145"/></clipPath>'
        f'<g id="land" fill="#2dd4ee" fill-opacity="0.8">{"".join(dots)}</g>'
        '</defs>'
        f'{"".join(stars)}'
        '<circle cx="360" cy="150" r="145" fill="url(#sea)"/>'
        '<g clip-path="url(#globeClip)">'
        '<g><use href="#land"/><use href="#land" transform="translate(720,0)"/>'
        '<animateTransform attributeName="transform" type="translate" '
        'from="0 0" to="-720 0" dur="90s" repeatCount="indefinite"/></g>'
        f'{arcs}'
        '<ellipse cx="300" cy="95" rx="130" ry="55" fill="#ffffff" fill-opacity="0.05"/>'
        '</g>'
        '<circle cx="360" cy="150" r="145" fill="none" stroke="#67e8f9" stroke-opacity="0.55" stroke-width="1.5"/>'
        '</svg></body></html>'
    )

st.set_page_config(page_title="SOC Agent AI", layout="wide")

SOC_CSS = """
<style>
.stApp { background:#06080f; color:#e7ecf8; }
[data-testid="stMetric"] { background:transparent; }
[data-testid="stVerticalBlockBorderWrapper"] { border-color:#1b2640; background:#0a0f1e; border-radius:18px; }
[data-testid="stMetricLabel"] { color:#8794b3; }
[data-testid="stMetricValue"] { color:#e7ecf8; }
h1, h2, h3 { color:#f1edff; }
.soc-banner { background:linear-gradient(120deg,#0c1222,#082f3a); border:1px solid #1b2640;
  border-radius:20px; padding:22px 26px; margin-bottom:14px; }
.soc-title { font-size:30px; font-weight:700; color:#f1edff; }
.soc-sub { color:#9a93b8; margin-top:4px; }
.soc-chip { display:inline-block; margin-top:10px; padding:6px 12px; border-radius:999px;
  border:1px solid rgba(52,211,153,.35); color:#34d399; background:rgba(52,211,153,.08); font-size:12px; }
</style>
"""
st.markdown(SOC_CSS, unsafe_allow_html=True)
st.markdown(
    f'<div class="soc-banner"><div class="soc-title">Security Operations Center — Agent SOC IA</div>'
    f'<div class="soc-sub">M1 Sécurité · {date.today().isoformat()} · Rejeu UNSW-NB15 (offline) + triage LLM local (Ollama)</div>'
    f'<div class="soc-chip">HITL actif · aucune action de blocage automatique</div></div>',
    unsafe_allow_html=True,
)
components.html(_globe_html(), height=320, scrolling=False)
st.caption("Globe décoratif animé (continents en points, rotation lente — arcs décoratifs) : tous les chiffres ci-dessous viennent de results/.")
st.caption("Local LLM triage via Ollama + UNSW-NB15 agent replay. Human approval required before any action. No automated blocking.")
if st.button("Refresh"):
    st.rerun()

# --- UNSW-NB15 agent replay (AI project) -------------------------------------
AGENTS_SUMMARY = RESULTS / "agents" / "summary.json"
SLICES = RESULTS / "agents_slices" / "slices_summary.json"

st.header("Agents UNSW-NB15 (réflexe / modèle / LLM)")
if AGENTS_SUMMARY.exists():
    summary = json.loads(AGENTS_SUMMARY.read_text(encoding="utf-8"))
    agents = pd.DataFrame([{
        "agent": s["agent"],
        "utilité": s["utility"],
        "coût moyen": s["mean_cost"],
        "attaques ignorées": s["attacks_ignored"],
        "normaux bloqués": s["normals_blocked"],
        "latence moy. (ms)": round(s["llm"]["latency_ms_mean"], 1) if s.get("llm") else None,
        "appels LLM": s["llm"]["calls"] if s.get("llm") else None,
        "réponses invalides": s["llm"]["invalid"] if s.get("llm") else None,
    } for s in summary["summaries"]])
    llm_s = next((s for s in summary["summaries"] if s["agent"] == "llm"), None)
    k1, k2, k3, k4 = st.columns(4)
    for col, label, value in [
        (k1, "Flux rejoués", summary.get("flows_replayed")),
        (k2, "Attaques (labels, éval.)", summary["summaries"][0].get("attack_flows")),
        (k3, "Appels LLM", llm_s["llm"]["calls"] if llm_s and llm_s.get("llm") else None),
        (k4, "Latence LLM moy.", f"{llm_s['llm']['latency_ms_mean']:.1f} ms" if llm_s and llm_s.get("llm") else None),
    ]:
        with col:
            with st.container(border=True):
                st.metric(label, value)
    st.caption(f"input_sha256={str(summary.get('input_sha256', ''))[:16]}… · "
               f"tranche offset={summary.get('offset')} limit={summary.get('limit')}")
    st.dataframe(agents, use_container_width=True, hide_index=True)
    st.bar_chart(agents.set_index("agent")["utilité"], color="#22D3EE")
    ucols = st.columns(3)
    for col, s in zip(ucols, summary["summaries"]):
        with col:
            with st.container(border=True):
                st.metric(f"Utilité {s['agent']}", s["utility"])
    if SLICES.exists():
        slices = json.loads(SLICES.read_text(encoding="utf-8"))
        st.caption("Trois tranches : moyenne et étendue (petit échantillon, sans intervalle de confiance).")
        st.dataframe(pd.DataFrame([{
            "agent": name,
            "moyenne": v["mean"],
            "min": v["min"],
            "max": v["max"],
            "étendue": v["range"],
        } for name, v in slices["agents"].items()]), use_container_width=True, hide_index=True)
    else:
        st.caption("slices_summary.json absent.")
    if llm_s is not None and llm_s.get("confusion"):
        st.subheader("Matrice actions × réalité — agent LLM")
        st.caption("Labels UNSW-NB15 : évaluation uniquement, jamais utilisés pour décider.")
        conf = pd.DataFrame(llm_s["confusion"]).T[["attack", "normal"]]
        with st.container(border=True):
            st.dataframe(conf, use_container_width=True)
    dec_path = RESULTS / "agents" / "decisions_llm.csv"
    if dec_path.exists():
        dec = pd.read_csv(dec_path, usecols=["srcip"])
        top_src = dec["srcip"].value_counts().head(8)
        st.subheader("Sources réseau les plus actives (décisions LLM)")
        with st.container(border=True):
            st.bar_chart(top_src, color="#22D3EE")
            st.caption(
                f"Source la plus active : {top_src.index[0]} ({int(top_src.iloc[0])} flux) "
                "— adresses du jeu UNSW-NB15, aucune géolocalisation."
            )
else:
    st.info("results/agents/summary.json absent : lancer src/evaluate.py.")
st.divider()
# -----------------------------------------------------------------------------

if not TRIAGED.exists():
    st.error(f"No triaged alerts yet: {TRIAGED}")
    st.stop()

rows = [json.loads(line) for line in TRIAGED.read_text(encoding="utf-8").splitlines() if line.strip()]
decisions = {}
if APPROVALS.exists():
    for line in APPROVALS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            decisions[entry.get("block_id")] = entry.get("decision")

df = pd.DataFrame([{
    "block_id": r.get("received_at", "") + "|" + str(r.get("agent", "")),
    "timestamp": r.get("received_at", ""),
    "rule.level": r.get("level"),
    "rule.id": r.get("rule_id", ""),
    "agent.name": r.get("agent"),
    "verdict": r.get("verdict"),
    "confidence": r.get("confidence"),
    "severity": r.get("severity"),
    "mitre_technique": r.get("mitre_technique"),
    "mitre_tactic": r.get("mitre_tactic"),
    "why": r.get("why", ""),
    "recommended_action": r.get("recommended_action", ""),
    "ollama_status": r.get("ollama_status", "ok"),
    "approval_status": decisions.get(r.get("received_at", "") + "|" + str(r.get("agent", "")), "pending"),
} for r in rows])

pending = sum((df["verdict"] == "true_positive") & (df["severity"] >= 4)
              & (df["approval_status"] == "pending"))
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total alerts", len(df))
c2.metric("True positives", int((df["verdict"] == "true_positive").sum()))
c3.metric("False positives", int((df["verdict"] == "false_positive").sum()))
c4.metric("Pending approval", int(pending))
c5.metric("Avg confidence", round(float(pd.to_numeric(df["confidence"], errors="coerce").mean()), 1))

col1, col2 = st.columns(2)
with col1:
    st.subheader("Verdict distribution")
    st.bar_chart(df["verdict"].value_counts(), color=RED)
with col2:
    st.subheader("Severity distribution")
    st.bar_chart(df["severity"].value_counts().sort_index(), color=ORANGE)

st.subheader("MITRE techniques detected")
mitre = df[df["mitre_technique"].notna()][["mitre_technique", "mitre_tactic", "verdict", "severity"]]
st.dataframe(mitre, use_container_width=True, hide_index=True) if not mitre.empty else st.caption("None")

display = df.drop(columns=["block_id"])
st.dataframe(display, use_container_width=True, hide_index=True)
st.download_button("Download CSV", display.to_csv(index=False), "soc_triaged.csv", "text/csv")

sev_colour = {5: RED, 4: ORANGE, 3: YELLOW, 2: GREEN, 1: GREEN}
html = ["<table style='width:100%;border-collapse:collapse;font-size:12px'>",
        "<tr><th>Timestamp</th><th>Level</th><th>Agent</th><th>Verdict</th>"
        "<th>Conf</th><th>Severity</th></tr>"]
for idx, row in display.iterrows():
    sev = int(row["severity"]) if pd.notna(row["severity"]) else 0
    colour = sev_colour.get(sev, "#777777")
    html.append(
        "<tr>"
        f"<td>{row['timestamp']}</td><td>{row['rule.level']}</td><td>{row['agent.name']}</td>"
        f"<td>{row['verdict']}</td><td>{row['confidence']}</td>"
        f"<td style='color:{colour};font-weight:bold'>{sev}</td></tr>"
    )
html.append("</table>")
st.markdown("".join(html), unsafe_allow_html=True)

st.subheader("Human approval gate (HITL)")
for idx, row in display.iterrows():
    if row["verdict"] != "true_positive" or pd.isna(row["severity"]) or int(row["severity"]) < 4:
        continue
    block_id = df.loc[idx, "block_id"]
    key = (str(block_id) + "_" + str(idx)).replace("|", "_")
    col1, col2 = st.columns(2)
    if col1.button("Approve", key="a_" + key):
        with APPROVALS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"block_id": block_id, "decision": "approve",
                                     "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        st.rerun()
    if col2.button("Reject", key="r_" + key):
        with APPROVALS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"block_id": block_id, "decision": "reject",
                                     "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        st.rerun()
st.caption("After approval, run: python src/respond.py --execute-approved")
st.caption(f"Evidence: results/alerts_triaged.jsonl — Last run: {rows[-1].get('received_at', 'n/a') if rows else 'n/a'}")
