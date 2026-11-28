"""Source-checkout convenience launcher for the CLI (``python cli.py <command>``).

When the package is installed, prefer the ``docuai`` command or ``python -m docuai``.
"""

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from docuai.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
