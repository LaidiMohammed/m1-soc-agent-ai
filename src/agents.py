"""Three SOC agents replaying UNSW-NB15 flows: reflex, model-based and LLM.

Labels (Label / attack_cat) are never read by the agents: they are only used by
the evaluator (evaluate.py) to score decisions.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque

from llm_client import OllamaClient

ACTIONS = ["ignore", "monitor", "block_src", "isolate_host", "escalate"]

# Cost matrix (in "risk points"): cost[action][reality]. Justification in docs/agent_design.md:
# a missed attack is the worst outcome; isolating a normal host is worse than blocking a
# source; escalating a normal alert only costs analyst time; monitoring is cheap.
COST = {
    "ignore":       {"attack": 10.0, "normal": 0.0},
    "monitor":      {"attack": 4.0,  "normal": 0.2},
    "block_src":    {"attack": 1.0,  "normal": 3.0},
    "isolate_host": {"attack": 2.0,  "normal": 6.0},
    "escalate":     {"attack": 3.0,  "normal": 2.0},
}

SENSITIVE_PORTS = {21, 22, 23, 25, 53, 139, 445, 1433, 3306, 3389, 5432, 5900}


def flow_cost(action: str, label: int) -> float:
    return COST[action]["attack" if int(label) == 1 else "normal"]


def is_suspicious(flow) -> bool:
    """Observable-only heuristic shared by the agents (no labels involved)."""
    if str(flow["proto"]) == "tcp" and int(flow["dsport"]) in SENSITIVE_PORTS:
        return True
    if float(flow["ct_src_dport_ltm"]) >= 10:
        return True
    if int(flow["ct_state_ttl"]) >= 4:
        return True
    if int(flow["sloss"]) + int(flow["dloss"]) >= 3:
        return True
    if str(flow["state"]) == "RST":
        return True
    return False


class ReflexAgent:
    """Simple reflex agent: condition -> action rules, no memory."""

    name = "reflex"

    def decide(self, flow) -> tuple[str, str]:
        if int(flow["ct_src_dport_ltm"]) >= 30:
            return "escalate", "many flows to the same service from this source"
        if str(flow["proto"]) == "tcp" and int(flow["dsport"]) in SENSITIVE_PORTS:
            return "monitor", "connection to a sensitive port"
        if str(flow["service"]) == "http" and int(flow["trans_depth"]) >= 5:
            return "monitor", "deep pipelined HTTP transaction"
        if float(flow["dur"]) < 0.001 and str(flow["proto"]) == "udp" and int(flow["Dpkts"]) == 0:
            return "ignore", "tiny one-way UDP noise"
        if str(flow["state"]) == "RST":
            return "monitor", "connection reset"
        return "ignore", "no rule matched"


class ModelBasedAgent:
    """Model-based agent: keeps per-source state (counters, history, port set)."""

    name = "model"

    def __init__(self, block_recent: int = 8, block_ports: int = 5,
                 escalate_ports: int = 12, monitor_recent: int = 4) -> None:
        # Thresholds are parameters so a recalibrated variant can be evaluated
        # (see src/evaluate_recalibration.py) without changing the default agent.
        self.block_recent = block_recent
        self.block_ports = block_ports
        self.escalate_ports = escalate_ports
        self.monitor_recent = monitor_recent
        self.state = defaultdict(
            lambda: {"count": 0, "dstports": set(), "recent": deque(maxlen=20), "susp": 0}
        )

    def decide(self, flow) -> tuple[str, str]:
        src = str(flow["srcip"])
        st = self.state[src]
        st["count"] += 1
        st["dstports"].add(int(flow["dsport"]))
        suspicious = is_suspicious(flow)
        st["recent"].append(1 if suspicious else 0)
        st["susp"] += 1 if suspicious else 0
        recent_susp = sum(st["recent"])

        if recent_susp >= self.block_recent and len(st["dstports"]) >= self.block_ports:
            return "block_src", f"source {src} produced {recent_susp}/20 suspicious flows on {len(st['dstports'])} ports"
        if len(st["dstports"]) >= self.escalate_ports:
            return "escalate", f"source {src} contacted {len(st['dstports'])} distinct destination ports"
        if suspicious and recent_susp >= self.monitor_recent:
            return "monitor", f"recurring suspicious behaviour for source {src} ({recent_susp}/20)"
        if suspicious:
            return "monitor", "single suspicious flow"
        return "ignore", "no suspicious signal in source history"

    def summary(self, src: str) -> dict:
        st = self.state[src]
        return {
            "flows_seen": st["count"],
            "distinct_dstports": len(st["dstports"]),
            "recent_suspicious": sum(st["recent"]),
            "total_suspicious": st["susp"],
        }


SYSTEM_PROMPT = (
    "You are a SOC triage agent. Given a summarized network flow state, choose exactly one action "
    "from: ignore, monitor, block_src, isolate_host, escalate. "
    "Blocking or isolating has a cost when the traffic is legitimate; ignoring an attack is the worst "
    "outcome. Reply with strict JSON only: {\"action\": \"<action>\", \"justification\": \"<short reason>\"}."
)


class LLMAgent:
    """LLM agent: summarized textual state -> strict JSON decision via the local Ollama API.

    Call limiting: the LLM is only asked when the flow is suspicious (observable heuristic),
    at most once per `cooldown` flows per source, with a global `max_calls` cap and a cache
    keyed on the summarized state. Invalid answers fall back to 'monitor'.
    """

    name = "llm"

    def __init__(self, model: str = "qwen2.5:3b", base_url: str | None = None,
                 max_calls: int = 60, cooldown: int = 3) -> None:
        self.client = OllamaClient(model=model, base_url=base_url)
        self.model = model
        self.max_calls = max_calls
        self.cooldown = cooldown
        self.calls = 0
        self.cached = 0
        self.invalid = 0
        self.latencies: list[float] = []
        self.cache: dict[str, tuple[str, str]] = {}
        self.last_call_flow: dict[str, int] = {}
        self.flow_index = 0
        self.state = ModelBasedAgent()  # state model used only to summarize the context

    def _cache_key(self, flow) -> str:
        raw = "|".join(
            str(flow[k]) for k in ("srcip", "dsport", "proto", "state", "service")
        ) + "|" + str(int(float(flow["ct_src_dport_ltm"]) // 5))
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _summarize(self, flow) -> str:
        src = str(flow["srcip"])
        s = self.state.summary(src)
        return (
            f"flow #{self.flow_index}: src={src} dst={flow['dstip']}:{int(flow['dsport'])} "
            f"proto={flow['proto']} service={flow['service']} state={flow['state']} "
            f"dur={float(flow['dur']):.4f}s pkts={int(flow['Spkts'])}/{int(flow['Dpkts'])} "
            f"bytes={int(flow['sbytes'])}/{int(flow['dbytes'])} ttl={int(flow['sttl'])}/{int(flow['dttl'])} "
            f"ct_src_dport_ltm={int(flow['ct_src_dport_ltm'])} ct_dst_ltm={int(flow['ct_dst_ltm'])} "
            f"source_history: flows_seen={s['flows_seen']} distinct_dstports={s['distinct_dstports']} "
            f"recent_suspicious={s['recent_suspicious']}."
        )

    def decide(self, flow) -> tuple[str, str, float | None, bool]:
        """Return (action, justification, latency_ms or None, cached)."""
        self.flow_index += 1
        # maintain the state summary regardless of the call decision
        self.state.decide(flow)

        if not is_suspicious(flow):
            return "ignore", "not suspicious (observable heuristic)", None, False

        src = str(flow["srcip"])
        last = self.last_call_flow.get(src, -10**9)
        if self.flow_index - last < self.cooldown:
            return "monitor", "cooldown: LLM not called", None, False

        key = self._cache_key(flow)
        if key in self.cache:
            self.cached += 1
            action, why = self.cache[key]
            return action, "cached: " + why, None, True

        if self.calls >= self.max_calls:
            return "monitor", "call budget exhausted: fallback", None, False

        self.calls += 1
        self.last_call_flow[src] = self.flow_index
        resp = self.client.chat(SYSTEM_PROMPT, self._summarize(flow))
        self.latencies.append(resp.latency_ms)
        if resp.error is not None:
            self.invalid += 1
            return "monitor", "LLM error: " + resp.error[:120], resp.latency_ms, False

        try:
            data = json.loads(resp.text)
            action = str(data.get("action", "")).strip()
            why = str(data.get("justification", "")).strip()
            if action not in ACTIONS or not why:
                raise ValueError("invalid action or empty justification")
        except Exception:  # noqa: BLE001 - malformed answer must not stop the replay
            self.invalid += 1
            return "monitor", "invalid LLM answer: fallback", resp.latency_ms, False

        self.cache[key] = (action, why)
        return action, why, resp.latency_ms, False
