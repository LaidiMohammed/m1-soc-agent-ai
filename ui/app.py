"""Streamlit SOC triage dashboard with mandatory human approval."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
TRIAGED = RESULTS / "alerts_triaged.jsonl"
APPROVALS = RESULTS / "approvals.jsonl"

st.set_page_config(page_title="SOC Agent AI", layout="wide")
st.title("SOC Agent AI — Wazuh + Ollama Triage Dashboard")
st.caption("Local LLM triage, human approval required before any action. No automated blocking.")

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

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total alerts", len(rows))
c2.metric("True positives", sum(r.get("verdict") == "true_positive" for r in rows))
c3.metric("False positives", sum(r.get("verdict") == "false_positive" for r in rows))
c4.metric("Pending approvals", sum(
    r.get("verdict") == "true_positive" and int(r.get("severity", 0)) >= 4
    and decisions.get(r.get("received_at", "") + "|" + r.get("agent", "")) is None
    for r in rows))

colours = {5: "#c62828", 4: "#ef6c00", 3: "#b8860b", 2: "#2e7d32", 1: "#2e7d32"}
display = [{
    "timestamp": r.get("received_at", ""),
    "rule.level": r.get("level"),
    "agent.name": r.get("agent"),
    "verdict": r.get("verdict"),
    "confidence": r.get("confidence"),
    "severity": r.get("severity"),
    "why": r.get("why", ""),
    "recommended_action": r.get("recommended_action", ""),
    "approval_status": decisions.get(r.get("received_at", "") + "|" + r.get("agent", ""), "pending"),
} for r in rows]
st.dataframe(pd.DataFrame(display), use_container_width=True, hide_index=True)

st.subheader("Human approval gate")
for row in display:
    if row["verdict"] != "true_positive" or int(row["severity"]) < 4:
        continue
    block_id = row["timestamp"] + "|" + str(row["agent.name"])
    key = block_id.replace("|", "_")
    col1, col2 = st.columns(2)
    if col1.button("Approve", key="a_" + key):
        decision = "approve"
        with APPROVALS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"block_id": block_id, "decision": decision,
                                     "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
                         + "\n")
        st.rerun()
    if col2.button("Reject", key="r_" + key):
        with APPROVALS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"block_id": block_id, "decision": "reject",
                                     "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
                         + "\n")
        st.rerun()

st.caption("After approval, run: python src/respond.py --execute-approved")
