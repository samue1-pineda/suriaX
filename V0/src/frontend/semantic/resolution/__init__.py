"""Resolución de scopes de la Semántica (pasada 3), partida por responsabilidad.

``resolver.ScopeResolver`` es el visitante: compone un mixin por cada área (sentencias,
expresiones, llamadas, genéricos, propiedad...). ``scope_resolver.py`` es la entrada
(``run`` y ``run_generics``).
"""

from .resolver import ScopeResolver

__all__ = ["ScopeResolver"]
