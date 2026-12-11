import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
import unittest
from unittest.mock import Mock, patch

import benchmark
import research
import research_data as data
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

    def test_sampling_options_are_sent_only_when_set(self):
        qwen = self.qwen(0)
        qwen.args.top_p, qwen.args.top_k = 0.95, 20
        qwen("When does it end?", 512, 42)
        self.assertEqual((FakeVllm.requests[-1]["top_p"], FakeVllm.requests[-1]["top_k"]), (0.95, 20))
        self.assertNotIn("presence_penalty", FakeVllm.requests[-1])
        self.qwen(0)("When does it end?", 512, 42)
        self.assertNotIn("top_p", FakeVllm.requests[-1])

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


class FramingTests(TruncationRecoveryTests):
    DECEMBER = "Today is Thursday, 2023-11-30 and the time is 00:00:00.\nComplete the requested task in the synthetic workspace.\n"

    def first_prompt(self, limits):
        _, _, _, prompts = self.run_with(limits, [('FINAL: "Done"', "stop")])
        return prompts[0]

    def test_default_framing_keeps_the_december_instructions(self):
        self.assertTrue(self.first_prompt(WorkbenchLimits(agent_turns=20)).startswith(self.DECEMBER))

    def test_neutral_framing_only_drops_the_synthetic_workspace_words(self):
        december = self.first_prompt(WorkbenchLimits(agent_turns=20))
        neutral = self.first_prompt(WorkbenchLimits(agent_turns=20, framing="neutral"))
        self.assertNotIn("synthetic", neutral)
        self.assertEqual(neutral, december.replace("Complete the requested task in the synthetic workspace.",
                                                   "Complete the requested task."))

    def test_cli_records_the_framing_in_the_limits(self):
        args = research.arguments(["workbench", "--out", "x.jsonl", "--url", "http://localhost:8000/v1",
                                   "--workbench-framing", "neutral", "--workbench-turn-tokens", "4096"])
        self.assertEqual((args.workbench_limits.framing, args.workbench_limits.turn_tokens), ("neutral", 4096))
        default = research.arguments(["workbench", "--out", "x.jsonl", "--url", "http://localhost:8000/v1",
                                      "--workbench-turn-tokens", "4096"])
        self.assertEqual(default.workbench_limits.framing, "synthetic")

    def test_ensemble_candidates_get_the_full_turn_cap_when_the_budget_allows(self):
        work = self.workbench()
        replies = iter([('FINAL: "Done"', "stop")] * 8)

        def complete(prompt, cap, seed):
            text, finish = next(replies)
            return text, dict(input_tokens=20, output_tokens=10, finish=finish)

        session = research.PublicSession(research.Prompt("workbench", "Task", "Task", False), complete, 0)
        work.run(session, 4 * 35840, limits=WorkbenchLimits(agent_turns=20, turn_tokens=4096), ensemble="vote")
        self.assertEqual({s["cap"] for s in session.steps}, {4096})
        session = research.PublicSession(research.Prompt("workbench", "Task", "Task", False), complete, 0)
        replies = iter([('FINAL: "Done"', "stop")] * 8)
        work.run(session, 8000, limits=WorkbenchLimits(agent_turns=20, turn_tokens=4096), ensemble="vote")
        self.assertLess(max(s["cap"] for s in session.steps), 4096)


def answer_by_seed(prompt, cap, seed):
    answer = "right" if seed % 2 == 0 else "wrong"
    return "FINAL: " + json.dumps(dict(answerable=True, answer=answer, support=[1])), {
        "input_tokens": 20, "output_tokens": 10, "finish": "stop"}


class ShardTests(unittest.TestCase):
    def run_trace(self, path, *extra):
        cases = [data.Case(f"q{i}", f"g{i}", "2hop/chain", f"Question {i}",
                           dict(answerable=True, answers=["right"], support=[1])) for i in range(4)]
        with (patch.object(data, "fingerprint", return_value={}), patch.object(data, "load", return_value=cases),
              patch.object(research.bench, "Qwen", return_value=answer_by_seed)):
            return research.main(["musique-ans", "--out", str(path), "--seeds", "42", "1051",
                                  "--arms", "solo", "vote", "--url", "http://localhost:8000/v1", *extra])

    @staticmethod
    def rows(path):
        return [json.loads(line) for line in Path(path).read_text().splitlines()]

    def test_shards_partition_the_run_and_merge_into_the_unsharded_trace(self):
        with TemporaryDirectory() as temp:
            temp = Path(temp)
            self.assertEqual(self.run_trace(temp / "full.jsonl"), 0)
            shards = [temp / f"s{i}.jsonl" for i in range(3)]
            for i, shard in enumerate(shards):
                self.assertEqual(self.run_trace(shard, "--shard", f"{i}/3"), 0)
                self.assertFalse(any(r["type"] == "summary" for r in self.rows(shard)))
            self.assertEqual(research.merge_shards(shards, temp / "merged.jsonl"), 16)
            full, merged = self.rows(temp / "full.jsonl"), self.rows(temp / "merged.jsonl")

            def outcomes(rows):
                return sorted((r["case"], r["condition"], r["seed"], r["correct"]) for r in rows if r["type"] == "trial")

            def scores(rows):
                return sorted((r["condition"], str(r["dimension"]), str(r["value"]), r["correct"], r["n"])
                              for r in rows if r["type"] == "summary")

            self.assertEqual(outcomes(merged), outcomes(full))
            self.assertEqual(scores(merged), scores(full))
            self.assertEqual(merged[0]["merged_shards"], 3)
            self.assertEqual({k: v for k, v in merged[0].items() if k not in ("shard", "merged_shards")},
                             {k: v for k, v in full[0].items() if k != "shard"})
            with self.assertRaisesRegex(ValueError, "each of the 3 shards"):
                research.merge_shards(shards[:2], temp / "missing.jsonl")
            with self.assertRaisesRegex(ValueError, "each of the 3 shards"):
                research.merge_shards([shards[0], shards[0], shards[1]], temp / "repeated.jsonl")
            self.assertEqual(self.run_trace(temp / "other.jsonl", "--shard", "2/3", "--temperature", "0.7"), 0)
            with self.assertRaisesRegex(ValueError, "differ beyond the shard"):
                research.merge_shards([*shards[:2], temp / "other.jsonl"], temp / "mixed.jsonl")


if __name__ == "__main__":
    unittest.main()
