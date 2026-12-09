"""Despacho de hooks (``print``, ``len``, ``hash``...) sobre el tipo del valor."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, is_function
from typing import Optional
from ..context import SemanticContext
from .. import type_service
from ..extensions import format_type
from ..hooks import CALL_HOOKS, HookKind
from ..symbol_table import Symbol, SymbolKind
from .constants import _HASH, _INT, _STR_LEN, _PRINT, _PRINTABLE_PRIMITIVES, _VOID
from .node_utils import _text_of
from .type_utils import _bound_print, _core, _is_bare_param, _print_of_primitive, opaque_error_use


class HookDispatchMixin:
    ctx: SemanticContext   # lo pone ScopeResolver

    __slots__ = ()

    def _type_hook(self, t: Optional[Type], kind: HookKind):
        """El hook ``kind`` del nominal bajo ``t``, o ``None`` (por nombre y por canónico)."""
        symbol = self._nominal_symbol(t)
        if symbol is None:
            return None
        return (self.ctx.table.lookup_hook(symbol.name, kind)
                or self.ctx.table.lookup_hook(
                    type_service.canonical_name(symbol, t.name if t else ""),
                    kind))

    def _call_hook_or_undefined(self, node: ast.Call, name: str,
                                first_arg, extra_args) -> Optional[Type]:
        """``print(x)``/``len(x)``/``hash(x)``... sin función con ese nombre:
        despacha al hook del tipo del primer argumento. Tipo desconocido: pasa."""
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

        # 'print' es variádico solo como sentencia; 'len' y 'hash' miden un valor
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
        # 'len' de un 'str' es nativo: a un primitivo no se le cuelga un hook
        if hook_kind is HookKind.LEN and arg_type is not None \
                and arg_type.kind is TypeKind.STR:
            node.hook = _STR_LEN
            return _INT
        if hook_kind is HookKind.HASH and arg_type is not None:
            return self._hash_of(node, arg_type)
        if is_function(_core(arg_type)):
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
            # un primitivo cumple 'Print': HookRef con el primitivo como dueño
            node.hook = _print_of_primitive(arg_type)
            return _VOID
        owner = core_nominal_name(arg_type)
        if owner is None:
            if hook_kind in (HookKind.PRINT, HookKind.LEN):
                self._hook_on_non_nominal(node, name, arg_type)
            return None  # tipo desconocido
        bare = _is_bare_param(_core(arg_type), self._generic_params())
        if bare and hook_kind is HookKind.PRINT \
                and self._has_bound(owner, _PRINT):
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
        """SEM001 para ``len(3)`` o ``print(p)`` con ``p`` un ``int ptr``: solo
        un tipo nominal puede declarar el hook."""
        if arg_type is None or type_service.es_desconocido(arg_type):
            return
        opaque = opaque_error_use(arg_type, f"'{name}(...)'", node)
        if opaque is not None:
            self.ctx.error(opaque)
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
        """``hash(x)``: nativo en ``int``/``byte``/``bool``/``char``/``str``,
        ``__hash__`` en un tipo propio; sobre un parámetro de tipo se anota y
        lo decide cada instancia."""
        opaque = opaque_error_use(t, "'hash(...)'", node)
        if opaque is not None:
            self.ctx.error(opaque)
            return _INT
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
            # parámetro de tipo o enum sin datos: lo resuelve el tipo concreto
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
        """Por qué ``t`` no tiene hash: ``(clase de error, mensaje, tipo)``, o
        ``None`` si lo tiene o no se sabe. Se usa también por instancia."""
        nucleo = t.inner if t.kind is TypeKind.NULLABLE and t.inner else t
        if nucleo.kind is TypeKind.FUNCTION:
            # su identidad no es estable entre motores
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
