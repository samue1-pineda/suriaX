"""El estado de un valor en la verificación: movido, liberado, y por dónde se salió."""

from __future__ import annotations

from typing import Dict, Tuple


# PATH cuyo dueno ya solto el valor -> (MOTIVO, linea). Una clave es un nombre simple ('x') o una
# cadena de campos ('o.it', 'o.it.v'): mover 'o.it' invalida 'o.it' y todo lo
# que cuelga de el ('o.it.v'), pero NO 'o' entero ni sus hermanos ('o.other').
# Solo cadenas ESTATICAS (Identifier + MemberAccess); el indexado 'a[i]' es
# dinamico y no se rastrea aqui (queda para el MIR) — asi no hay falsos
# positivos por no distinguir 'a[0]' de 'a[1]'.
#: motivos por los que un valor deja de ser utilizable. Son dos porque son
#: las dos formas que tiene el lenguaje de terminar una propiedad: 'move' la
#: TRANSFIERE y 'free' la DESTRUYE. El motivo se guarda —en vez de un simple
#: "ya no vale"— porque decide que diagnostico se reporta: usar algo movido y
#: usar algo liberado son errores distintos y se arreglan distinto.
MOVIDO = "move"


LIBERADO = "free"


_Fin = Tuple[str, int]      # (motivo, linea donde ocurrio)


_Muertos = Dict[str, _Fin]
