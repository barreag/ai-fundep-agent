"""AI Fundep Agent - Unified Package.

Combines MOVER monitoring and Fundep Score Ideation.
"""

__version__ = "1.0.0"

# ---------------------------------------------------------------------------
# Path shim: internal modules use ``from src.config …``, ``from src.storage …``
# etc., but after the repository reorganisation those sub-packages live under
# ``src/fundep/``.  Extending ``__path__`` lets Python resolve them correctly
# without touching every import line.
# ---------------------------------------------------------------------------
from pathlib import Path as _Path

__path__.append(str(_Path(__file__).parent / "fundep"))
