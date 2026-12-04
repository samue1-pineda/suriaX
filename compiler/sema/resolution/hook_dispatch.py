"""Despacho de hooks: print/len/hash y demás sobre el tipo del valor.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, is_function
from typing import Optional
from .. import type_service
from ..extensions import format_type
from ..hooks import CALL_HOOKS, HookKind
from ..symbol_table import Symbol, SymbolKind
from .constants import _HASH, _INT, _STR_LEN, _PRINT, _PRINTABLE_PRIMITIVES, _VOID
from .node_utils import _text_of
from .type_utils import _bound_print, _core, _is_bare_param, _print_of_primitive


class HookDispatchMixin:
    __slots__ = ()

    def _type_hook(self, t: Optional[Type], kind: HookKind):
        """El hook ``kind`` del tipo nominal bajo ``t``, o ``None``. Se busca
        por el nombre del simbolo y por el canonico: un tipo de libreria se
        registra con uno y se nombra con el otro."""
        symbol = self._nominal_symbol(t)
        if symbol is None:
            return None
        return (self.ctx.table.lookup_hook(symbol.name, kind)
                or self.ctx.table.lookup_hook(
                    type_service.canonical_name(symbol, t.name if t else ""),
                    kind))

    def _call_hook_or_undefined(self, node: ast.Call, name: str,
                                first_arg, extra_args) -> Optional[Type]:
        """``print(x)``/``len(x)`` sin función declarada con ese nombre:
        despacho al hook del tipo del primer argumento. Si el tipo no se
        conoce, se deja pasar en silencio (cero falsos positivos)."""
        hook_kind = CALL_HOOKS.get(name)
        if hook_kind is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{name}' no está declarado",
                line=node.ln, column=node.col,
            ))
            for arg in node.args:
                self.visit_expr(arg)
            return None

        if hook_kind in (HookKind.MIN, HookKind.MAX):
            return self._call_range(node, name, hook_kind, first_arg,
                                    extra_args)

        # ARIDAD de las nativas (H02). 'print' es variadico, pero solo como
        # SENTENCIA (ahi lo descompone '_variadic_print'): en una expresion
        # 'print' no devuelve nada que usar, y aceptar varios argumentos
        # ahi seria escribir el primero y tirar el resto en silencio. 'len'
        # y 'hash' miden UN valor. Antes 'len("ab", "xyz")' daba 2, 'hash(1,
        # 2)' compilaba y 'print()' era RT006 al ejecutar.
        arity_error = None
        if hook_kind is HookKind.PRINT and not node.args:
            arity_error = ("'print' espera al menos 1 argumento: "
                           "'print(x)' o 'print(a, b, ...)' (separados por "
                           "un espacio)")
        elif hook_kind is HookKind.PRINT and len(node.args) > 1:
            arity_error = ("'print' con varios argumentos se escribe como "
                           "SENTENCIA ('print(a, b);'), no dentro de una "
                           "expresion: no devuelve un valor")
        elif hook_kind in (HookKind.LEN, HookKind.HASH) \
                and len(node.args) != 1:
            arity_error = (f"'{name}' espera 1 argumento, recibe "
                           f"{len(node.args)}")
        if arity_error is not None:
            self.ctx.error(SemanticError.CallArityError(
                arity_error, line=node.ln, column=node.col))
            for arg in node.args:
                self.visit_expr(arg)
            return _VOID if hook_kind is HookKind.PRINT else None

        arg_type = self.visit_expr(first_arg) if first_arg is not None else None
        for arg in extra_args:
            self.visit_expr(arg)
        # 'len' sobre un 'str' es NATIVO: una cadena tiene longitud sin que
        # ninguna libreria la declare, igual que '+' suma sin hook. Es la
        # unica forma de medirla — 'str' es primitivo y SEM006 prohibe
        # colgarle un '__len__'.
        if hook_kind is HookKind.LEN and arg_type is not None \
                and arg_type.kind is TypeKind.STR:
            node.hook = _STR_LEN
            return _INT
        if hook_kind is HookKind.HASH and arg_type is not None:
            return self._hash_of(node, arg_type)
        if is_function(_core(arg_type)):
            # 'print(g)' despacharia a un '__print__' que un valor funcion no
            # tiene: sin esto compilaba y era RT006 al ejecutar
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{name}' no está declarado y un valor función "
                f"('{format_type(arg_type)}') no define '__{name}__'"
                + (": para escribirla, usa un f-string ('{g}' escribe "
                   "'<fn nombre>')" if name == "print" else ""),
                line=node.ln, column=node.col,
            ))
            return None
        if hook_kind is HookKind.PRINT and arg_type is not None \
                and arg_type.kind in _PRINTABLE_PRIMITIVES:
            # 'print(5)': un PRIMITIVO se escribe como en un f-string, sin
            # salto de linea, igual que dentro de un generico con 'T: Print'
            # (decision del mantenedor: 'int' cumple 'Print' en todas
            # partes). Viaja como un HookRef cuyo dueño es el primitivo, la
            # misma forma que 'len' de un 'str'.
            node.hook = _print_of_primitive(arg_type)
            return _VOID
        owner = core_nominal_name(arg_type)
        if owner is None:
            if hook_kind in (HookKind.PRINT, HookKind.LEN):
                self._hook_on_non_nominal(node, name, arg_type)
            return None  # tipo desconocido: permisivo
        bare = _is_bare_param(_core(arg_type), self._generic_params())
        if bare and hook_kind is HookKind.PRINT \
                and self._has_bound(owner, _PRINT):
            # 'print(x)' con 'x: T' y 'T: Print': comprobado aqui; lo despacha
            # cada motor con el tipo de la instancia
            node.hook = _bound_print(owner)
            return _VOID
        hook = self.ctx.table.lookup_hook(owner, hook_kind)
        if hook is None:
            hint = (f": '{owner}' es un parametro de tipo; para escribirlo, "
                    f"declara la cota '<{owner}: Print>'"
                    if bare and hook_kind is HookKind.PRINT else "")
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{name}' no está declarado y '{owner}' no define "
                f"'__{name}__'{hint}",
                line=node.ln, column=node.col,
            ))
            return None
        node.hook = hook
        return hook.type

    def _hook_on_non_nominal(self, node: ast.Call, name: str,
                             arg_type: Optional[Type]) -> None:
        """``len(3)``, ``print(p)`` con ``p`` un ``int ptr``: SEM001.

        ``print(x)``/``len(x)`` sin una funcion con ese nombre despachan al
        hook (``__print__``/``__len__``) del TIPO de ``x``, y solo un tipo
        nominal puede declararlo (SEM006 prohibe colgarselo a un primitivo).
        Con un puntero o un ``T?`` no hay hook posible: compilaba y era
        RT006 ("'print' no esta ligado") al ejecutar. Dos excepciones no
        llegan aqui: ``len`` de un ``str`` y ``print`` de un PRIMITIVO
        (``print(5)``), que son nativos. Tipo desconocido: permisivo."""
        if arg_type is None or type_service.es_desconocido(arg_type):
            return
        core = _core(arg_type)
        if core is None or core.kind in (TypeKind.META, TypeKind.SELF,
                                         TypeKind.ERROR, TypeKind.NOMINAL):
            return
        written = format_type(arg_type)
        if name == "print":
            advice = ("'print(x)' escribe un primitivo (como un f-string) o un "
                      "tipo propio con '__print__'; para esto, un f-string "
                      "('#import io.stdp' y 'stdp.println(f\"{x}\")')")
        else:
            advice = ("'len' mide un 'str' y los tipos que declaran "
                      "'__len__'")
        self.ctx.error(SemanticError.UndefinedSymbolError(
            f"'{name}' no está declarado y un '{written}' no tiene "
            f"'__{name}__' (ningun tipo que no sea propio puede declararlo): "
            f"{advice}",
            line=node.ln, column=node.col,
        ))

    def _hash_of(self, node: ast.Call, t: Type) -> Optional[Type]:
        """``hash(x)``: NATIVO sobre ``int``/``bool``/``char``/``str``; un
        tipo propio lo da con su ``__hash__``; sobre un PARAMETRO de tipo
        (``hash(k)`` con ``k: K`` en un generico) lo decide cada motor con el
        tipo concreto, y si ese tipo no tiene hash el error es de ejecucion
        (RT011), igual que en el interprete."""
        while t.kind is TypeKind.ERROR and t.inner is not None:
            t = t.inner
        problem = self._hash_problem(t)
        if problem is not None:
            error_class, message, typ = problem
            self.ctx.error(error_class(message, line=node.ln, column=node.col))
            return typ
        primitivos = {TypeKind.INT: "int", TypeKind.BYTE: "int", TypeKind.BOOL: "bool",
                      TypeKind.CHAR: "char", TypeKind.STR: "str"}
        if t.kind in primitivos:
            node.hook = Symbol(name="__hash__", kind=SymbolKind.HOOK, ln=0, col=0,
                               type=_INT, hook_kind=HookKind.HASH,
                               hook_owner=primitivos[t.kind])
            return _INT
        owner = core_nominal_name(t)
        if owner is None:
            return None
        hook = self.ctx.table.lookup_hook(owner, HookKind.HASH)
        if hook is None:
            # un parametro de tipo (lo decide cada instancia: se anota) o un
            # enum sin datos (un entero, y se le calcula como a uno): el
            # backend lo resuelve con el tipo concreto
            if _is_bare_param(_core(t), self._generic_params()) \
                    and not self._has_bound(_core(t).name, _HASH):
                self._note_per_instance("hashes", _core(t),
                                        f"'hash({_text_of(node.args[0])})'",
                                        node)
            node.hook = Symbol(name="__hash__", kind=SymbolKind.HOOK, ln=0, col=0,
                               type=_INT, hook_kind=HookKind.HASH, hook_owner=owner)
            return _INT
        node.hook = hook
        return hook.type

    def _hash_problem(self, t: Type):
        """Por que un valor de tipo ``t`` NO tiene hash: ``(clase de error,
        mensaje, tipo de la expresion)``, o ``None`` si lo tiene o no se sabe.

        La comparten ``hash(x)`` con un tipo concreto y cada instancia de un
        generico que pide ``hash`` de su ``T`` (un ``Dictionary`` con esa
        clave): la misma regla y el mismo codigo dentro y fuera."""
        nucleo = t.inner if t.kind is TypeKind.NULLABLE and t.inner else t
        if nucleo.kind is TypeKind.FUNCTION:
            # se comparan por IDENTIDAD ('=='), pero un hash tendria que salir
            # de esa identidad, y no hay ninguna estable entre motores (la
            # direccion del codigo cambia de un motor a otro)
            return (ASTError.TypeMismatchError,
                    f"un valor funcion ('{format_type(t)}') no tiene hash: no "
                    "puede ser clave de un diccionario. Usa como clave algo que "
                    "la identifique (su nombre, un enum)", _INT)
        if t.kind is TypeKind.FLOAT:
            return (ASTError.TypeMismatchError,
                    "un 'float' no tiene hash: NaN no es igual a si mismo, y un "
                    "valor que no es igual a si mismo no puede ser clave", _INT)
        owner = core_nominal_name(t)
        if owner is None or _is_bare_param(_core(t), self._generic_params()):
            return None
        if self.ctx.table.lookup_hook(owner, HookKind.HASH) is not None:
            return None
        simbolo = self._nominal_symbol(t)
        if simbolo is not None and simbolo.kind is SymbolKind.ENUM and not any(
                m.param_types for m in (simbolo.members or {}).values()):
            return None         # un enum sin datos es un entero
        return (SemanticError.UndefinedSymbolError,
                f"'hash' no está declarado y '{owner}' no define '__hash__'",
                None)
