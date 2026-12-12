"""Shared setup for tap-site's Python tests (moved here from the repo root
2026-12-12). Puts the site root on sys.path so tests can `import publish`,
`import build_tours` and the other root-level modules."""
import pathlib
import sys

SITE_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(SITE_ROOT) not in sys.path:
    sys.path.insert(0, str(SITE_ROOT))
