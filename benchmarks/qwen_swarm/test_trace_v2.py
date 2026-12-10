import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
import unittest
from unittest.mock import Mock

import benchmark
import research
from research_workbench import Workbench, WorkbenchLimits


def vllm_reply(body):
    """The response shape of vLLM with a reasoning parser and logprobs enabled."""
    content = 'FINAL: "17:05"'
    reply = {
        "id": "chatcmpl-test", "model": body["model"], "system_fingerprint": "fp-test",
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": content,
                                 "reasoning_content": "14:30 plus 95 minutes is 16:05. No: 16:05."}}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 30, "total_tokens": 70,
                  "prompt_tokens_details": {"cached_tokens": 32}},
    }
    if body.get("logprobs"):
        tokens = [("16", -0.9), (":05", -0.4), ("</think>", -0.0), ("FINAL", -0.01), (":", -0.02), (' "', -0.1),
                  ("17", -1.2), (":", -0.01), ("05", -0.3), ('"', -0.0), ("<|im_end|>", -0.0)]
        reply["choices"][0]["logprobs"] = {"content": [
            {"token": t, "logprob": lp, "top_logprobs": [{"token": t, "logprob": lp},
                                                         {"token": "alt", "logprob": lp - 2.0}]}
            for t, lp in tokens]}
    return reply


class FakeVllm(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeVllm.requests.append(body)
        data = json.dumps(vllm_reply(body)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class TraceSchemaTests(unittest.TestCase):
    def setUp(self):
        FakeVllm.requests.clear()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeVllm)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def qwen(self, logprobs):
        return benchmark.Qwen(argparse.Namespace(url=self.url, model=benchmark.MODEL, temperature=0.2,
                                                 thinking=True, timeout=10, logprobs=logprobs))

    def test_call_records_reasoning_identity_timing_and_prompt_digest(self):
        text, metrics = self.qwen(0)("When does it end?", 512, 42)
        self.assertEqual(text, 'FINAL: "17:05"')
        self.assertEqual(metrics["reasoning"], "14:30 plus 95 minutes is 16:05. No: 16:05.")
        self.assertEqual(metrics["cached_input_tokens"], 32)
        self.assertEqual((metrics["response_id"], metrics["system_fingerprint"]), ("chatcmpl-test", "fp-test"))
        self.assertEqual(metrics["request_seed"], 42)
        self.assertEqual(len(metrics["prompt_sha256"]), 64)
        self.assertGreater(metrics["started_at"], 1.7e9)
        self.assertNotIn("logprobs", metrics)
        self.assertNotIn("logprobs", FakeVllm.requests[-1])
        self.assertEqual(FakeVllm.requests[-1]["chat_template_kwargs"], {"enable_thinking": True})
        # Same prompt, same digest: the digest joins calls that share an input.
        self.assertEqual(self.qwen(0)("When does it end?", 512, 7)[1]["prompt_sha256"], metrics["prompt_sha256"])

    def test_logprobs_are_summarised_with_a_detailed_tail(self):
        _, metrics = self.qwen(2)("When does it end?", 512, 42)
        self.assertEqual(FakeVllm.requests[-1]["top_logprobs"], 2)
        summary = metrics["logprobs"]
        self.assertEqual((summary["reasoning"]["tokens"], summary["answer"]["tokens"]), (2, 7))
        self.assertEqual(summary["reasoning"]["below_log_half"], 1)
        self.assertEqual(summary["answer"]["min"], -1.2)
        self.assertEqual(summary["answer"]["below_log_half"], 1)
        self.assertEqual(summary["answer"]["mean_top2_margin"], 2.0)
        self.assertEqual(summary["answer_tail"][3], ["17", -1.2, [["alt", -3.2]]])
        self.assertEqual(summary["answer_tail"][-1][0], '"')
        self.assertIsNone(benchmark.logprob_summary(None))
        cut = {"content": [{"token": "So", "logprob": -0.5, "top_logprobs": []}]}
        self.assertIsNone(benchmark.logprob_summary(cut, reasoning="So")["answer"])
        self.assertEqual(benchmark.logprob_summary(cut, reasoning=None)["answer"]["tokens"], 1)

    def test_session_steps_keep_the_new_fields(self):
        session = research.PublicSession(research.Prompt("workbench", "Task", "Task", False), self.qwen(0), 42)
        session.call("tool-agent", "Task", 256, 100)
        step = session.steps[-1]
        for field in ("reasoning", "started_at", "prompt_sha256", "response_id", "request_seed", "model_ms"):
            self.assertIn(field, step)


class TruncationRecoveryTests(unittest.TestCase):
    def workbench(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "lookup"
        work.write_tools = set()
        work.reset = Mock()
        work.dispatch = Mock(return_value=({"name": "lookup", "args": {}}, "observation"))
        return work

    def run_with(self, limits, replies):
        seeds, prompts = [], []
        replies = iter(replies)

        def complete(prompt, cap, seed):
            seeds.append(seed)
            prompts.append(prompt)
            text, finish = next(replies)
            return text, dict(input_tokens=20, output_tokens=cap if finish == "length" else 10, finish=finish)

        session = research.PublicSession(research.Prompt("workbench", "Task", "Task", False), complete, 0)
        result = self.workbench().run(session, 20000, limits=limits)
        return result, session, seeds, prompts

    def test_resample_discards_a_truncated_reply_and_draws_the_turn_again(self):
        limits = WorkbenchLimits(agent_turns=20, turn_tokens=2048, truncation_recovery="resample")
        result, session, seeds, prompts = self.run_with(limits, [
            ('CALL: {"name": "lookup", "args": {}}', "stop"), ("", "length"), ("", "length"),
            ('FINAL: "Done"', "stop")])
        self.assertEqual(result["final"], "Done")
        self.assertEqual(seeds, [100, 101, 10101, 20101])
        self.assertEqual([s["cap"] for s in session.steps][1], 2048)
        self.assertEqual([s.get("discarded_truncation", False) for s in session.steps], [False, True, True, False])
        self.assertEqual([s["workbench_turn"] for s in session.steps], [1, 2, 2, 2])
        self.assertEqual([s["attempt"] for s in session.steps], [0, 0, 1, 2])
        self.assertFalse(any("Reformat" in p for p in prompts))

    def test_resample_stops_after_the_limit_then_falls_back_to_reformat(self):
        limits = WorkbenchLimits(agent_turns=20, truncation_recovery="resample", max_resamples=1)
        result, session, seeds, prompts = self.run_with(limits, [
            ("", "length"), ("", "length"), ('FINAL: "Done"', "stop")])
        self.assertEqual(result["final"], "Done")
        self.assertEqual(seeds, [100, 10100, 101])
        self.assertIn("Reformat the previous reply", prompts[-1])

    def test_default_limits_reproduce_the_december_campaign(self):
        result, session, seeds, prompts = self.run_with(WorkbenchLimits(agent_turns=20), [
            ("", "length"), ("", "length")])
        self.assertIsNone(result["final"])
        self.assertEqual(seeds, [100, 101])
        self.assertEqual(session.steps[0]["cap"], 1024)
        self.assertIn("Reformat the previous reply", prompts[-1])


if __name__ == "__main__":
    unittest.main()
