"""Test package; make the src layout usable with plain unittest discovery."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
