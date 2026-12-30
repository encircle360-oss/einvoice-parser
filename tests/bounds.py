"""Time and memory of a piece of code, measured in a fresh interpreter so that nothing else counts."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def measured(code: str) -> tuple[float, float, str]:
	"""The seconds the code takes, the most memory the interpreter held in MiB, and what the code printed. The
	memory is the high-water mark of the process's own memory (VmHWM), which a new program starts afresh; the
	maximum resident size of getrusage keeps that of the process that started it."""
	wrapped = (
		"import sys, time, io, contextlib\n"
		"output = io.StringIO()\n"
		"started = time.perf_counter()\n"
		"with contextlib.redirect_stdout(output):\n"
		+ "".join(f"    {line}\n" for line in code.splitlines())
		+ "seconds = time.perf_counter() - started\n"
		"status = open('/proc/self/status').read()\n"
		"rss = int(status.split('VmHWM:')[1].split()[0]) / 1024\n"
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
