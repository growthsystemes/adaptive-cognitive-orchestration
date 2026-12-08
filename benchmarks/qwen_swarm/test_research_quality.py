import json
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import research
import research_data as data
from research_graph import graph_issues, invocation_signature, patch_graph, reference_view
from research_quality import facts_from_reply
from research_scores import musique_prediction, musique_score, taskbench_prediction
from research_workbench import Workbench, WorkbenchLimits


def usage(cap):
    return dict(input_tokens=20, output_tokens=min(10, cap), finish="stop")


def tagged(label, payload):
    return f"{label}: {json.dumps(payload)}"


class QualityTests(unittest.TestCase):
    def graph(self):
        return dict(task_steps=["Find A", "Find B", "Use B"],
                    nodes=[dict(id="a", tool="find", arguments=["A"]),
                           dict(id="b", tool="find", arguments=["B"]),
                           dict(id="c", tool="use", arguments=[{"source_node": "b"}])],
                    edges=[dict(source="b", target="c")])

    def test_graph_distinguishes_invocations_and_only_applies_allowed_patches(self):
        graph = self.graph()
        self.assertEqual(graph_issues(graph, ("find", "use")), [])
        self.assertEqual(reference_view(graph)["task_nodes"][-1]["arguments"], ["<node-1>"])
        revised = patch_graph(graph, [
            dict(op="replace", path="/edges/0", value=dict(source="a", target="c")),
            dict(op="replace", path="/nodes/c/arguments", value=[dict(source_node="a")]),
        ])
        self.assertNotEqual(invocation_signature(revised), invocation_signature(graph))
        self.assertEqual(graph_issues(revised), [])
        self.assertIsNone(patch_graph(graph, [dict(op="replace", path="/nodes/a/tool", value="use")]))
        self.assertEqual(graph["edges"], [dict(source="b", target="c")])
        self.assertTrue(graph_issues(dict(graph, edges=[])))

    def test_typed_graph_normalizes_legacy_endpoints_without_guessing_repeated_tools(self):
        graph = self.graph()
        graph["edges"] = [dict(source="<node-1>", target="use")]
        predicted = taskbench_prediction(graph, named=False, tool_ids=("find", "use"), quality=True)
        self.assertEqual(predicted["invocation_graph"]["edges"], [dict(source="b", target="c")])
        self.assertEqual(predicted["task_links"], [dict(source="find", target="use")])
        self.assertEqual(graph["edges"], [dict(source="<node-1>", target="use")])
        graph["edges"] = [dict(source="find", target="use")]
        self.assertIsNone(taskbench_prediction(graph, named=False, tool_ids=("find", "use"), quality=True))

    def test_graph_validator_repairs_observable_dependencies_without_more_inference(self):
        graph = self.graph()
        gold = reference_view(graph)
        graph["edges"] = []
        case = data.Case("graph", "g", "huggingface/dag", "Public request", gold,
                         setup={"tool_ids": ["find", "use"]})
        complete = Mock(return_value=(tagged("FINAL", graph), usage(400)))
        row = research.evaluate(case, "taskbench", "graph-validator", 42, 400, complete, quality_contracts=True)
        self.assertTrue(row["correct"])
        self.assertTrue(row["steps"][0]["deterministic_repair"])
        complete.assert_called_once()

    def qa(self):
        return data.Case("qa", "g", "2hop/chain", "Public question", dict(
            answerable=True, answers=["Paris (Texas)", "PRIVATE-GOLD"], support=[1]),
            context="\n[1] Public passage\nThe location is Paris (Texas).",
            setup={"paragraphs":[dict(id=1, title="Public passage", text="The location is Paris (Texas).")]})

    def test_musique_exact_qualifiers_and_public_passage_ids(self):
        answer = dict(answerable=True, answer="Paris (Texas)", supporting_paragraph_ids=[1])
        self.assertEqual(musique_prediction(answer, paragraph_ids={1}, quality=True)["answer"], "Paris (Texas)")
        self.assertIsNone(musique_prediction(answer, paragraph_ids={0}, quality=True))
        self.assertIsNone(musique_prediction(dict(answer, supporting_paragraph_ids=[1, 1]), quality=True))
        self.assertIsNone(musique_prediction(dict(answer, answerable=False), quality=True))

    def test_short_answer_keeps_qualifiers_and_diagnostics_do_not_replace_exact(self):
        gold = self.qa().gold
        value = dict(answerable=True, answer="Paris (Texas)", explanation="Texas", supporting_paragraph_ids=[1])
        prediction = musique_prediction(value, paragraph_ids={1}, quality=True)
        self.assertEqual(prediction["answer"], "Paris (Texas)")
        correct, metrics = musique_score(prediction, gold, format_diagnostics=True)
        self.assertTrue(correct)
        self.assertEqual(metrics["diagnostic_prefix_answer_em"], 0)
        self.assertEqual(metrics["diagnostic_answer_note"], 1)

        value = dict(value, answer="Paris (Texas) — Explanation: The passage specifies the state.",
                     explanation="The passage specifies the state.")
        prediction = musique_prediction(value, paragraph_ids={1}, quality=True)
        self.assertEqual(prediction["answer"], "Paris (Texas)")
        value = dict(value, answer="Paris (Texas) — The passage specifies the state.")
        prediction = musique_prediction(value, paragraph_ids={1}, quality=True)
        self.assertEqual(prediction["answer"], value["answer"])

    def test_workbench_write_reviews_do_not_consume_actor_turns(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "write tool"
        work.reset = Mock()
        work.write_tools = {"write"}
        work.dispatch = Mock(side_effect=lambda call: (call, "saved"))
        calls = [{"name": "write", "args": {"id": target}} for target in ("first", "second")]
        approved = 'REVIEW: {"approved":true,"reason":"Requested write"}'
        replies = iter([tagged("CALL", calls[0]), approved, tagged("CALL", calls[1]), approved, 'FINAL: "Done"'])

        def complete(prompt, cap, seed):
            if seed == 102:
                self.assertIn("confirmed result or remaining work", prompt)
            return next(replies), usage(cap)

        task = research.Prompt("workbench", "Request", "Request", False)
        session = research.PublicSession(task, complete, 0)
        result = work.run(session, 8192, verify_writes=True, limits=WorkbenchLimits(
            agent_turns=3, verification_calls=2))
        self.assertEqual(result, dict(final="Done", actions=calls))
        self.assertEqual([step["role"] for step in session.steps],
                         ["tool-agent","write-verifier","tool-agent","write-verifier","tool-agent"])

    def test_shared_reviews_use_one_draft_and_same_budget_per_arm(self):
        received = []
        def complete(prompt, cap, seed):
            received.append((prompt, cap, seed))
            self.assertNotIn("PRIVATE-GOLD", prompt)
            if "Shared draft:" in prompt:
                self.assertIn('draft\"', prompt)
                return tagged("REVIEW", {"issues":["Check the exact location"]}), usage(cap)
            answer = "Paris (Texas)" if "Correct this draft" in prompt else "draft"
            return tagged("FINAL", dict(answerable=True, answer=answer, supporting_paragraph_ids=[1])), usage(cap)

        row = research.evaluate(self.qa(), "musique-ans", "shared-review", 42, 900, complete, quality_contracts=True)
        self.assertEqual(len(received), 7)
        self.assertFalse(row["alternatives"]["draft"]["correct"])
        for review in ("self", "generic", "specialist"):
            alt = row["alternatives"][review]
            self.assertTrue(alt["correct"])
            self.assertEqual(alt["step_indices"][0], 0)
            self.assertEqual(sum(row["steps"][index]["cap"] for index in alt["step_indices"]), 900)

    def test_shared_aggregation_reuses_candidates_and_keeps_oracle_offline(self):
        def complete(prompt, cap, seed):
            self.assertNotIn("PRIVATE-GOLD", prompt)
            if "End with INDEX:" in prompt:
                return "INDEX: 2", usage(cap)
            answer = "wrong" if seed in (43, 44) else "Paris (Texas)"
            return tagged("FINAL", dict(answerable=True, answer=answer, supporting_paragraph_ids=[1])), usage(cap)

        row = research.evaluate(self.qa(), "musique-ans", "shared-aggregation", 42, 900, complete,
                                quality_contracts=True)
        self.assertEqual([step["role"] for step in row["steps"]].count("candidate"), 3)
        self.assertFalse(row["alternatives"]["vote"]["correct"])
        self.assertTrue(row["alternatives"]["selector"]["correct"])
        self.assertTrue(row["alternatives"]["oracle_diagnostic"]["correct"])

    def test_evidence_first_checks_quote_and_waits_for_prerequisite(self):
        call_log = []
        fact = dict(subject="Location", relation="is", object="Paris (Texas)", source_paragraph_id=1,
                    evidence_span="The location is Paris (Texas).")
        self.assertEqual(facts_from_reply([dict(fact, evidence_span="Invented")], self.qa().setup["paragraphs"]), [])

        def complete(prompt, cap, seed):
            call_log.append(seed)
            self.assertNotIn("PRIVATE-GOLD", prompt)
            if seed == 42:
                return tagged("PLAN", [dict(task="Locate city", depends_on=[]),
                                       dict(task="Find exact place", depends_on=[0])]), usage(cap)
            if seed == 53:
                self.assertIn('"relation": "is"', prompt)
            if seed in (52, 53):
                return tagged("FINAL", [fact]), usage(cap)
            return tagged("FINAL", dict(answerable=True, answer="Paris (Texas)", supporting_paragraph_ids=[1])), usage(cap)

        row = research.evaluate(self.qa(), "musique-ans", "evidence-first", 42, 800, complete, quality_contracts=True)
        self.assertTrue(row["correct"])
        self.assertEqual(call_log, [42, 52, 53, 62])
        self.assertLessEqual(sum(step["cap"] for step in row["steps"]), 800)

    def test_transactional_confirms_targets_after_one_review_and_reserves_closure(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "delete_event"
        work.reset = Mock()
        name = "calendar.delete_event"
        work.write_tools = {name}
        work.tools = {name: SimpleNamespace(func=lambda event_id: None)}
        targets = {"a": "event a", "b": "event b"}
        work.target_snapshot = lambda call: targets.get(call["args"].get("event_id"))

        def dispatch(call):
            targets.pop(call["args"]["event_id"])
            return call, "Event deleted successfully."
        work.dispatch = Mock(side_effect=dispatch)
        calls = [{"name":name, "args":{"event_id":target}} for target in ("a", "b")]
        replies = iter([tagged("CALL", {"batch": calls}), 'REVIEW: {"approved":true,"reason":"Both requested"}',
                        'FINAL: "Both deleted"'])

        def complete(prompt, cap, seed):
            if seed == 101:
                self.assertIn("confirmed result or remaining work", prompt)
            return next(replies), usage(cap)

        task = research.Prompt("workbench", "Request", "Request", False)
        session = research.PublicSession(task, complete, 0)
        outcome = work.run(session, 2048, verify_writes=True, guard="transactional", max_calls=3,
                           limits=WorkbenchLimits(agent_turns=2, verification_calls=1))
        self.assertEqual(outcome, dict(final="Both deleted", actions=calls))
        self.assertEqual([step["role"] for step in session.steps], ["tool-agent", "batch-verifier", "tool-agent"])
        self.assertIsNone(work.independent_deletions(calls))


    def test_parallel_trials_overlap_and_resume_in_seeded_order(self):
        cases = [data.Case(str(i), str(i), "2hop/chain", f"Public question {i}", dict(
            answerable=True, answers=["Paris"], support=[1])) for i in range(2)]
        both_trials = Barrier(2, timeout=5)

        def complete(prompt, cap, seed):
            both_trials.wait()
            return tagged("FINAL", dict(answerable=True, answer="Paris", support=[1])), usage(cap)

        with TemporaryDirectory() as folder:
            trace = Path(folder) / "parallel.jsonl"
            args = research.arguments(["musique-ans", "--url", "http://localhost:8000", "--out", str(trace),
                                       "--trial-workers", "2", "--arms", "solo", "--seeds", "42"])
            header = {"runtimes": ["direct"], "policy": None}
            self.assertEqual(research.run(args, cases, header, None, {"direct": complete}), 0)
            rows = [json.loads(line) for line in trace.read_text().splitlines()]
            self.assertEqual(sum(row.get("correct") is True for row in rows), 2)
            resumed = Path(folder) / "resumed.jsonl"
            again = Namespace(**(vars(args) | {"out": resumed, "resume": trace}))
            forbidden = Mock(side_effect=AssertionError("A completed trial must be replayed"))
            self.assertEqual(research.run(again, cases, header, None, {"direct": forbidden}), 0)
            self.assertEqual(resumed.read_bytes(), trace.read_bytes())

    def test_parallel_ensembles_share_one_model_limit(self):
        cases = [data.Case(str(i), str(i), "2hop/chain", f"Public question {i}", dict(
            answerable=True, answers=["Paris"], support=[1])) for i in range(2)]
        first_batch = Barrier(3, timeout=5)
        lock = Lock()
        active = invoked = high_water = 0

        def complete(prompt, cap, seed):
            nonlocal active, invoked, high_water
            with lock:
                active += 1
                invoked += 1
                first = invoked <= 3
                high_water = max(high_water, active)
            if first:
                first_batch.wait()
            with lock:
                active -= 1
            reply = 'INDEX: 0' if "End with INDEX:" in prompt else tagged(
                "FINAL", dict(answerable=True, answer="Paris", support=[1]))
            return reply, usage(cap)

        with TemporaryDirectory() as folder:
            trace = Path(folder) / "swarm.jsonl"
            args = research.arguments(["musique-ans", "--url", "http://localhost:8000", "--out", str(trace),
                                       "--trial-workers", "2", "--arms", "shared-aggregation",
                                       "--quality-contracts", "--seeds", "42"])
            header = {"runtimes": ["direct"], "policy": None}
            self.assertEqual(research.run(args, cases, header, None, {"direct": complete}), 0)
            self.assertEqual(high_water, 3)
            self.assertEqual(invoked, 10)


if __name__ == "__main__":
    unittest.main()
