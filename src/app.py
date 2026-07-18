"""Application entry point."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.api.routes import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
