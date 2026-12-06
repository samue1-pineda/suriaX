"""Lo compartido por los ``test_diagnostics_*.py``: cada diagnóstico se dispara
en su caso y no en otros.

Se comprueba el CÓDIGO, nunca el texto del mensaje; y un programa válido no
produce diagnósticos (cero falsos positivos).
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

