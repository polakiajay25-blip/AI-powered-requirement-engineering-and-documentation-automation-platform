"""Streamlit launcher: ``streamlit run streamlit_app.py``.

Works from a source checkout (adds ``src/`` to the path) or an installed package.
"""

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from docuai.ui.app import main  # noqa: E402

main()
