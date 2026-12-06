"""Firmas y cuerpos de funciones y pruebas."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import nominal
from ...symbol_table import ScopeKind, Symbol, SymbolKind
from ..constants import _COPYING_PRIMITIVES


class FunctionDeclMixin:
    __slots__ = ()

    def bind_signature(self, fn: ast.FunctionDecl) -> None:
        """Enlaza y canonicaliza la firma de ``fn``, tenga cuerpo o no, y la
        guarda en su Symbol."""
        previous = self._enter_bounds(fn)
        self._signature_fn = fn
        try:
            for p in fn.params:
                self.types.bind(p)
            self.types.bind_return(fn)
        finally:
            self._signature_fn = None
        self._canonical_signature(fn)
        self._bound_env, self._env_params = previous

    def _declare_params(self, params, scope) -> None:
        """Declara los parámetros de una función o lambda en ``scope`` (``SEM002``
        si se repiten) y los anota como locales."""
        for p in params:
            symbol = Symbol(name=p.name, kind=SymbolKind.PARAM, ln=p.ln,
                            col=p.col, type=p.restype, mutable=True)
            if not scope.define_value(symbol):
                self.ctx.error(SemanticError.DuplicateSymbolError(
                    f"parámetro duplicado '{p.name}'", line=p.ln, column=p.col,
                ))
            else:
                self.locals[p.name] = symbol

    def resolve_function(self, fn: ast.FunctionDecl) -> None:
        """Resuelve el cuerpo de ``fn``; la firma ya la enlazó ``bind_signature``."""
        if fn.body is None:
            copia = _COPYING_PRIMITIVES.get(fn.name)
            if copia is not None and fn.type_params:
                self.ctx.copias[id(fn)] = [
                    (nominal(p), copia) for p in fn.type_params]
            return
        ctx = self.ctx
        ctx.current_fn = fn
        self.locals = {}
        ctx.fn_locals[id(fn)] = self.locals
        previous = self._enter_bounds(fn)

        ctx.push_scope(ScopeKind.FUNCTION, f"fn {fn.name}")
        self._declare_params(fn.params, ctx.scope)
        # el cuerpo comparte el scope de los parámetros; cada '{}' anida un BLOCK
        self._visit_statements(fn.body.statements)
        # '_stmt_block' no visita el cuerpo: sus comprobaciones van aquí
        self._capacity_overflow(fn.body.statements)
        self._unreachable_after_exit(fn.body.statements)
        self._unreleased_fields(fn)
        self._annotate_drops(fn.body)
        self._pop_scope()

        ctx.current_fn = None
        self.locals = None
        self._bound_env, self._env_params = previous

    def resolve_test(self, test: ast.TestDecl) -> None:
        """Resuelve un ``test "..." { }`` como el cuerpo de una función sin
        parámetros ni retorno, y sus cláusulas como bloques aparte."""
        ctx = self.ctx
        prev_fn = ctx.current_fn
        ctx.current_fn = None  # un test no tiene tipo de retorno
        self.locals = {}
        ctx.push_scope(ScopeKind.FUNCTION, f"test {test.name}")
        self._visit_statements(test.body.statements)
        self._capacity_overflow(test.body.statements)
        self._unreachable_after_exit(test.body.statements)
        self._annotate_drops(test.body)
        self._pop_scope()
        # las cláusulas no ven los locales del cuerpo, que ya murieron
        for clausula in (test.errfinally, test.finally_block):
            if clausula is not None:
                self._stmt_block(clausula)
        ctx.current_fn = prev_fn
        self.locals = None

    def _canonical_signature(self, fn: ast.FunctionDecl) -> None:
        """Guarda en el Symbol la firma ya canónica, con el scope de quien
        declara la función (los alias del llamador pueden ser otros)."""
        firma = self.ctx.fn_symbols.get(id(fn))
        if firma is None:
            return
        firma.param_types = tuple(p.restype for p in fn.params
                                  if p.restype is not None)
        if fn.return_restype is not None:
            firma.type = fn.return_restype

    def _owned_parameter(self, symbol: Symbol) -> bool:
        """¿La función posee (y destruye) este parámetro? Sí cuando toda
        llamada lo transfiere con ``move``: no en un ``hook`` ni en el
        receptor de un ``dunder``."""
        if self._lambdas and symbol.scope_id == self._lambdas[-1].sid:
            # parámetro de la lambda: se le cede con 'move', como a 'fn(R) -> X'
            return True
        fn = self.ctx.current_fn
        if fn is None or fn.specifier == "hook":
            return False
        if fn.specifier == "dunder" and fn.params and fn.params[0].name == symbol.name:
            return False
        return True
