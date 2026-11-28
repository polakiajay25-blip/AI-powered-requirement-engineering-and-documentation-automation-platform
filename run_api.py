"""Source-checkout convenience launcher for the REST API (``python run_api.py``).

When the package is installed, prefer ``docuai serve`` or
``uvicorn docuai.api.app:create_app --factory``.
"""

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from docuai.api.app import run  # noqa: E402

if __name__ == "__main__":
    run()
