"""Una unidad cargada e indexada (funciones, tipos, hooks, enums)."""

from __future__ import annotations

from typing import Dict, Tuple
from ..values import EnumItem, EnumValue, VariantCtor


def index_hooks(module) -> Dict[Tuple[str, int, str], object]:
    """``Module.symbols.hooks`` -> ``{(owner_type, HookKind, nombre): Symbol}`` (clave de ``hook_key``)."""
    from ..hook.dispatch import hook_key
    return {hook_key(h.owner_type, h.kind, h.hook_name): h.symbol
            for h in module.symbols.hooks}


class Unit:
    """Una unidad HIR cargada (main o una .libsrx) con sus índices."""

    __slots__ = ("alias", "path", "module", "functions", "dunder_decls",
                 "enum_values", "tests", "globals_frame")

    def __init__(self, alias: str, path: str, module) -> None:
        self.alias = alias
        self.path = path
        self.module = module
        self.functions: Dict[str, object] = {}
        # los overloads de __cast__ repiten nombre: van por (nombre, línea)
        self.dunder_decls: Dict[Tuple[str, int], object] = {}
        # enum -> {item -> valor}: estilo C auto-numerado, o el literal si lo hay
        self.enum_values: Dict[str, Dict[str, int]] = {}
        self.tests: list = []
        self.globals_frame = None  # lo monta interpreter.run (Frame)
        self._index()

    def _index(self) -> None:
        for decl in self.module.items:
            which = decl.WhichOneof("node")
            if which == "function":
                fn = decl.function
                # Un método de '@impl' ('dunder' igual al nombre) no se indexa
                # por nombre: pisaría a una 'fn' homónima del módulo. Los
                # overloads de __cast__ sí chocan aquí, pero nunca se llaman
                # por nombre.
                if not (fn.dunder and fn.dunder == fn.name):
                    self.functions[fn.name] = fn
                if fn.dunder:
                    self.dunder_decls[(fn.name, decl.ln)] = fn
            elif which == "test_decl":
                self.tests.append(decl.test_decl)
            elif which == "enum_decl":
                nombre_enum = decl.enum_decl.name
                values: Dict[str, object] = {}
                next_value = 0
                # en un enum suma, una variante sin datos es un EnumValue sin
                # campos, no un entero
                is_sum = any(i.payload_type_ids for i in decl.enum_decl.items)
                for item in decl.enum_decl.items:
                    if item.payload_type_ids:
                        values[item.name] = VariantCtor(
                            nombre_enum, item.name, len(item.payload_type_ids))
                        continue
                    if item.HasField("value") and \
                            item.value.WhichOneof("node") == "literal":
                        next_value = int(item.value.literal.int_value)
                    if is_sum:
                        # una sola por variante: 'match' la reconoce por identidad
                        values[item.name] = EnumValue(nombre_enum, item.name, [])
                    else:
                        values[item.name] = EnumItem(next_value, nombre_enum,
                                                     item.name)
                    next_value += 1
                self.enum_values[nombre_enum] = values
