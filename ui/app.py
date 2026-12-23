"""Streamlit SOC triage dashboard with mandatory human approval (HITL)."""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
TRIAGED = RESULTS / "alerts_triaged.jsonl"
APPROVALS = RESULTS / "approvals.jsonl"
RED, ORANGE, YELLOW, GREEN = "#d32f2f", "#f57c00", "#fbc02d", "#388e3c"

st.set_page_config(page_title="SOC Agent AI", layout="wide")
st.title(f"M1 Sécurité — SOC Agent AI — {date.today().isoformat()}")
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
    st.caption(f"input_sha256={str(summary.get('input_sha256', ''))[:16]}… · "
               f"tranche offset={summary.get('offset')} limit={summary.get('limit')}")
    st.dataframe(agents, use_container_width=True, hide_index=True)
    st.bar_chart(agents.set_index("agent")["utilité"], color="#22D3EE")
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
