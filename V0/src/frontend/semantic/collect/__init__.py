"""Pasada 1 — Recolección: símbolos de nivel superior al scope global.

Recorre ``Program.items`` UNA sola vez, sin recursión a cuerpos de función
(``ARQUITECTURA.md`` secc. 1): registra ``fn`` / ``struct`` / ``enum`` /
imports / variables globales ANTES de que ninguna otra pasada mire un cuerpo
— así ``main()`` puede llamar a una función declarada más abajo sin
retrocesos.

También registra los *hooks* de tipo (``__free__``/``__make__``/
``__sizeof__``/``__print__``/``__len__``): son siempre declaraciones de
nivel superior (la gramática no permite ``fn`` anidada), así que esta pasada
es su lugar natural. La validación es de firma COMPLETA (parámetros y
retorno, ver ``hooks.validate_hook``). Un ``__foo__`` con forma válida pero
nombre no reconocido se registra como función normal, sin error (escribir un
dunder no es obligatorio ni cerrado).

Los ``#import``/``#from`` se resuelven DE VERDAD contra su ``.libsrx``
(``src/linker_p/``, el linker de librerías nativas, con caché): el símbolo
IMPORT queda con los exports en ``Symbol.members`` y los hooks de la
librería se fusionan en la tabla del consumidor.

``type`` (``const type int8;``) declara un tipo nominal OPACO: se registra en
el namespace de TIPOS sin miembros — su representación la aporta el backend
o sus hooks. Es la forma en que una librería publica tipos no nativos
(``int8``/``float16``...) usables como cualquier ``struct``.
"""

# Este paquete reemplaza al modulo collect.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .registry import _resolve_bounds, _canonical, _register_type, _declare_type_params, _declare_type
from .functions import _collect_function, _collect_global_var
from .hooks import _SIMPLE_ENUM_NATIVE_HOOKS, _value_hooks_on_simple_enums, _collect_dunder, _collect_hook, _returned_literal
from .traits import _record_conformance, _collect_trait
from .types import _collect_struct, _collect_type_decl, _item_value, _collect_enum
from .imports import _collect_import_binding, _collect_import_dir, _collect_from_dir, _same_package, _visible_members, define_import
from .dispatch import run, _COLLECT_DISPATCH

__all__ = ["run", "define_import"]
