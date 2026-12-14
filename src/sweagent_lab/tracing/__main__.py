"""``python -m sweagent_lab.tracing`` → cost/call query CLI."""

from __future__ import annotations

import sys

from sweagent_lab.tracing.query import main

if __name__ == "__main__":
    sys.exit(main())
