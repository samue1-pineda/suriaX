"""Comprobar las cotas de un tipo y de una llamada."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, nominal
from ... import traits as _traits
from ...bounds import bounds_text
from ...extensions import format_type
from ...symbol_table import Symbol, SymbolKind
from ..constants import _FROM_RECEIVER, _HASH, _NOT_BOUND, _ORD, _PRINT, _VOID
from ..node_utils import _text_of
from ..records import _Where
from ..type_utils import _bound_print, _core, _is_bare_param, _is_pointer


class BoundCheckingMixin:
    __slots__ = ()

    def _check_type_bounds(self, symbol: Symbol, args, ln: int,
                           col: int) -> None:
        """Las cotas de un tipo genérico usado en una anotación o un literal
        (``Arbol<Punto, int>`` con ``Arbol<K: Ord, V>``); lo llama ``TypeBinder``."""
        declared = dict(symbol.type_bounds)
        # en una función, 'Ord' y 'Hash' no prometidos se comprueban por
        # instancia; en un struct o enum no hay instancia: SEM043
        fn = self.ctx.current_fn or self._signature_fn
        for param, arg in zip(symbol.type_params, args):
            for ref in declared.get(param, ()):
                if _is_bare_param(arg, self._env_params):
                    if self._has_bound(arg.name, ref):
                        continue
                    if fn is not None and ref in (_ORD, _HASH):
                        self._note_per_instance(
                            "ordenes" if ref == _ORD else "hashes", arg,
                            f"'{symbol.name}<...>' pide '{param}: "
                            f"{ref.written}'", _Where(ln, col), fn)
                        continue
                    if not self._has_bound(arg.name, ref):
                        self._missing_bound(
                            arg.name, ref,
                            f"'{symbol.name}' pide '{param}: "
                            f"{bounds_text(declared[param])}'", ln, col)
                    continue
                failure = self._bound_failure(arg, ref)
                if failure is not None:
                    error_class, why = failure
                    self.ctx.error(error_class(
                        f"'{symbol.name}<...>' pide '{param}: "
                        f"{bounds_text(declared[param])}', y '{param}' es "
                        f"'{format_type(arg)}': {why}",
                        line=ln, column=col,
                    ))

    def _check_bounds(self, symbol: Symbol, mapa: dict, node, name: str,
                      origins: dict) -> None:
        """Las cotas de un genérico instanciado en una llamada, con sus
        argumentos de tipo ya ligados. ``origins`` dice de dónde salió cada
        uno que se dedujo.

        Un parámetro de tipo del llamador que no promete ``Ord``/``Hash``
        pasa a la comprobación por instancia; lo demás es ``SEM043``.
        """
        if not symbol.type_bounds or not mapa:
            return
        genericos = self._generic_params()
        for param, refs in symbol.type_bounds:
            arg = mapa.get(param)
            if arg is None:
                continue
            for ref in refs:
                if _is_bare_param(arg, genericos):
                    if self._has_bound(arg.name, ref):
                        continue
                    asks = f"'{name}' pide '{param}: {ref.written}'"
                    if ref == _ORD:
                        self._note_per_instance("ordenes", arg, asks, node)
                    elif ref == _HASH:
                        self._note_per_instance("hashes", arg, asks, node)
                    else:
                        self._missing_bound(arg.name, ref, asks,
                                            node.ln, node.col)
                    continue
                failure = self._bound_failure(arg, ref)
                if failure is None:
                    continue
                error_class, why = failure
                origin = origins.get(param)
                if origin == _FROM_RECEIVER:
                    came = f"es '{format_type(arg)}' (el del receptor)"
                elif origin:
                    came = f"se dedujo como '{format_type(arg)}' desde {origin}"
                else:
                    came = f"es '{format_type(arg)}'"
                self.ctx.error(error_class(
                    f"'{name}' pide '{param}: {bounds_text(refs)}', y "
                    f"'{param}' {came}: {why}",
                    line=node.ln, column=node.col,
                ))

    def _call_on_bounded_param(self, node: ast.Call, callee: ast.MemberAccess,
                               obj_type: Type, arg_types: list):
        """``x.metodo(...)`` con ``x: T`` y ``T`` acotado: se comprueba contra
        la firma del trait y se anota un ``HookRef`` cuyo dueño es ``T``.

        Devuelve ``_NOT_BOUND`` si ninguna cota lo promete.
        """
        param = _core(obj_type).name
        member = callee.member
        if member == "print" and not node.args \
                and self._has_bound(param, _PRINT):
            node.hook = _bound_print(param)
            return _VOID
        found = self._bound_methods(param, member)
        if not found:
            return _NOT_BOUND
        firmas = {(sig.params, sig.ret) for _ref, sig in found}
        if len(firmas) > 1:
            names = ", ".join(sorted({ref.written for ref, _sig in found}))
            self.ctx.error(SemanticError.TraitNotSatisfiedError(
                f"'{member}' sobre un '{param}' lo piden varios traits de sus "
                f"cotas ({names}) con firmas distintas: ningun tipo puede "
                "cumplirlos a la vez",
                line=node.ln, column=node.col,
            ))
            return None
        _ref, sig = found[0]
        me = nominal(param)
        expected = tuple(_traits.subst_self(p, me) for p in sig.params)
        result = _traits.subst_self(sig.ret, me) if sig.ret is not None else _VOID
        receiver = expected[0]
        if _is_pointer(receiver) and receiver.mut:
            self._check_writable(
                callee.obj, f"llamar a '{_text_of(callee.obj)}.{member}(...)', "
                "que modifica su receptor (lo declara "
                f"'{format_type(receiver)}'),", node)
        self._mark_function_args(node, expected[1:])
        self._check_args(f"{param}.{member}", node, expected[1:], arg_types)
        node.hook = Symbol(name=member, kind=SymbolKind.DUNDER, ln=0, col=0,
                           type=result, param_types=expected,
                           hook_owner=param)
        return result
