"""El estado de un valor en la verificación: movido, liberado, y por dónde se salió."""

from __future__ import annotations

from typing import Dict, Tuple


#: motivos por los que un valor deja de ser utilizable: 'move' transfiere la
#: propiedad y 'free' la destruye
MOVIDO = "move"


LIBERADO = "free"


_Fin = Tuple[str, int]      # (motivo, línea donde ocurrió)


# ruta estática ('x', 'o.it.v') cuyo dueño ya soltó el valor -> _Fin
_Muertos = Dict[str, _Fin]
