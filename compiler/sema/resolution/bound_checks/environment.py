"""El entorno de cotas de un genérico."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Dict, Optional
from ... import bounds as _bounds
from ...bounds import BoundRef
from ...symbol_table import Symbol
from ..constants import _EQ
from ..type_utils import _core, _mentions_self


class BoundEnvironmentMixin:
    __slots__ = ()

    def _enter_bounds(self, fn: ast.FunctionDecl):
        """Pone el entorno de cotas de ``fn`` (su firma y su cuerpo) y
        devuelve el anterior, para restaurarlo al salir."""
        previous = (self._bound_env, self._env_params)
        symbol = self.ctx.fn_symbols.get(id(fn))
        receiver = fn.params[0].restype if fn.params else None
        self._bound_env = self._bound_env_for(symbol, receiver)
        self._env_params = self._generics_of(fn)
        return previous

    def _enter_type_bounds(self, node):
        """Pone el entorno de un ``struct``/``enum`` genérico (sus propias
        cotas) y devuelve el anterior."""
        previous = (self._bound_env, self._env_params)
        symbol = self.ctx.scope.resolve_type(node.name)
        self._bound_env = {name: frozenset(refs) for name, refs in
                           (symbol.type_bounds if symbol is not None else ())}
        self._env_params = frozenset(node.type_params or ())
        return previous

    def _bound_env_for(self, symbol: Optional[Symbol],
                       receiver: Optional[Type]) -> Dict[str, frozenset]:
        """Qué promete cada parámetro de tipo dentro de una función: sus cotas
        escritas y las implícitas de su receptor genérico."""
        env: Dict[str, set] = {}
        for name, refs in (symbol.type_bounds if symbol is not None else ()):
            env.setdefault(name, set()).update(refs)
        core = _core(receiver)
        if core is not None and core.kind is TypeKind.NOMINAL and core.args:
            declared = self._nominal_symbol(core)
            if declared is not None and declared.type_bounds:
                by_param = dict(declared.type_bounds)
                for param, arg in zip(declared.type_params, core.args):
                    if param in by_param and arg.kind is TypeKind.NOMINAL \
                            and not arg.args and arg.name:
                        env.setdefault(arg.name, set()).update(by_param[param])
        return {name: frozenset(refs) for name, refs in env.items()}

    def _has_bound(self, param: str, ref: BoundRef,
                   env: Optional[Dict[str, frozenset]] = None) -> bool:
        """¿``param`` promete ``ref`` en el entorno en curso? ``Eq`` lo cumple todo tipo."""
        if ref == _EQ:
            return True
        return ref in (self._bound_env if env is None else env).get(param, ())

    def _bound_methods(self, param: str, member: str) -> list:
        """``[(BoundRef, TraitSig)]``: los métodos ``member`` que prometen los
        traits de las cotas de ``param``."""
        found = []
        for ref in self._bound_env.get(param, ()):
            if ref.kind != _bounds.TRAIT:
                continue
            for sig in self.ctx.table.traits.get(ref.written, ()):
                if sig.name == member and sig.params \
                        and _mentions_self(sig.params[0]):
                    found.append((ref, sig))
        return found

    def _symbol_env(self, symbol: Symbol) -> Dict[str, frozenset]:
        """El entorno de cotas de una función a partir de su Symbol (sin AST)."""
        receiver = symbol.param_types[0] if symbol.param_types else None
        return self._bound_env_for(symbol, receiver)
