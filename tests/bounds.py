"""Time and memory of a piece of code, measured in a fresh interpreter so that nothing else counts."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def measured(code: str) -> tuple[float, float, str]:
	"""The seconds the code takes, the most memory the interpreter held in MiB, and what the code printed."""
	wrapped = (
		"import resource, sys, time, io, contextlib\n"
		"output = io.StringIO()\n"
		"started = time.perf_counter()\n"
		"with contextlib.redirect_stdout(output):\n"
		+ "".join(f"    {line}\n" for line in code.splitlines())
		+ "seconds = time.perf_counter() - started\n"
		"rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024\n"
		"print(json.dumps([seconds, rss, output.getvalue().strip()]))\n"
	)
	completed = subprocess.run(  # noqa: S603 - the interpreter running the tests, with code of the tests
		[sys.executable, "-c", "import json\n" + wrapped],
		capture_output=True,
		text=True,
		check=True,
		cwd=ROOT,
		timeout=120,
	)
	seconds, rss, output = json.loads(completed.stdout.splitlines()[-1])
	return float(seconds), float(rss), str(output)
