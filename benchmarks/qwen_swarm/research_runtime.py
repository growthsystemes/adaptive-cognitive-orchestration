"""Run the benchmark against a local or user-provided endpoint."""

from contextlib import ExitStack, contextmanager
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path

import benchmark


@contextmanager
def completions(args, runtimes):
    with ExitStack() as stack:
        qwen = benchmark.Qwen(args)
        runners = {"direct": qwen}
        hermes_build = None
        if "hermes" in runtimes:
            runners["hermes"] = stack.enter_context(benchmark.hermes_runtime(qwen))
            spec = find_spec("run_agent")
            if spec and spec.origin:
                hermes_build = sha256(Path(spec.origin).read_bytes()).hexdigest()
        yield runners, dict(transport="local", hermes_build=hermes_build)
