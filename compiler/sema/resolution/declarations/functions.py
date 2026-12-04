"""Firmas y cuerpos de funciones y pruebas."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import nominal
from ...symbol_table import ScopeKind, Symbol, SymbolKind
from ..constants import _COPYING_PRIMITIVES


class FunctionDeclMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # funciones y statements
    # ------------------------------------------------------------------ #
    def bind_signature(self, fn: ast.FunctionDecl) -> None:
        """Enlaza y canoniza la FIRMA de ``fn`` (ver :func:`run`).

        Se valida siempre, cuerpo o no: un prototipo con un tipo inexistente
        en sus parametros es igual de erroneo, y es la forma en que una
        libreria declara lo que el host implementa.
        """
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
        """Declara los parametros de una funcion o de una lambda en ``scope``
        (un nombre repetido es ``SEM002``) y los anota como locales."""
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
        # la firma ya se enlazó en 'bind_signature' (primera vuelta de 'run').
        # prototipo (sin cuerpo): no hay statements que resolver.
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
        # el cuerpo comparte el scope FUNCTION (los params son visibles);
        # cada '{}' interno anida su propio BLOCK.
        self._visit_statements(fn.body.statements)
        # el cuerpo comparte el scope FUNCTION, asi que sus drops -- y la
        # cuenta de capacidad -- se hacen aqui y no en '_stmt_block' (que
        # nunca lo visita).
        self._capacity_overflow(fn.body.statements)
        self._unreachable_after_exit(fn.body.statements)
        self._unreleased_fields(fn)
        self._annotate_drops(fn.body)
        self._pop_scope()

        ctx.current_fn = None
        self.locals = None
        self._bound_env, self._env_params = previous

    def resolve_test(self, test: ast.TestDecl) -> None:
        """Cuerpo de un ``test "..." { }``: se valida como un scope propio
        (sin params, sin retorno), igual que el cuerpo de una funcion. El
        runner lo ejecuta; la compilacion normal solo lo valida."""
        ctx = self.ctx
        prev_fn = ctx.current_fn
        ctx.current_fn = None  # un 'return' dentro de un test no tiene retorno
        self.locals = {}
        ctx.push_scope(ScopeKind.FUNCTION, f"test {test.name}")
        self._visit_statements(test.body.statements)
        # lo que muere al terminar el cuerpo, como en una funcion: sin esto un
        # local con destructor declarado en una prueba no se destruia nunca
        self._capacity_overflow(test.body.statements)
        self._unreachable_after_exit(test.body.statements)
        self._annotate_drops(test.body)
        self._pop_scope()
        # las clausulas: cada una un bloque corriente, con SU ambito (no ven
        # los locales del cuerpo, que ya murieron)
        for clausula in (test.errfinally, test.finally_block):
            if clausula is not None:
                self._stmt_block(clausula)
        ctx.current_fn = prev_fn
        self.locals = None

    def _canonical_signature(self, fn: ast.FunctionDecl) -> None:
        """Guarda en el Symbol la firma YA enlazada (canonica).

        'collect' registra la funcion con las anotaciones tal como se
        escribieron, porque en la pasada 1 todavia no se pueden resolver todas.
        Las variables y los campos se canonicalizan al enlazarse, y la firma
        no: 'fn hace() -> vec.Vector<int>' devolvia 'vec.Vector<int>', y
        guardarlo en un 'var vec.Vector<int>' (canonico: 'vector.Vector<int>')
        era AST006 entre dos nombres del MISMO tipo. Pasaba con cualquier
        funcion cuya firma usara un generico de una libreria — el
        contenedor mas usado de la stdlib.

        Se hace aqui, con el scope de QUIEN DECLARA la funcion: canonizar en
        cada llamada usaria los alias del llamador, que pueden no existir o
        significar otra cosa. Los parametros de tipo ('T') quedan tal cual.
        """
        firma = self.ctx.fn_symbols.get(id(fn))
        if firma is None:
            return
        firma.param_types = tuple(p.restype for p in fn.params
                                  if p.restype is not None)
        if fn.return_restype is not None:
            firma.type = fn.return_restype

    def _owned_parameter(self, symbol: Symbol) -> bool:
        """¿Este parametro lo posee (y lo destruye) la funcion que lo declara?

        Solo cuando TODA llamada esta obligada a transferirlo con ``move``,
        porque solo entonces el llamador ya no es dueño:

        - un ``hook`` NO: lo invoca el compilador (``cast<T>(x)``,
          ``v[i] = x``) pasando el valor por nombre, y ahi nadie puede
          escribir ``move``. Su parametro sigue siendo una copia prestada.
        - el RECEPTOR de un metodo (primer parametro de un ``dunder``) NO:
          ``x.m()`` lo pasa implicitamente.

        Un parametro ``T`` SI: en la llamada ``T`` ya es un tipo concreto y
        SEM032 exige ``move`` si tiene destructor, asi que la funcion es su
        dueña. Su drop es POR TIPO (``_annotate_drops``).
        """
        if self._lambdas and symbol.scope_id == self._lambdas[-1].sid:
            # un parametro de la LAMBDA: quien la llama le cede lo que pasa
            # por valor con 'move' (SEM032), como a cualquier 'fn(R) -> X'
            return True
        fn = self.ctx.current_fn
        if fn is None or fn.specifier == "hook":
            return False
        if fn.specifier == "dunder" and fn.params and fn.params[0].name == symbol.name:
            return False
        return True
