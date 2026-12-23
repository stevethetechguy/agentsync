import sys

if sys.argv[1:2] == ["hook"]:  # before every shell command, so only what it needs is loaded
    from asink.hooks import run_hooks

    run_hooks(sys.argv[2:])

from asink.cli import main

raise SystemExit(main())
