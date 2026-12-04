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
        """Las cotas de un TIPO generico usado en una anotacion o un literal
        (lo llama ``TypeBinder``): ``Arbol<Punto, int>`` con ``Arbol<K: Ord,
        V>`` es un error ahi mismo, no al usar el arbol."""
        declared = dict(symbol.type_bounds)
        # dentro de una FUNCION (su cuerpo o su firma), 'Ord' y 'Hash' que el
        # parametro no promete se comprueban POR INSTANCIA, como al llamar a
        # una funcion acotada (decision del mantenedor, A06). En la
        # declaracion de un struct o un enum no hay instancia de funcion que
        # lo decida: ahi sigue siendo SEM043.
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
        """Las cotas de un GENERICO instanciado en una llamada, DESPUES de
        ligar (o deducir) sus argumentos de tipo. ``origins`` dice de donde
        salio cada uno que se dedujo ('el argumento 2', 'el receptor').

        Un argumento que es un parametro de tipo del llamador cumple lo que
        el llamador promete. Si no lo promete, ``Ord`` y ``Hash`` pasan a su
        comprobacion POR INSTANCIA (lo de siempre sin cota: un generico sin
        cota que ordena su ``T`` se sigue comprobando en cada instancia); lo
        demas es ``SEM043`` aqui, porque no hay instancia que lo arregle.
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
        """``x.metodo(...)`` con ``x: T`` (o ``T ptr``) y ``T`` con cotas.

        Lo que prometen las cotas se puede pedir: el ``print`` de ``Print`` y
        cada metodo de un trait (dunder o de ``@impl``), comprobado aqui, en
        la DEFINICION, con la firma del trait (``self`` -> ``T``). Quien lo
        ejecuta lo despacha por el tipo que ``T`` tenga en esa instancia; el
        HIR lo dice con un ``HookRef`` cuyo dueño es el parametro (``T``),
        igual que ``hash(x)``. Devuelve ``_NOT_BOUND`` si ninguna cota lo
        promete (entonces es ``SEM043``, como sin cota)."""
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
