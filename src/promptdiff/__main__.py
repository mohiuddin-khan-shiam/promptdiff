"""Allow running promptdiff via ``python -m promptdiff``."""

from __future__ import annotations

import sys

from promptdiff.cli import main

if __name__ == "__main__":
    sys.exit(main())
