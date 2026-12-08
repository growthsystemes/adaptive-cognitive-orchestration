import json
from contextlib import nullcontext
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import research
import research_data as data
from research_environments import BrowseTrial, CraftingTrial, FinanceTrial, ToolTrial
from research_external import swebench, terminalbench
from research_output import json_output, tool_output
from research_scores import musique_prediction, musique_score, taskbench_prediction, taskbench_score
from research_workbench import Workbench, WorkbenchLimits


def completion(prompt, cap, seed):
    if "End with PLAN:" in prompt:
        text = ('**PLAN:**\n```json\n[{"task": "first", "depends_on": []},\n'
                '{"task": "second", "depends_on": ["0"]}]\n```')
    elif "INDEX:" in prompt:
        text = '### INDEX: `"0"`'
    elif "Investigate this subproblem" in prompt:
        text = "Found the supporting material."
    else:
        text = 'FINAL: {"answerable": true, "answer": "The answer!", "support": [1]}'
    return text, dict(input_tokens=20, output_tokens=min(10, cap), finish="stop")


class PublicResearchTests(unittest.TestCase):
    def test_wrapped_json_and_final_text_keep_their_payload_types(self):
        self.assertEqual(json_output("**PLAN:**\n[{}]", "PLAN"), [{}])
        self.assertEqual(json_output("### PLAN\n[{}]", "PLAN"), [{}])
        self.assertEqual(json_output('### REVIEW\n{"approved": false}', "REVIEW"), {"approved": False})
        self.assertEqual(json_output('```json\nFINAL: {"x": 1}\n```', "FINAL"), {"x": 1})
        self.assertEqual(json_output("Final: ```json\n[true]\n```", "FINAL"), [True])
        self.assertEqual(json_output(" ```json\n[true]\n```", "FINAL"), [True])
        self.assertEqual(json_output("PLAN: [{}]\n\nHere is why.", "PLAN"), [{}])
        self.assertIsNone(json_output("PLAN: [{}] extra", "PLAN"))
        self.assertIsNone(json_output("FINAL: prose", "FINAL"))
        self.assertIsNone(json_output("PLAN: [{}]\nPLAN: [", "PLAN"))
        self.assertEqual(tool_output('**Final Answer:**\n20%\nCALL: {"name": "search", "args": {}}'),
                         ("FINAL", "20%"))
        self.assertEqual(tool_output('CALL: ```json\n{"name": "search", "args": {}}\n```'),
                         ("CALL", {"name": "search", "args": {}}))
        self.assertEqual(tool_output('CALL: search_documents\n{"query": "work hours"}'),
                         ("CALL", {"name": "search_documents", "args": {"query": "work hours"}}))
        self.assertEqual(tool_output('CALL: calendar.search_events({"query": "meeting"})'),
                         ("CALL", {"name": "calendar.search_events", "args": {"query": "meeting"}}))
        self.assertEqual(tool_output('CALL: search_documents(query="work hours")'), (None, None))
        self.assertEqual(tool_output('CALL: search_documents({"query": "x"}).other()'), (None, None))
        self.assertEqual(tool_output('FINAL: "20%"', allow_plain_final=False), ("FINAL", "20%"))
        self.assertEqual(tool_output("FINAL: 20%", allow_plain_final=False), (None, None))
        self.assertEqual(tool_output("20%."), (None, None))
        self.assertEqual(tool_output('FINAL: "20%'), (None, None))
        invalid_plan = [{"task": "first", "depends_on": []}, {"task": "second", "depends_on": ["1"]}]
        self.assertIsNone(research.parse_plan("PLAN: " + json.dumps(invalid_plan)))

    def test_tool_turn_repairs_once_without_dispatching_a_malformed_reply(self):
        task = research.Prompt("finance-agent", "Question", "Question", False)
        tool = unittest.mock.Mock(return_value="tool observation")
        broadcasts = ['CALL: {"name": "lookup", "args": {}}', "The answer is 20%.", "FINAL: 20%."]

        def finish(prompt, cap, seed):
            if len(broadcasts) == 1:
                self.assertIn("Reformat the previous reply", prompt)
                self.assertIn("The answer is 20%.", prompt)
            return broadcasts.pop(0), dict(input_tokens=20, output_tokens=10, finish="stop")

        session = research.PublicSession(task, finish, 42)
        result = ToolTrial("Use test tools", {"lookup": tool}).run(session, 100, False, "")
        self.assertEqual(result["final"], "20%.")
        self.assertEqual(result["tool_calls"], 1)
        tool.assert_called_once_with()
        self.assertTrue(session.steps[1]["format_error"])

        def invalid(prompt, cap, seed):
            return "Still untagged.", dict(input_tokens=20, output_tokens=10, finish="stop")

        session = research.PublicSession(task, invalid, 42)
        result = ToolTrial("Use test tools", {"lookup": tool}).run(session, 100, False, "")
        self.assertIsNone(result["final"])
        self.assertEqual(len(session.steps), 2)
        tool.assert_called_once_with()

    def test_graph_width_and_non_leaking_swarm(self):
        graph = data.graph_features([0, 1, 2, 3], [(0, 1), (1, 2), (0, 3)])
        self.assertEqual((graph["shape"], graph["width"], graph["depth"]), ("dag", 2, 3))
        case = data.Case("qa", "pair", "2hop/chain", "Public prompt",
                         dict(answerable=True, answers=["answer", "PRIVATE-GOLD"], support=[1]),
                         dict(private_value="PRIVATE-GRAPH"))

        def guarded(prompt, cap, seed):
            self.assertNotIn("PRIVATE-", prompt)
            return completion(prompt, cap, seed)

        for arm in research.ARMS:
            if any(arm in arms for arms in research.quality.QUALITY_ARMS.values()):
                continue
            row = research.evaluate(case, "musique-ans", arm, 42, 250, guarded)
            self.assertTrue(row["correct"], arm)
            self.assertLessEqual(sum(step["cap"] for step in row["steps"]), 250)
        dag = research.evaluate(case, "musique-ans", "dag", 42, 250, guarded)
        self.assertEqual([s["role"] for s in dag["steps"]], ["planner", "worker", "worker", "final"])

    def test_vote_selector_and_synthesis_use_matched_candidates(self):
        case = data.Case("qa", "pair", "2hop/chain", "Public prompt",
                         dict(answerable=True, answers=["right"], support=[1]))
        traces = {}
        for arm in ("best-of-n", "vote", "swarm"):
            calls = []

            def complete(prompt, cap, seed):
                if 43 <= seed <= 45:
                    calls.append((prompt, cap, seed))
                if "Choose an existing proposal" in prompt:
                    return "INDEX: 0", dict(input_tokens=20, output_tokens=10, finish="stop")
                answer = "right" if seed in (43, 72) else "wrong"
                if seed == 45:
                    answer = "The wrong!"
                return "FINAL: " + json.dumps(dict(answerable=True, answer=answer, support=[1])), {
                    "input_tokens": 20, "output_tokens": 10, "finish": "stop",
                }

            row = research.evaluate(case, "musique-ans", arm, 42, 251, complete)
            traces[arm] = sorted(calls, key=lambda call: call[2])
            self.assertEqual([item["correct"] for item in row["candidates"]], [True, False, False])
            self.assertEqual(row["metrics"]["candidate_oracle"], 1)
            self.assertEqual(row["metrics"]["candidate_loss"], int(arm == "vote"))
            self.assertEqual(row["correct"], arm != "vote")
            self.assertEqual(len(row["steps"]), 3 if arm == "vote" else 4)
        self.assertEqual(traces["best-of-n"], traces["vote"])
        self.assertEqual(traces["best-of-n"], traces["swarm"])

    def test_solver_verifier_skips_unnecessary_correction_and_preserves_a_valid_draft(self):
        case = data.Case("qa", "pair", "2hop/chain", "Public prompt",
                         dict(answerable=True, answers=["right"], support=[1]))
        right = 'FINAL: {"answerable": true, "answer": "right", "support": [1]}'
        wrong = right.replace('"right"', '"wrong"')
        for draft, review, revised, calls, gain in (
            (right, '**REVIEW:** {"issues": []}', "", 2, 0),
            (right, 'REVIEW: {"issues": ["Check the passage"]}', "malformed", 3, 0),
            (wrong, 'REVIEW: {"issues": ["Wrong entity"]}', right, 3, 1),
        ):
            with self.subTest(draft=draft, review=review):
                def complete(prompt, cap, seed):
                    outputs = {42: draft, 52: review, 62: revised}
                    return outputs[seed], dict(input_tokens=20, output_tokens=10, finish="stop")

                row = research.evaluate(case, "musique-ans", "verifier", 42, 250, complete)
                self.assertTrue(row["correct"])
                self.assertEqual(len(row["steps"]), calls)
                self.assertEqual(row["metrics"]["candidate_gain"], gain)

    def test_workbench_verifies_writes_before_dispatch_and_retries_with_feedback(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "lookup, write"
        work.write_tools = {"write"}
        work.reset = Mock()
        work.dispatch = Mock(side_effect=lambda call: (call, "observation"))
        writes = ['CALL: {"name": "write", "args": {"id": "%s"}}' % target
                  for target in ("wrong", "unknown", "right")]
        replies = iter([
            'CALL: {"name": "lookup", "args": {}}', writes[0],
            'REVIEW: {"approved": false, "reason": "Wrong target"}', writes[1], "Malformed review",
            writes[2], 'REVIEW: {"approved": true, "reason": "Requested target"}', 'FINAL: "Done"',
        ])

        def complete(prompt, cap, seed):
            if seed == 102:
                self.assertIn("Write rejected before execution: Wrong target", prompt)
            self.assertNotIn("PRIVATE-GOLD", prompt)
            return next(replies), dict(input_tokens=20, output_tokens=10, finish="stop")

        session = research.PublicSession(research.Prompt("workbench", "Public task", "Public task", False), complete, 0)
        result = work.run(session, 100, verify_writes=True)
        self.assertEqual(result["final"], "Done")
        self.assertEqual(result["actions"], [dict(name="lookup", args={}), dict(name="write", args={"id": "right"})])
        self.assertEqual(work.dispatch.call_count, 2)
        self.assertEqual(work.reset.call_count, 2)
        self.assertEqual([step["write_review"]["approved"] for step in session.steps if "write_review" in step],
                         [False, False, True])
        self.assertEqual([step["cap"] for step in session.steps], list(range(100, 20, -10)))

        writer = Mock(return_value=(writes[0], dict(input_tokens=20, output_tokens=10, finish="stop")))
        capped = research.PublicSession(session.task, writer, 0)
        work.dispatch.reset_mock()
        self.assertEqual(work.run(capped, 100, verify_writes=True, max_calls=1),
                         dict(final=None, actions=[], stop_reason="call_limit"))
        writer.assert_called_once()
        work.dispatch.assert_not_called()

    def test_workbench_ensembles_select_once_per_turn_and_account_for_every_proposal(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "write(id, label)"
        work.tools = {"write": Mock(func=lambda id, label: None)}
        work.reset = Mock()
        work.dispatch = Mock(return_value=("executed", "unique observation"))
        case = data.Case("work", "group", "email", "Update the label", {"actions": ["private-gold"]})
        work.score = lambda answer, gold: (answer["final"] == "Done", {})
        # Equivalent arguments in different orders must vote together.
        replies = ['CALL: {"name":"write","args":{"id":"other","label":"A"}}',
                   'CALL: {"name":"write","args":{"label":"A","id":"target"}}',
                   'CALL: {"args":{"id":"target","label":"A"},"name":"write"}']
        for arm, synthesis, target, fallback in (
            ("vote", None, "target", False),
            ("swarm", replies[0], "other", False),
            ("swarm", 'CALL: {"name":"unknown","args":{}}', "target", True),
        ):
            with self.subTest(arm=arm, synthesis=synthesis):
                work.dispatch.reset_mock()

                def complete(prompt, cap, seed):
                    self.assertNotIn("private-gold", prompt)
                    offset = seed - 42 - 1000
                    if offset >= 4:
                        self.assertIn("unique observation", prompt)
                        text = 'FINAL: "Done"'
                    elif offset == 3:
                        self.assertIn("Independent proposed directives:", prompt)
                        text = synthesis
                    else:
                        text = replies[offset]
                    return text, dict(input_tokens=20, output_tokens=10, finish="stop")

                row = research.evaluate(case, "workbench", arm, 42, 5000, complete, work,
                                        workbench_limits=WorkbenchLimits(agent_turns=2))
                self.assertTrue(row["correct"], row)
                work.dispatch.assert_called_once_with({"name": "write", "args": {"id": target, "label": "A"}})
                calls = 3 if arm == "vote" else 4
                self.assertEqual(len(row["steps"]), 2 * calls)
                self.assertEqual((row["input_tokens"], row["output_tokens"]), (40 * calls, 20 * calls))
                for turn in (1, 2):
                    steps = [s for s in row["steps"] if s["workbench_turn"] == turn]
                    self.assertEqual(sum(bool(s.get("selected_action")) for s in steps), 1)
                    self.assertEqual([s["offset"] for s in steps[:3]], [1000 + (turn - 1) * 4 + i for i in range(3)])
                if fallback:
                    self.assertFalse(row["steps"][3]["valid_output"])
                    self.assertTrue(row["steps"][1]["selected_action"])

    def test_workbench_vote_tie_and_invalid_proposals(self):
        work = Workbench.__new__(Workbench)
        work.catalog, work.tools = "", {}
        work.reset, work.dispatch = Mock(), Mock()
        task = research.Prompt("workbench", "Request", "Request", False)
        for replies, expected in (
            (["invalid", 'FINAL: "first valid"', 'FINAL: "second valid"'], "first valid"),
            (['CALL: {"name":"unknown","args":{}}'] * 3, None),
        ):
            def complete(prompt, cap, seed):
                return replies[(seed - 1042) % 4], dict(input_tokens=2, output_tokens=1, finish="stop")

            session = research.PublicSession(task, complete, 42)
            result = work.run(session, 5000, limits=WorkbenchLimits(agent_turns=3), ensemble="vote")
            self.assertEqual(result["final"], expected)
            self.assertEqual(len(session.steps), 3 if expected else 6)
            work.dispatch.assert_not_called()

    def test_workbench_ensemble_bounds_and_failures(self):
        work = Workbench.__new__(Workbench)
        work.reset, work.dispatch = Mock(), Mock()
        work.catalog = "write(id)"
        work.tools = {"write": Mock(func=lambda id: None)}
        task = research.Prompt("workbench", "Request", "Request", False)
        for arm, calls in (("vote", 3), ("swarm", 4)):
            def complete(prompt, cap, seed):
                return 'CALL: {"name":"write","args":{"id":"x"}}', dict(
                    input_tokens=2, output_tokens=cap, finish="stop")

            session = research.PublicSession(task, complete, 42)
            limits = WorkbenchLimits(agent_turns=20)
            answer = work.run(session, 200, max_calls=calls-1, limits=limits, ensemble=arm)
            self.assertEqual(answer["stop_reason"], "call_limit")
            self.assertFalse(session.steps)
            # Forced closure rejects CALLs even from the coordinator.
            answer = work.run(session, 201, max_calls=calls, limits=limits, ensemble=arm)
            self.assertIsNone(answer["final"])
            self.assertEqual(len(session.steps), calls)
            self.assertLessEqual(sum(s["cap"] for s in session.steps), 201)
            work.dispatch.assert_not_called()

            def interrupted(prompt, cap, seed):
                if seed == 1043:
                    raise RuntimeError("interrupted candidate")
                return complete(prompt, cap, seed)

            session = research.PublicSession(task, interrupted, 42)
            answer = work.run(session, 5000, limits=limits, ensemble=arm)
            self.assertIsNone(answer["final"])
            self.assertEqual(len(session.steps), 3)
            self.assertIn("error", session.steps[1])
            work.dispatch.assert_not_called()

    def test_workbench_reuses_rejection_until_new_tool_evidence(self):
        work = Workbench.__new__(Workbench)
        work.catalog = "lookup, write"
        work.write_tools = {"write"}
        work.reset = Mock()
        work.dispatch = Mock(side_effect=lambda call: (call, "observation"))
        write = 'CALL: {"name": "write", "args": {"id": "target"}}'
        lookup = 'CALL: {"name": "lookup", "args": {}}'
        repeated = 'CALL: {"args": {"id": "target"}, "name": "write", "comment": "Try again."}'
        outputs = iter([write, 'REVIEW: {"approved": false, "reason": "Look up the target first."}',
                        repeated, lookup, write, 'REVIEW: {"approved": true, "reason": "Target confirmed."}',
                        'FINAL: "Done"'])

        def complete(prompt, cap, seed):
            return next(outputs), dict(input_tokens=20, output_tokens=10, finish="stop")

        task = research.Prompt("workbench", "Request", "Request", False)
        session = research.PublicSession(task, complete, 0)
        result = work.run(session, 10000, verify_writes=True)
        self.assertEqual(result["final"], "Done")
        self.assertEqual(work.dispatch.call_count, 2)
        self.assertEqual([s["cap"] for s in session.steps if s["role"] == "write-verifier"], [2048, 2048])
        self.assertEqual(sum(bool(s.get("repeated_blocked_write")) for s in session.steps), 1)

    def test_taskbench_parameter_references_follow_tool_when_reordered(self):
        def plan(nodes, arg):
            return dict(task_nodes=[dict(task=node, arguments=[arg] if node == "b" else ["input"])
                                    for node in nodes], task_links=[dict(source="a", target="b")],
                        task_steps=["Run a and b."])

        gold = plan(["a", "b"], "<node-0>")
        self.assertTrue(taskbench_score(plan(["b", "a"], "<node-1>"), gold)[0])
        self.assertFalse(taskbench_score(plan(["b", "a"], "<node-0>"), gold)[0])
        task = research.Prompt("taskbench", "Public prompt", "Public prompt", False)
        candidate = plan(["b", "a"], "<node-1>")
        self.assertEqual(research.PublicSession(task, completion, 0).vote([
            plan(["b", "a"], "<node-0>"), candidate, gold,
        ]), candidate)
        candidate["task_nodes"][0]["arguments"] = [{"name": [], "value": "input"}]
        self.assertIsNone(taskbench_prediction(candidate, named=False))

    def test_taskbench_uses_catalog_arity_to_normalize_single_input_tools(self):
        prediction = dict(task_steps=["Run the tools."], task_links=[], task_nodes=[
            dict(task="Downloader", arguments={"url": "https://example.com/video"}),
            dict(task="Combine", arguments={"first": "a", "second": "b"}),
        ])
        normalized = taskbench_prediction(prediction, named=False, positional_single_inputs=("Downloader",))
        self.assertEqual(normalized["task_nodes"][0]["arguments"], ["https://example.com/video"])
        self.assertEqual(normalized["task_nodes"][1], prediction["task_nodes"][1])
        self.assertEqual(taskbench_prediction(prediction, named=True, positional_single_inputs=("Downloader",)),
                         prediction)
        self.assertIsInstance(prediction["task_nodes"][0]["arguments"], dict)

    def test_full_splits_keep_pairs_and_invalid_reply_is_not_abstention(self):
        groups = [f"q{i}" for i in range(60)]
        cases = [data.Case(f"{group}/{answerable}", group, "3hop/dag", "Question",
                           dict(answerable=answerable, answers=["answer"], support=[1]))
                 for group in groups for answerable in (True, False)]
        development, holdout = (data.select(cases, split, 3, 42) for split in ("dev", "holdout"))
        self.assertEqual((len(development), len(holdout)), (6, 6))
        self.assertFalse({x.group for x in development} & {x.group for x in holdout})
        self.assertFalse(musique_score(None, cases[1].gold)[0])
        rows = [research.evaluate(c, "musique-full", "solo", 42, 250, completion) for c in cases[:2]]
        result = next(research.summaries(rows, "musique-full", ["solo"]))
        self.assertEqual(result["metrics"]["answer_f1"], 1)
        self.assertEqual(result["metrics"]["group_answer_f1"], 0)

    def test_musique_removes_only_a_non_numeric_note_from_temporal_answers(self):
        prediction = dict(answerable=True, answer="2013 (Silver level)", support=[5, 11, 15, 18])
        normalized = musique_prediction(prediction, "When was the award given?")
        self.assertEqual(normalized, dict(prediction, answer="2013"))
        self.assertEqual(musique_prediction(prediction, "What is the award?"), prediction)
        date_range = dict(prediction, answer="2013 (and 2014)")
        self.assertEqual(musique_prediction(date_range, "When was the award given?"), date_range)
        self.assertEqual(prediction["answer"], "2013 (Silver level)")

    def test_workbench_case_limit_spreads_selection_across_templates(self):
        cases = [data.Case(f"{domain}/{template}/{i}", f"{domain}/{template}", domain, "Request", {})
                 for domain in ("calendar", "email") for template in range(3) for i in range(4)]
        selected = data.select(cases, "all", None, 42, case_limit=7)
        self.assertEqual(len(selected), 7)
        self.assertEqual(len({case.group for case in selected[:6]}), 6)
        self.assertEqual(len(data.select(cases, "all", 2, 42)), 8)

    def test_cli_writes_and_resumes_paired_trace_with_learned_router(self):
        cases = {split: [data.Case(split, split, "2hop/chain", "Public prompt",
                                  dict(answerable=True, answers=["answer"], support=[1]))]
                 for split in ("dev", "holdout")}
        with TemporaryDirectory() as temp:
            dev, first, partial, resumed = (Path(temp) / name for name in
                                            ("dev.jsonl", "first.jsonl", "partial.jsonl", "resumed.jsonl"))
            base = ["musique-ans", "--url", "http://localhost:8000/v1", "--seeds", "42",
                    "--arms", "solo", "dag", "adaptive"]
            with (patch.object(data, "fingerprint", return_value={}),
                  patch.object(data, "load", side_effect=lambda cache, dataset, split, limit, seed, **_: cases[split]),
                  patch.object(research.bench, "Qwen", return_value=completion) as model):
                self.assertEqual(research.main([*base, "--split", "dev", "--out", str(dev)]), 0)
                holdout = [*base, "--router-dev", str(dev)]
                self.assertEqual(research.main([*holdout, "--out", str(first)]), 0)
                partial.write_bytes(first.read_bytes() + b'{"type": "sum')
                self.assertEqual(research.main([*holdout, "--out", str(resumed), "--resume", str(partial)]), 0)
                self.assertEqual(model.call_count, 3)
            self.assertEqual(first.read_bytes(), resumed.read_bytes())
            header = json.loads(first.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(set(header["policy"]["runtimes"]["direct"]["models"]), {"solo", "dag"})

    def test_paired_runtime_preserves_same_cases_and_seeds(self):
        case = data.Case("qa", "pair", "2hop/chain", "Public prompt",
                         dict(answerable=True, answers=["answer"], support=[1]))
        with TemporaryDirectory() as temp:
            path = Path(temp) / "trace.jsonl"
            with (patch.object(data, "fingerprint", return_value={}),
                  patch.object(data, "load", return_value=[case]),
                  patch.object(research.bench, "Qwen", return_value=completion),
                  patch.object(research.bench, "hermes_runtime", return_value=nullcontext(completion))):
                result = research.main(["musique-ans", "--out", str(path), "--seeds", "42",
                                        "--arms", "solo", "--runtime", "both", "--url", "http://localhost:8000/v1"])
            self.assertEqual(result, 0)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(rows[0]["trials"], 2)
            self.assertEqual({(r["case"], r["seed"], r["runtime"]) for r in rows if r["type"] == "trial"},
                             {("qa", 42, "direct"), ("qa", 42, "hermes")})
            hermes = next(r for r in rows if r["type"] == "summary" and r["runtime"] == "hermes")
            self.assertEqual(hermes["vs_direct"]["pairs"], 1)

    def test_cli_writes_paired_deltas_and_offline_oracle_against_fixed_arm(self):
        cases = [data.Case(name, name, "2hop/chain", name,
                           dict(answerable=True, answers=["right"], support=[1]))
                 for name in ("first", "second")]

        def complete(prompt, cap, seed):
            answer = "right" if (seed == 42) == ("first" in prompt) else "wrong"
            return "FINAL: " + json.dumps(dict(answerable=True, answer=answer, support=[1])), {
                "input_tokens": 20, "output_tokens": 10, "finish": "stop",
            }

        with TemporaryDirectory() as temp:
            path = Path(temp) / "trace.jsonl"
            with (patch.object(data, "fingerprint", return_value={}),
                  patch.object(data, "load", return_value=cases),
                  patch.object(research.bench, "Qwen", return_value=complete)):
                self.assertEqual(research.main([
                    "musique-ans", "--out", str(path), "--seeds", "42", "--arms", "solo", "vote",
                    "--reference-arm", "vote", "--url", "http://localhost:8000/v1",
                ]), 0)
            header, *rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(header["reference_arm"], "vote")
            solo = next(r for r in rows if r["type"] == "summary" and r["condition"] == "solo")
            self.assertEqual(solo["vs_reference"]["wins"], 1)
            self.assertEqual(solo["vs_reference"]["losses"], 1)
            self.assertEqual(solo["metric_deltas_vs_reference"]["answer_f1"], dict(pairs=2, delta=0))
            oracle = next(r for r in rows if r["type"] == "oracle")
            self.assertEqual((oracle["n"], oracle["correct"], oracle["headroom_pp"]), (2, 2, 50))
            self.assertEqual(oracle["vs_reference"]["wins"], 1)

    def test_browse_and_finance_tool_contract(self):
        with sqlite3.connect(":memory:") as database:
            database.executescript(
                "CREATE TABLE documents (docid TEXT PRIMARY KEY, text TEXT, url TEXT);"
                "CREATE VIRTUAL TABLE search USING fts5(text, content='documents', tokenize='porter');")
            database.execute("INSERT INTO documents VALUES (?, ?, ?)", ("1", "An orbital observatory. " * 400, ""))
            database.execute("INSERT INTO search(search) VALUES ('rebuild')")
            tools = BrowseTrial(database)
            self.assertEqual(tools.search('observatories " OR /').pop()["docid"], "1")
            first = tools.retrieve("1")
            second = tools.retrieve("1", first["next_offset"])
            self.assertEqual(len(first["text"]), 6000)
            self.assertIsNone(second["next_offset"])
        finance = FinanceTrial("test-key", 1)
        self.assertEqual(finance.calculate("divide", 16, 8), 2)
        self.assertRaises(ValueError, finance.calculate, "power", 2, 1000)

    def test_plancraft_invalid_slots_are_tool_feedback(self):
        trial = CraftingTrial.__new__(CraftingTrial)
        trial.tools = {"move": trial.move, "smelt": trial.smelt}
        invalid = [("smelt", 10, 0), ("smelt", 0, 10), ("move", 0, 0),
                   ("move", 1, 0), ("move", 2, 2)]
        for name, source, destination in invalid:
            with self.subTest(name=name, source=source, destination=destination):
                call = dict(name=name, args=dict(slot_from=source, slot_to=destination, quantity=1))
                self.assertTrue(trial.dispatch(call).startswith("Tool error: "))

    def test_import_only_reads_official_verdicts(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            swe = parent / "results.json"
            swe.write_text(json.dumps(dict(total_instances=3, resolved_ids=["success"], error_ids=["error"],
                                           empty_patch_ids=["no-patch"])), encoding="utf-8")
            self.assertEqual({row["verdict"] for row in swebench(swe)}, {"resolved", "error", "empty_patch"})
            trial = parent / "sample"
            trial.mkdir()
            (trial / "result.json").write_text(json.dumps(dict(task_name="sample", trial_name="sample__run",
                                                              verifier_result=dict(rewards=dict(reward=1)))),
                                               encoding="utf-8")
            self.assertEqual(next(terminalbench(parent))["score"], 1)


if __name__ == "__main__":
    unittest.main()
