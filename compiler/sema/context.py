"""Estado compartido que viaja por referencia entre las pasadas de la Semántica."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from compiler.syntax import ast_nodes as ast
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore

from .hooks import HOOK_SPECS
from .symbol_table import Scope, ScopeKind, Symbol, SymbolTable


class SemanticContext:
    """Tabla, scope actual, diagnósticos y registros que las pasadas comparten."""

    __slots__ = (
        "table",
        "unit",
        "scope",
        "current_fn",
        "errors",
        "notes",
        "source_path",
        "config",
        "fn_locals",
        "fn_symbols",
        "loaded_libraries",
        "hook_specs",
        "copias",
        "ordenes",
        "elem_borrows",
        "hashes",
        "sizes",
        "instancias",
    )

    def __init__(
        self,
        table: SymbolTable,
        *,
        source_path: Optional[str] = None,
        config: Optional[dict] = None,
        unit: str = "",
    ) -> None:
        self.table = table
        # alias del '#export' de la unidad ('' = programa principal); ver 'qualify'
        self.unit = unit
        self.scope: Scope = table.global_scope
        self.current_fn: Optional[ast.FunctionDecl] = None
        self.errors: List[Any] = []
        # avisos no-error: dicts {code, message, file, line, column}
        self.notes: List[dict] = []
        self.source_path = source_path
        self.config = config
        # id(FunctionDecl) -> {nombre: Symbol}; lo llena la resolución para
        # que memory_check no tenga que reconstruir scopes
        self.fn_locals: Dict[int, Dict[str, Symbol]] = {}
        # id(FunctionDecl) -> su Symbol; la resolución le guarda la firma
        # canónica, que en 'collect' todavía estaba tal como se escribió
        self.fn_symbols: Dict[int, Symbol] = {}
        # id(FunctionDecl) -> copias de un valor genérico que hace su cuerpo;
        # junto con 'instancias' decide qué instancia copiaría un valor con
        # destructor (SEM038). 'ordenes' (SEM039), 'elem_borrows', 'hashes' y
        # 'sizes' tienen la misma forma y se deciden igual.
        self.copias: Dict[int, List[Any]] = {}
        self.ordenes: Dict[int, List[Any]] = {}
        self.elem_borrows: Dict[int, List[Any]] = {}
        self.hashes: Dict[int, List[Any]] = {}
        self.sizes: Dict[int, List[Any]] = {}
        self.instancias: List[Any] = []
        # alias -> ruta de cada .libsrx cargada (un .phir por unidad)
        self.loaded_libraries: Dict[str, str] = {}
        # vocabulario de hooks de esta compilación: el fijo más el del proyecto
        self.hook_specs: Dict[str, Any] = dict(HOOK_SPECS)
        extensiones = (config or {}).get("_extensions")
        if extensiones is not None:
            from .extensions import build_vocabulary
            aportados, problemas = build_vocabulary(extensiones)
            # una extensión no redefine el vocabulario fijo (EXT027)
            for nombre, spec in aportados.items():
                if nombre not in self.hook_specs:
                    self.hook_specs[nombre] = spec
            self.notes.extend(problemas)

    def push_scope(self, kind: ScopeKind, label: str = "") -> Scope:
        """Abre un scope hijo del actual y lo registra en ``table.scopes``.

        ``label`` dice de quién es (``'main'``, un ``while``); solo sirve
        para dibujar el árbol de scopes.
        """
        self.scope = Scope(kind=kind, parent=self.scope,
                           sid=len(self.table.scopes), label=label)
        self.table.scopes.append(self.scope)
        return self.scope

    def usar(self, symbol: Symbol, ln: int, col: int) -> None:
        """Anota que ``symbol`` se usa en ``(ln, col)``.

        Se llama donde el nombre se resuelve: es el único sitio que sabe a
        qué símbolo apunta.
        """
        self.table.uses.setdefault(id(symbol), []).append((ln, col))

    def pop_scope(self) -> None:
        assert self.scope.parent is not None, "pop del scope global"
        self.scope = self.scope.parent

    def qualify(self, name: str) -> str:
        """El nombre canónico (``<unidad>.<Nombre>``) de un tipo de esta unidad.

        Un nombre que ya viene calificado es de otra unidad y se devuelve tal cual.
        """
        if not self.unit or "." in name:
            return name
        return f"{self.unit}.{name}"

    def error(self, exc: Any) -> None:
        self.errors.append(exc)


__all__ = ["SemanticContext"]
