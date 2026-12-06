"""Propagar lo que copia u ordena cada genérico y comprobar cada instancia."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax.types_ast import TypeKind
from ... import type_service
from ...extensions import format_type
from ...symbol_table import Symbol
from ..constants import _CONCEPT_OF_LIST
from ..type_utils import _core, _is_bare_param, _is_pointer


class PropagationMixin:
    __slots__ = ()

    def check_copies(self) -> None:
        """Decide qué instancias de genéricos no son válidas (SEM038, SEM039...).

        Pasa lo que hace cada cuerpo a su Symbol, lo propaga por las llamadas
        entre genéricos y comprueba cada instancia con sus tipos concretos.
        """
        ctx = self.ctx
        for fn_id, lista in ctx.copias.items():
            simbolo = ctx.fn_symbols.get(fn_id)
            if simbolo is not None:
                simbolo.copias = tuple(dict.fromkeys(lista))
        for fn_id, lista in ctx.ordenes.items():
            simbolo = ctx.fn_symbols.get(fn_id)
            if simbolo is not None:
                simbolo.ordenes = tuple(dict.fromkeys(lista))
        for field in ("elem_borrows", "hashes", "sizes"):
            for fn_id, lista in getattr(ctx, field).items():
                simbolo = ctx.fn_symbols.get(fn_id)
                if simbolo is not None:
                    setattr(simbolo, field, tuple(dict.fromkeys(lista)))
        # copiar 'Caja<T>' copia un 'T'; ordenarla no ordena un 'T' (usa su
        # '__cmp__'): del resto solo sube un parámetro desnudo
        self._propagate("copias", type_service.mentions_param)
        self._propagate("ordenes", _is_bare_param)
        self._propagate("elem_borrows", _is_bare_param)
        self._propagate("hashes", _is_bare_param)
        self._propagate("sizes", _is_bare_param)
        for llamador, genericos, llamado, mapa, nombre, ln, col in ctx.instancias:
            for tipo, donde in llamado.copias:
                concreto = type_service.substitute(tipo, mapa)
                if genericos and type_service.mentions_param(concreto, genericos):
                    continue   # lo decide la instancia del llamador
                if _is_pointer(concreto) or not type_service.owns_resources(
                        concreto, ctx.scope, ctx.table):
                    continue
                ctx.error(SemanticError.GenericOwnerCopyError(
                    f"'{nombre}' copia un valor de tipo '{concreto!r}' "
                    f"({donde}), y '{concreto!r}' tiene destructor: la copia y "
                    "el original serian dos dueños y se destruiria dos veces. "
                    "Usa una operacion que PRESTE (un puntero) o que SAQUE "
                    "el valor ('move', 'mem.take'); en un Vector, 'v.at(i)' o "
                    "'v.take(i)'",
                    line=ln, column=col,
                ))
                break
            for tipo, donde in llamado.ordenes:
                concreto = type_service.substitute(tipo, mapa)
                if genericos and _is_bare_param(concreto, genericos):
                    continue   # lo decide la instancia del llamador
                if self._orderable(concreto):
                    continue
                ctx.error(SemanticError.GenericNotOrderableError(
                    f"'{nombre}' ordena valores de tipo '{concreto!r}' "
                    f"({donde}), y '{concreto!r}' no se ordena: "
                    + (f"declara 'hook fn __cmp__({concreto!r} ptr a, "
                       f"{concreto!r} ptr b) -> int' (negativo si 'a' va "
                       "antes, 0 si empatan, positivo si va despues)"
                       if concreto.kind is TypeKind.NOMINAL else
                       "se ordenan números, caracteres, cadenas, bytes, enums "
                       "sin datos y los tipos que declaran '__cmp__'"),
                    line=ln, column=col,
                ))
                break
            self._check_instance_needs(genericos, llamado, mapa, nombre, ln, col)

    def _check_instance_needs(self, genericos, llamado: Symbol, mapa: dict,
                              nombre: str, ln: int, col: int) -> None:
        """Comprueba ``elem_borrows``, ``hashes`` y ``sizes`` de una instancia
        con el mismo error que fuera de un genérico, en la llamada."""
        for tipo, donde in llamado.elem_borrows:
            concreto = type_service.substitute(tipo, mapa)
            if genericos and _is_bare_param(concreto, genericos):
                continue   # lo decide la instancia del llamador
            if not self._is_scalar(concreto):
                continue
            self.ctx.error(SemanticError.InvalidAddressOfError(
                f"'{nombre}' presta un elemento de tipo '{format_type(concreto)}' "
                f"({donde}), y '{format_type(concreto)}' es un escalar: solo se "
                "presta un elemento que es un objeto (un struct, un enum con "
                "datos), porque ningun motor tiene punteros al interior de un "
                "bloque. Para un escalar, leelo por valor ('v.get(i)', 'v[i]', "
                "'d.get(k)') y escribelo con 'v.set(i, x)', 'v[i] = x' o "
                "'d.put(k, x)'",
                line=ln, column=col,
            ))
            break
        for tipo, donde in llamado.hashes:
            concreto = type_service.substitute(tipo, mapa)
            if genericos and _is_bare_param(concreto, genericos):
                continue
            problem = self._hash_problem(concreto)
            if problem is None:
                continue
            error_class, message, _typ = problem
            self.ctx.error(error_class(
                f"'{nombre}' pide el hash de un '{format_type(concreto)}' "
                f"({donde}): {message}",
                line=ln, column=col,
            ))
            break
        for tipo, donde in llamado.sizes:
            concreto = type_service.substitute(tipo, mapa)
            if genericos and _is_bare_param(_core(concreto), genericos):
                continue
            message = self._size_problem(concreto)
            if message is None:
                continue
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{nombre}' pide el tamano de un '{format_type(concreto)}' "
                f"({donde}): {message}",
                line=ln, column=col,
            ))
            break

    def _propagate(self, campo: str, sigue_abierto) -> None:
        """Propaga ``campo`` del llamado al llamador cuando queda abierto en
        términos de los parámetros del llamador; con tope de iteraciones."""
        for _ in range(32):
            cambio = False
            for llamador, genericos, llamado, mapa, *_resto in self.ctx.instancias:
                pendientes = getattr(llamado, campo)
                if llamador is None or not genericos or not pendientes:
                    continue
                cubierto = _CONCEPT_OF_LIST.get(campo)
                env = self._symbol_env(llamador) if cubierto is not None else {}
                for tipo, donde in pendientes:
                    concreto = type_service.substitute(tipo, mapa)
                    actuales = getattr(llamador, campo)
                    if cubierto is not None \
                            and concreto.kind is TypeKind.NOMINAL \
                            and self._has_bound(concreto.name, cubierto, env):
                        # el llamador promete esa cota: ya se comprobó al llamarlo
                        continue
                    if sigue_abierto(concreto, genericos) \
                            and (concreto, donde) not in actuales:
                        setattr(llamador, campo, actuales + ((concreto, donde),))
                        cambio = True
            if not cambio:
                break
