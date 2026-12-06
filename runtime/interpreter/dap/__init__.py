"""El depurador hablado en DAP (Debug Adapter Protocol): ``python compiler/main.py --dap``.

Solo traduce: cuándo parar y qué hay a la vista lo decide ``depurador/``.
"""



from __future__ import annotations

from .channel import _THREAD_ID, _THREAD_NAME, _STEP_KINDS, _Shutdown, _EditorOutput
from .narrator import _Narrator
from .adapter import Adaptador
from .entry import main

__all__ = ["Adaptador", "main"]
