"""Servicio de consulta de tipos: el punto de enganche de la futura Fase 3.

``docs/source/internals/design_principles.md`` secc. 7: *"el sistema de tipos no es una fase, es
un servicio"*. Las pasadas (``type_resolver``/``scope_resolver``) NUNCA
comparan ``Type`` a mano: consultan estas funciones. Cuando la Fase 3
(sistema de tipos real: coerciones, genéricos, unificación de nullables)
aterrice, se reemplaza la implementación de ESTE archivo sin tocar a ningún
llamador — ver ``ARQUITECTURA.md`` secc. 5 para la justificación de costo.

Implementación mínima de hoy: identidad estructural estricta (``Type`` es un
dataclass frozen: ``==`` compara estructura), más las dos únicas reglas que
el lenguaje ya necesita (``null`` -> nullable, ``T`` -> ``T?``).
"""

# Este paquete reemplaza al modulo type_service.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .lookup import _TYPE_KINDS, TypeLookup, TypeLookupResult, resolve_nominal, lookup_type_path, resolve_canonical, _type_by_canonical
from .canonical import canonical_name, canonical, _rebuild_function
from .substitution import substitute, bindings, mentions_param
from .ownership import owns_resources, _posee, _field_owns, field_owns_resources
from .infinite_size import infinite_size_path, _infinite_path
from .equality import _type_names, _leaf, _same_nominal, same_type, _same_type_impl, es_desconocido
from .assignability import is_assignable, unify_literal_null

__all__ = ["resolve_nominal", "lookup_type_path", "TypeLookup", "TypeLookupResult", "is_assignable", "unify_literal_null", "es_desconocido", "canonical", "canonical_name"]
