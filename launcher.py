"""Small stable launcher for an isolated validated update runtime."""

import os
import subprocess
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    try:
        # main owns runtime selection after parsing the command. In particular,
        # update --rollback must run even if the candidate runtime is unusable.
        arguments = [sys.executable, str(root / "main.py"), *sys.argv[1:]]
        if os.name == "posix":
            # Termux sends terminal SIGINT to the foreground process group.
            # Replace this wrapper so it cannot interrupt or kill main while
            # main saves a stopped scan and returns to its interactive menu.
            os.chdir(root)
            return os.execv(sys.executable, arguments)
        return subprocess.call(arguments, cwd=root)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
