import sys

if sys.argv[1:2] == ["hook"]:  # before every shell command, so only what it needs is loaded
    try:
        from asink.hooks import run_hooks

        run_hooks(sys.argv[2:])  # which answers, and exits
    except BaseException as error:  # asink's own code can't load, or can't answer. Python would exit with 1, which some tools let through.
        import os

        antigravity = "antigravity" in sys.argv  # which reads its answer on stdout, and lets the command through on any exit code but 0
        reason = f"asink blocked this command, since it couldn't check it: {type(error).__name__}"
        try:
            os.write(1 if antigravity else 2, (f'{{"decision": "deny", "reason": "{reason}"}}' if antigravity else reason).encode())
        finally:
            os._exit(0 if antigravity else 2)

from asink.cli import main

raise SystemExit(main())
