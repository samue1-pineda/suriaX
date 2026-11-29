"""Pasada 3 — Verificación LIGERA de la PROPIEDAD (intra-función).

Implementa exactamente el punto intermedio deliberado de
``ARQUITECTURA.md`` secc. 4: una pasada lineal O(n), conservadora, SIN punto
fijo y SIN análisis inter-función. Detecta los errores lineales y obvios
(el caso típico del público objetivo educativo):

 - ``move x;`` seguido de un uso de ``x`` en el mismo camino ->
   ``UseAfterMoveError`` (SEM004);
 - ``move x;`` dos veces -> ``DoubleMoveError`` (SEM005);
 - ``free x;`` seguido de un uso de ``x`` -> ``UseAfterFreeError`` (SEM023);
 - ``free x;`` dos veces -> ``DoubleFreeError`` (SEM024);
 - en ``if``/``else`` y ``match`` cada rama se analiza con una COPIA del
   conjunto ``muertos``; al cerrar, el resultado es la UNIÓN conservadora
   (movido en alguna rama => tratado como movido después, nunca al revés);
 - un ``while`` se analiza con una sola pasada de su cuerpo (sin iterar
   hasta punto fijo): el move de una iteración anterior es un falso
   negativo ACEPTADO — el MIR (C++) hace la verificación definitiva.

``move`` y ``free`` se rastrean JUNTOS porque son la misma cosa vista de dos
formas: las dos terminan una propiedad, una transfiriéndola y la otra
destruyendo el valor. Un solo conjunto de rutas muertas, con el MOTIVO
guardado — que es lo que decide el diagnóstico (ver ``_ya_no_es_suyo``).

Identidad por NOMBRE de símbolo, no por tipo (independiente de la Fase 3):
volver a declarar (``int x = ...;``) o reasignar (``x = ...;``) un nombre lo
"revive" — un binding nuevo/valor nuevo no está movido. Esto elimina los
falsos positivos por shadowing sin construir scopes de nuevo.

**Nunca rechaza un programa válido** (cero falsos positivos); sí puede
dejar pasar lo que el MIR rechazará después (falsos negativos documentados).

``Symbol.moved_at`` se anota en sitio sobre los símbolos que la pasada 3
publicó en ``ctx.fn_locals`` (secc. 4.4: mutación en sitio, cero
estructuras duplicadas).
"""

# Este paquete reemplaza al modulo memory_check.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .state import MOVIDO, LIBERADO, _Fin, _Muertos
from .paths import _path, _ancestor_end, _exits, _revive
from .checker import _PropiedadChecker
from .entry import run

__all__ = ["run"]
