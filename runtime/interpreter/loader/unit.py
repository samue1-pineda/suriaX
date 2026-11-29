"""Una unidad cargada e indexada (funciones, tipos, hooks, enums)."""

from __future__ import annotations

from typing import Dict, Tuple
from ..values import EnumItem, EnumValue, VariantCtor


def index_hooks(module) -> Dict[Tuple[str, int, str], object]:
    """``Module.symbols.hooks`` -> ``{(owner_type, HookKind, nombre): Symbol}``.

    El mismo re-enlace O(1) que la Semántica hace en Python y que hará el
    lector C++: cada ``HookRef`` del árbol se resuelve contra este dict. La
    clave la construye ``hook/dispatch.hook_key`` — un solo sitio decide qué
    identifica a un hook (ver allí: el vocabulario ya no es cerrado).
    """
    from ..hook.dispatch import hook_key
    return {hook_key(h.owner_type, h.kind, h.hook_name): h.symbol
            for h in module.symbols.hooks}


# ---------------------------------------------------------------------- #
# module linker: N unidades .phir -> una imagen ejecutable (secc. 10.1)
# ---------------------------------------------------------------------- #

class Unit:
    """Una unidad HIR cargada (main o una .libsrx) con sus índices."""

    __slots__ = ("alias", "path", "module", "functions", "dunder_decls",
                 "enum_values", "tests", "globals_frame")

    def __init__(self, alias: str, path: str, module) -> None:
        self.alias = alias
        self.path = path
        self.module = module
        # nombre -> FunctionDecl (los dunder pueden repetir nombre entre
        # overloads de __cast__: van aparte, indexados por (nombre, línea)).
        self.functions: Dict[str, object] = {}
        self.dunder_decls: Dict[Tuple[str, int], object] = {}
        # enum -> {item -> int} (auto-numerado estilo C, literal si lo hay)
        self.enum_values: Dict[str, Dict[str, int]] = {}
        # bloques 'test "nombre" { ... }' en orden de declaración
        self.tests: list = []
        self.globals_frame = None  # lo monta interpreter.run (Frame)
        self._index()

    def _index(self) -> None:
        for decl in self.module.items:
            which = decl.WhichOneof("node")
            if which == "function":
                fn = decl.function
                # invocable por NOMBRE siempre (incl. dunder no-hook como
                # '__write__'): un dunder que no es hook reconocido es una
                # funcion normal. Los overloads de __cast__ comparten nombre
                # pero solo se despachan por la tabla de casts, nunca por
                # nombre, asi que la colision en 'functions' es inocua.
                #
                # Un METODO de '@impl' (nombre llano y 'dunder' igual al
                # nombre) NO: se despacha por (tipo, nombre) en 'dunders', y
                # por nombre pisaba a una 'fn' homonima del modulo —'fn
                # distancia' y '@impl Punto { fn distancia }' conviven en la
                # Semantica, y la llamada 'distancia(5)' ejecutaba el metodo.
                if not (fn.dunder and fn.dunder == fn.name):
                    self.functions[fn.name] = fn
                if fn.dunder:
                    # ...y ademas resoluble como CUERPO de hook por (nombre,
                    # linea): hook/dispatch enlaza los HookRef contra esto.
                    self.dunder_decls[(fn.name, decl.ln)] = fn
            elif which == "test_decl":
                self.tests.append(decl.test_decl)
            elif which == "enum_decl":
                nombre_enum = decl.enum_decl.name
                values: Dict[str, object] = {}
                next_value = 0
                # ¿tipo SUMA? (alguna variante lleva datos). Entonces una
                # variante SIN datos es un valor del enum como sus hermanas
                # (un 'EnumValue' sin campos), no un entero: lo que despacha
                # por el tipo del valor la reconoce (A10, A10b, A02).
                is_sum = any(i.payload_type_ids for i in decl.enum_decl.items)
                for item in decl.enum_decl.items:
                    if item.payload_type_ids:
                        # variante con PAYLOAD: no es un entero sino algo que
                        # se invoca. La aridad viene del esquema, asi que el
                        # interprete no tiene que consultar la declaracion.
                        values[item.name] = VariantCtor(
                            nombre_enum, item.name, len(item.payload_type_ids))
                        continue
                    if item.HasField("value") and \
                            item.value.WhichOneof("node") == "literal":
                        next_value = int(item.value.literal.int_value)
                    if is_sum:
                        # UNA por variante: 'match' la reconoce por identidad
                        # (ver 'Evaluator._matches'); sin campos, nada la copia
                        values[item.name] = EnumValue(nombre_enum, item.name, [])
                    else:
                        # estilo C: sigue siendo el entero, pero sabe su
                        # nombre (para escribirlo dentro de un genérico, A08)
                        values[item.name] = EnumItem(next_value, nombre_enum,
                                                     item.name)
                    next_value += 1
                self.enum_values[nombre_enum] = values
