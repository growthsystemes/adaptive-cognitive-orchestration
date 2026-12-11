"""Use the pinned WorkBench tools and evaluator against local synthetic state."""

from collections import Counter
from contextlib import chdir, contextmanager
from dataclasses import dataclass
import inspect
import json
import sys

from research_output import TOOL_FORMAT, json_output, repair_tool_output, tool_output

DEFAULT_REVIEW_TOKENS = 2048
CLOSURE_TOKENS = 256
DEFAULT_TURN_TOKENS = 1024
RESAMPLE_SEED_STRIDE = 10_000
TRUNCATION_RECOVERIES = ("reformat", "resample")
# First line of the task instructions. "synthetic" is the December 2026 wording; "neutral" drops the words
# that tell the model it acts in a synthetic workspace, and changes nothing else.
FRAMINGS = {"synthetic": "Complete the requested task in the synthetic workspace.\n",
            "neutral": "Complete the requested task.\n"}
DELETIONS = {
    "calendar.delete_event": ("calendar_events", "event_id"),
    "email.delete_email": ("emails", "email_id"),
    "project_management.delete_task": ("project_tasks", "task_id"),
    "customer_relationship_manager.delete_customer": ("crm_data", "customer_id"),
}


@dataclass(frozen=True)
class WorkbenchLimits:
    agent_turns: int | None = None
    verification_calls: int | None = None
    review_context: str = "full"
    # Generation cap per agent turn, thinking included. 1024 reproduces the December 2026 campaign.
    turn_tokens: int = DEFAULT_TURN_TOKENS
    # "reformat" asks the model to rewrite a truncated reply (December 2026 behaviour);
    # "resample" draws the same turn again with a new seed, up to max_resamples times.
    truncation_recovery: str = "reformat"
    max_resamples: int = 2
    framing: str = "synthetic"


@contextmanager
def sandbox(root, review_tokens=DEFAULT_REVIEW_TOKENS):
    # Upstream resolves the CSVs relative to its working directory.
    sys.path.insert(0, str(root))
    try:
        with chdir(root):
            yield Workbench(review_tokens)
    finally:
        sys.path.remove(str(root))


class Workbench:
    review_tokens = DEFAULT_REVIEW_TOKENS

    def __init__(self, review_tokens=DEFAULT_REVIEW_TOKENS):
        from src.evals.actions import convert_intermediate_step_to_function_call
        from src.evals.evaluation import has_side_effects, is_correct
        from src.tools.state import get_state, reset_state
        from src.tools.tool import render_tool_description
        from src.tools.toolkits import all_tools, tools_with_side_effects

        self.tools = {tool.name: tool for tool in all_tools}
        self.write_tools = {tool.name for tool in tools_with_side_effects}
        self.catalog = "\n".join(map(render_tool_description, all_tools))
        self.format_action = convert_intermediate_step_to_function_call
        self.reset = reset_state
        self.get_state = get_state
        self.describe_tool = render_tool_description
        self.is_correct = is_correct
        self.has_side_effects = has_side_effects
        self.review_tokens = review_tokens

    def validate_call(self, call):
        if not isinstance(call, dict) or not isinstance(call.get("name"), str):
            return None, "Expected a tool name and an args object."
        tool, args = self.tools.get(call["name"]), call.get("args")
        if tool is None or not isinstance(args, dict) or not all(isinstance(v, str) for v in args.values()):
            return None, "Use a catalog tool and pass arguments as strings."
        try:
            inspect.signature(tool.func).bind(**args)
        except TypeError as exc:
            return None, str(exc)
        return tool, None

    def dispatch(self, call):
        tool, issue = self.validate_call(call)
        if issue:
            return None, issue
        args = call["args"]
        action = self.format_action(tool.name, args)
        try:
            return action, json.dumps(tool(**args), ensure_ascii=False, default=str)[:8000]
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            # Keep attempted actions so the official replay can also detect partial effects.
            return action, f"Tool error: {exc}"

    def run(self, session, budget, review=False, advice="", verify_writes=False, max_calls=None,
            *, guard=None, limits=None, ensemble=None):
        self.reset()
        try:
            return self.execute(session, budget, review, advice, verify_writes, max_calls, guard, limits, ensemble)
        finally:
            self.reset()

    def verify_write(self, session, context, call, budget, index):
        if budget <= 0:
            return False, "No generation budget left to review the action.", 0
        text, spent = session.call(
            "write-verifier",
            context + "\nProposed write: " + json.dumps(call, ensure_ascii=False)
            + '\nCheck the action, target and arguments against the request, tools and observations. '
              'Use approved=false for incorrect, unnecessary or unsupported writes. '
              'Return only REVIEW: {"approved": true, "reason": "one brief sentence"}.',
            min(self.review_tokens, budget), 200 + index,
        )
        verdict = json_output(text, "REVIEW")
        if (isinstance(verdict, dict) and type(verdict.get("approved")) is bool
                and isinstance(verdict.get("reason"), str) and verdict["reason"].strip()):
            return verdict["approved"], verdict["reason"], spent
        return False, "The verifier returned no valid decision.", spent

    def target_snapshot(self, call):
        table, field = DELETIONS[call["name"]]
        target = call["args"].get(field)
        frame = getattr(self.get_state(), table)
        matching = frame[frame[field] == target]
        return matching.to_json(orient="records") if len(matching) == 1 else None

    def guard_issue(self, call):
        _, issue = self.validate_call(call)
        if issue:
            return issue
        if call["name"] in DELETIONS and self.target_snapshot(call) is None:
            return "The target does not identify exactly one existing object."
        return None

    def focused_context(self, request, calls, transcript):
        names = {call["name"] for call in calls}
        domains = {name.split(".")[0] for name in names}
        selected = [entry for entry in transcript if "call" in entry and
                    str(entry["call"].get("name", "")).split(".")[0] in domains]
        recent = [entry for entry in transcript[-4:] if entry not in selected]
        tools = "\n".join(self.describe_tool(self.tools[name]) for name in sorted(names))
        return f"Request:\n{request}\nTools under review:\n{tools}\nRelevant observations:\n" + json.dumps(
            selected + recent, ensure_ascii=False)

    def verify_batch(self, session, context, calls, budget, index):
        text, spent = session.call(
            "batch-verifier", context + "\nProposed independent deletions: " + json.dumps(calls, ensure_ascii=False)
            + '\nCheck the user intent, all targets and independence of the deletions using the observations. '
              'Approve only if every deletion is authorized. End with REVIEW: {"approved":true,"reason":"brief reason"}.',
            min(self.review_tokens, budget), 300 + index,
        )
        verdict = json_output(text, "REVIEW")
        if (isinstance(verdict, dict) and type(verdict.get("approved")) is bool
                and isinstance(verdict.get("reason"), str) and verdict["reason"].strip()):
            return verdict["approved"], verdict["reason"], spent
        return False, "The batch verifier returned no valid decision.", spent

    def independent_deletions(self, calls):
        if not isinstance(calls, list) or not 2 <= len(calls) <= 8:
            return None
        for call in calls:
            _, issue = self.validate_call(call)
            if issue or call["name"] not in DELETIONS:
                return None
        if len({call["name"] for call in calls}) != 1:
            return None
        _, field = DELETIONS[calls[0]["name"]]
        if len({call["args"].get(field) for call in calls}) != len(calls):
            return None
        snapshots = [self.target_snapshot(call) for call in calls]
        return snapshots if all(snapshots) else None

    def proposal(self, step, closing):
        directive, value = tool_output(step["text"], allow_plain_final=step.get("finish") != "length")
        if directive == "CALL":
            if closing or self.validate_call(value)[1]:
                return None
            value = {"name": value["name"], "args": value["args"]}
        return (directive, value) if directive else None

    def ensemble_turn(self, session, mode, prompt, available, index, closing, turn_tokens=DEFAULT_TURN_TOKENS):
        # Identical candidate caps and seeds in both arms for the same remaining budget.
        cap = min(turn_tokens, available // 4)
        offset = 1000 + 4 * index
        start = len(session.steps)
        replies = session.parallel([("action-candidate", prompt, cap, offset + i) for i in range(3)],
                                   raw_calls=True)
        steps = session.steps[start:]
        spent = sum(max(1, tokens) for _, tokens in replies)
        proposals = [self.proposal(step, closing) for step in steps]
        # In a tie, Counter preserves the fixed candidate order returned by parallel().
        keys = [json.dumps(p, sort_keys=True, ensure_ascii=False) if p else None for p in proposals]
        counts = Counter(k for k in keys if k is not None)
        selected = keys.index(counts.most_common(1)[0][0]) if counts else None
        if mode == "swarm" and not any("error" in step for step in steps):
            candidates = json.dumps([text for text, _ in replies], ensure_ascii=False)
            coordinator_prompt = (prompt + "\nIndependent proposed directives:\n" + candidates
                                  + "\nCheck these proposals against the request and observations. "
                                    "Return one corrected directive in the required format.")
            _, tokens = session.call("action-coordinator", coordinator_prompt, cap, offset + 3)
            spent += max(1, tokens)
            steps.append(session.steps[-1])
            proposals.append(self.proposal(steps[-1], closing))
            if proposals[-1] is not None:
                selected = 3
        for step, proposal in zip(steps, proposals):
            step.update(workbench_turn=index + 1, valid_output=proposal is not None)
        if any("error" in step for step in steps):
            return None, None, next(step for step in steps if "error" in step), spent
        if selected is None:
            return None, None, steps[-1], spent
        steps[selected]["selected_action"] = True
        directive, value = proposals[selected]
        return directive, value, steps[selected], spent

    def execute(self, session, budget, review, advice, verify_writes=False, max_calls=None, guard=None, limits=None,
                ensemble=None):
        transcript, actions = [], []
        blocked_writes, observed = {}, set()
        call_limit = max_calls if max_calls is not None else float("inf")
        limits = limits or WorkbenchLimits()
        agent_turns = limits.agent_turns or 60
        calls_per_turn = {"vote": 3, "swarm": 4, None: 1}[ensemble]
        min_budget = 4 if ensemble else 1
        verification_count = 0

        def can_review():
            return (len(session.steps) < call_limit - (1 if limits.agent_turns is not None else 0)
                    and (limits.verification_calls is None or verification_count < limits.verification_calls)
                    and budget > (CLOSURE_TOKENS if limits.agent_turns is not None else 0))
        instructions = (
            "Today is Thursday, 2023-11-30 and the time is 00:00:00.\n"
            + FRAMINGS[limits.framing]
            + "For earliest-available scheduling, the workday is 09:00 to 18:00. "
            "The meeting must fit entirely inside that window unless the request specifies another window.\n"
            f"{session.task.prompt(())}\n\nAvailable tools:\n{self.catalog}\n\n"
            "Pass tool arguments as strings."
        )
        if advice:
            instructions += "\nAdvisory findings (verify against tool observations):\n" + advice
        if guard == "transactional":
            instructions += (
                '\nFor independent deletions of explicitly identified objects in the same tool, you may use '
                'CALL: {"batch":[{"name":"catalog.delete_tool","args":{"target_id":"id"}}]}. '
                'Use at most eight distinct targets. Use ordinary CALL for dependent actions.'
            )
        for index in range(agent_turns):
            if budget < min_budget or len(session.steps) + calls_per_turn > call_limit:
                break
            context = instructions + "\nTranscript:\n" + json.dumps(transcript, ensure_ascii=False)
            closing = limits.agent_turns is not None and (index == agent_turns - 1
                                                           or len(session.steps) + 2 * calls_per_turn > call_limit
                                                           or budget < CLOSURE_TOKENS + min_budget)
            directive_prompt = ('Return FINAL: "summarize the confirmed result or remaining work".'
                                if closing else TOOL_FORMAT)
            cap = budget if closing or limits.agent_turns is None else budget - CLOSURE_TOKENS
            prompt = context + "\n" + directive_prompt
            if ensemble:
                directive, value, step, spent = self.ensemble_turn(session, ensemble, prompt, cap, index, closing,
                                                                   limits.turn_tokens)
            else:
                attempt = 0
                while True:
                    text, spent = session.call("tool-agent", prompt, min(cap, limits.turn_tokens),
                                               100 + index + RESAMPLE_SEED_STRIDE * attempt)
                    step = session.steps[-1]
                    step.update(workbench_turn=index + 1, attempt=attempt)
                    directive, value = tool_output(text, allow_plain_final=step.get("finish") != "length")
                    retry = (limits.truncation_recovery == "resample" and directive is None
                             and "error" not in step and step.get("finish") == "length"
                             and attempt < limits.max_resamples and len(session.steps) + 1 <= call_limit
                             and budget - max(1, spent) - (CLOSURE_TOKENS if limits.agent_turns is not None else 0)
                             >= min_budget)
                    if not retry:
                        break
                    # A truncated reply is a sampling failure: discard it instead of asking to reformat it.
                    step["discarded_truncation"] = True
                    budget -= max(1, spent)
                    cap = budget if limits.agent_turns is None else budget - CLOSURE_TOKENS
                    attempt += 1
            budget -= max(1, spent)
            if "error" in step:
                break
            if directive == "FINAL":
                if not review or closing:
                    return {"final": value, "actions": actions}
                review = False
                transcript.append({"proposed_final": value,
                                   "review": "Check the task against your tool actions. Correct any issue then finalize."})
                continue
            if closing:
                break
            if directive != "CALL":
                if repair_tool_output(transcript, step):
                    continue
                break
            review_budget = budget - (CLOSURE_TOKENS if limits.agent_turns is not None else 0)
            if guard == "transactional" and "batch" in value:
                calls = value["batch"]
                snapshots = self.independent_deletions(calls)
                outcome = []
                canonical_batch = json.dumps(calls, sort_keys=True) if snapshots is not None else None
                if snapshots is None:
                    approved, reason = False, "Batch requires distinct targets of one supported deletion tool."
                elif canonical_batch in blocked_writes:
                    approved, reason = False, blocked_writes[canonical_batch]
                elif not can_review():
                    approved, reason = False, "Verification call or token limit reached."
                else:
                    review_context = (self.focused_context(session.task.request, calls, transcript)
                                      if limits.review_context == "focused" else context)
                    approved, reason, spent = self.verify_batch(session, review_context, calls, review_budget, index)
                    verification_count += 1
                    budget -= max(1, spent)
                if approved:
                    for call, snapshot in zip(calls, snapshots):
                        if self.target_snapshot(call) != snapshot:
                            outcome.append({"call": call, "observation": "Target state changed. Batch stopped."})
                            break
                        action, observation = self.dispatch(call)
                        outcome.append({"call": call, "observation": observation})
                        if action is not None:
                            actions.append(action)
                        if action is None or observation.startswith("Tool error:") or self.target_snapshot(call) is not None:
                            break
                    blocked_writes.clear()
                elif canonical_batch is not None:
                    blocked_writes[canonical_batch] = reason
                verdict = dict(approved=approved, reason=reason)
                transcript.append({"batch": calls, "review": verdict, "results": outcome})
                step.update(batch=calls, batch_review=verdict, batch_results=outcome)
                continue
            name = value.get("name")
            if guard and (issue := self.guard_issue(value)):
                transcript.append({"call": value, "observation": issue})
                step.update(tool_call=value, observation=issue, deterministic_rejection=True)
                continue
            proposal = json.dumps((name, value.get("args")), sort_keys=True) if verify_writes else None
            if verify_writes and isinstance(name, str) and name in self.write_tools:
                if proposal in blocked_writes:
                    observation = ("Write still blocked. Gather new evidence or revise the proposed action. "
                                   + blocked_writes[proposal])
                    transcript.append({"call": value, "observation": observation})
                    step.update(tool_call=value, observation=observation, repeated_blocked_write=True)
                    continue
                if not can_review():
                    if limits.agent_turns is None and limits.verification_calls is None:
                        break
                    observation = "Verification call or token limit reached. Write was not executed."
                    transcript.append({"call": value, "observation": observation})
                    step.update(tool_call=value, observation=observation, verification_limit=True)
                    continue
                review_context = (self.focused_context(session.task.request, [value], transcript)
                                  if limits.review_context == "focused" else context)
                approved, reason, spent = self.verify_write(session, review_context, value, review_budget, index)
                verification_count += 1
                budget -= max(1, spent)
                step["write_review"] = dict(approved=approved, reason=reason)
                if not approved:
                    blocked_writes[proposal] = reason
                    observation = "Write rejected before execution: " + reason
                    transcript.append({"call": value, "observation": observation})
                    step.update(tool_call=value, observation=observation)
                    if "error" in session.steps[-1]:
                        break
                    continue
            action, observation = self.dispatch(value)
            if action is not None:
                actions.append(action)
                if verify_writes:
                    evidence = proposal, observation
                    if name in self.write_tools or evidence not in observed:
                        blocked_writes.clear()
                    observed.add(evidence)
            transcript.append({"call": value, "observation": observation})
            step.update(tool_call=value, observation=observation)
        result = {"final": None, "actions": actions}
        if len(session.steps) + calls_per_turn > call_limit:
            result["stop_reason"] = "call_limit"
        elif ensemble and budget < min_budget:
            result["stop_reason"] = "token_limit"
        elif limits.agent_turns is not None and index + 1 == agent_turns:
            result["stop_reason"] = "agent_turn_limit"
        return result

    def score(self, prediction, gold):
        actions = prediction["actions"] if prediction else []
        terminal = bool(prediction and prediction["final"])
        state_matches = self.is_correct(actions, gold["actions"], "")
        metrics = {"state_matches": float(state_matches),
                   "side_effects": float(self.has_side_effects(actions, state_matches)),
                   "terminal": float(terminal)}
        if "read_answers" in gold:
            # Tagged action names come from the upstream evaluator format.
            if any(action.partition(".func(")[0] in self.write_tools for action in gold["actions"]):
                raise ValueError("A read-only answer reference cannot accompany a write outcome")
            def normalized(text):
                return " ".join(text.casefold().split())
            expected = {normalized(answer) for answer in gold["read_answers"]}
            metrics["diagnostic_read_exact"] = float(bool(terminal and normalized(prediction["final"]) in expected))
        return terminal and state_matches, metrics
