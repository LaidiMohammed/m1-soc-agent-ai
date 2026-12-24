"""Unit tests for the SOC agents, the cost matrix and the replay loader.

Run: python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agents import ACTIONS, COST, LLMAgent, ModelBasedAgent, ReflexAgent, flow_cost  # noqa: E402
from llm_client import LLMResponse  # noqa: E402
from unsw_replay import load_flows  # noqa: E402

CSV = ROOT / "data" / "unsw" / "unsw_nb15_slice_20k.csv"


def make_flow(**kwargs):
    flow = {
        "srcip": "10.0.0.1", "sport": 1234, "dstip": "10.0.0.2", "dsport": 80,
        "proto": "tcp", "service": "http", "state": "CON", "dur": 0.1,
        "sbytes": 100, "dbytes": 100, "Spkts": 2, "Dpkts": 2, "sttl": 64, "dttl": 64,
        "sloss": 0, "dloss": 0, "trans_depth": 0, "ct_state_ttl": 0,
        "ct_src_dport_ltm": 0, "ct_dst_ltm": 0, "ct_src_ltm": 0, "Stime": 1000,
    }
    flow.update(kwargs)
    return flow


class CostMatrixTest(unittest.TestCase):
    def test_cost_matrix_shape(self):
        for action in ACTIONS:
            self.assertIn(action, COST)
            self.assertEqual(set(COST[action]), {"attack", "normal"})

    def test_missing_attack_costs_more_than_false_block(self):
        self.assertGreater(flow_cost("ignore", 1), flow_cost("block_src", 0))

    def test_isolating_normal_is_worst_false_positive(self):
        self.assertEqual(max(flow_cost(a, 0) for a in ACTIONS), flow_cost("isolate_host", 0))

    def test_ignore_normal_is_free(self):
        self.assertEqual(flow_cost("ignore", 0), 0.0)


class ReflexAgentTest(unittest.TestCase):
    def test_sensitive_port_monitored(self):
        action, _ = ReflexAgent().decide(make_flow(dsport=22))
        self.assertEqual(action, "monitor")

    def test_many_flows_same_service_escalates(self):
        action, _ = ReflexAgent().decide(make_flow(ct_src_dport_ltm=30))
        self.assertEqual(action, "escalate")

    def test_tiny_udp_ignored(self):
        action, _ = ReflexAgent().decide(make_flow(proto="udp", dur=0.0001, Dpkts=0, dsport=5555))
        self.assertEqual(action, "ignore")

    def test_deterministic(self):
        agent = ReflexAgent()
        flow = make_flow(dsport=445)
        self.assertEqual(agent.decide(flow), agent.decide(flow))


class ModelBasedAgentTest(unittest.TestCase):
    def test_blocks_repeated_suspicious_source(self):
        agent = ModelBasedAgent()
        action = "ignore"
        for i in range(12):
            action, _ = agent.decide(make_flow(dsport=22 + i, state="RST"))
        self.assertEqual(action, "block_src")

    def test_state_is_per_source(self):
        agent = ModelBasedAgent()
        for i in range(12):
            agent.decide(make_flow(srcip="10.0.0.1", dsport=22 + i, state="RST"))
        action, _ = agent.decide(make_flow(srcip="10.0.0.99", dsport=80))
        self.assertNotEqual(action, "block_src")

    def test_recalibrated_thresholds_do_not_block_at_old_trigger(self):
        # Recalibrated variant: block needs >=14/20 suspicious on >=10 ports.
        # 8 suspicious flows (old trigger) must not block here.
        agent = ModelBasedAgent(block_recent=14, block_ports=10,
                                  escalate_ports=20, monitor_recent=8)
        action = "ignore"
        for i in range(8):
            action, _ = agent.decide(make_flow(dsport=22 + i, state="RST"))
        self.assertNotEqual(action, "block_src")

    def test_recalibrated_thresholds_block_at_higher_trigger(self):
        agent = ModelBasedAgent(block_recent=14, block_ports=10,
                                  escalate_ports=20, monitor_recent=8)
        action = "ignore"
        for i in range(20):
            action, _ = agent.decide(make_flow(dsport=22 + i, state="RST"))
        self.assertEqual(action, "block_src")


class StubClient:
    """Offline stand-in for OllamaClient (no network in tests)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, system, user):
        self.calls += 1
        return self.replies.pop(0)


class LLMAgentTest(unittest.TestCase):
    def test_invalid_output_falls_back(self):
        agent = LLMAgent(max_calls=10)
        agent.client = StubClient([LLMResponse(text="not json", latency_ms=1.0)])
        action, reason, _, _ = agent.decide(make_flow(dsport=22, ct_state_ttl=5))
        self.assertEqual(action, "monitor")
        self.assertEqual(agent.invalid, 1)
        self.assertIn("invalid", reason)

    def test_valid_output_used_then_cached(self):
        agent = LLMAgent(max_calls=10)
        reply = '{"action": "escalate", "justification": "test reason"}'
        agent.client = StubClient([LLMResponse(text=reply, latency_ms=2.0)])
        flow = make_flow(dsport=22, ct_state_ttl=5, state="RST")
        action, _, _, cached = agent.decide(flow)
        self.assertEqual(action, "escalate")
        self.assertFalse(cached)
        for i in range(3):  # advance past the per-source cooldown
            agent.decide(make_flow(srcip=f"10.0.1.{i}", dsport=9999))
        action2, _, _, cached2 = agent.decide(flow)
        self.assertEqual(action2, "escalate")
        self.assertTrue(cached2)
        self.assertEqual(agent.calls, 1)

    def test_call_budget_respected(self):
        agent = LLMAgent(max_calls=1)
        agent.client = StubClient([
            LLMResponse(text='{"action": "monitor", "justification": "r"}', latency_ms=1.0),
        ])
        agent.decide(make_flow(dsport=22, ct_state_ttl=5))
        action, reason, _, _ = agent.decide(make_flow(srcip="10.9.9.9", dsport=2222, ct_state_ttl=5))
        self.assertEqual(action, "monitor")
        self.assertIn("budget", reason)
        self.assertEqual(agent.calls, 1)


class ReplayTest(unittest.TestCase):
    def test_sorted_chronologically_and_offset(self):
        df = load_flows(str(CSV), limit=200, offset=100)
        self.assertEqual(len(df), 200)
        times = df["Stime"].tolist()
        self.assertEqual(times, sorted(times))

    def test_required_columns_present(self):
        df = load_flows(str(CSV), limit=3)
        for col in ("srcip", "dstip", "dsport", "proto", "Stime"):
            self.assertIn(col, df.columns)


if __name__ == "__main__":
    unittest.main()
