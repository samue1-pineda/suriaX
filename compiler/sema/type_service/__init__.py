"""Servicio de tipos: las pasadas consultan aquí en vez de comparar ``Type`` a mano."""

from __future__ import annotations

from .lookup import _TYPE_KINDS, TypeLookup, TypeLookupResult, resolve_nominal, lookup_type_path, resolve_canonical, _type_by_canonical
from .canonical import canonical_name, canonical, _rebuild_function
from .substitution import substitute, bindings, mentions_param
from .ownership import owns_resources, _posee, _field_owns, field_owns_resources
from .infinite_size import infinite_size_path, _infinite_path
from .equality import _type_names, _leaf, _same_nominal, same_type, _same_type_impl, es_desconocido
from .assignability import is_assignable, is_bare_error, unify_literal_null

__all__ = ["resolve_nominal", "lookup_type_path", "TypeLookup", "TypeLookupResult", "is_assignable", "is_bare_error", "unify_literal_null", "es_desconocido", "canonical", "canonical_name"]
