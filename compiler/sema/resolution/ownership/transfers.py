"""Transferencias: argumentos, globales y campos con dueño."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, core_nominal_name
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import SymbolKind
from ..node_utils import _name_text, _text_of
from ..type_utils import _is_pointer


class TransfersMixin:
    __slots__ = ()

    def _transferred_argument(self, funcion: str, index: int, arg,
                               param_type: Optional[Type]) -> None:
        """SEM032: pasar por nombre a un parámetro por valor algo con
        destructor; hace falta ``move``. Un temporal no lo necesita."""
        if _is_pointer(param_type):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(param_type, genericos):
            # en un genérico la copia la decide la instancia (SEM038)
            self._has_owner(arg)
            if self._is_place(arg):
                self._record_copy(param_type, arg)
            return
        if not type_service.owns_resources(param_type, self.ctx.scope,
                                           self.ctx.table):
            return
        # el parámetro es dueño: un temporal pasado aquí ya no es temporal
        self._has_owner(arg)
        if not self._is_place(arg):
            return
        nombre = _text_of(arg)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"argumento {index} de '{funcion}': '{nombre}' es de tipo "
            f"'{param_type!r}', que tiene destructor, y el parametro lo recibe "
            f"por valor (se convierte en su dueño). Transfierelo con 'move' "
            f"('move {nombre}') o declara el parametro como puntero "
            f"('{param_type!r} ptr') si solo lo quieres leer",
            line=getattr(arg, "ln", 0), column=getattr(arg, "col", 0),
        ))

    def _no_owner_copy(self, node: ast.VarDecl) -> None:
        """SEM032: ``var R b = a;`` con ``R`` con destructor y ``a`` un lugar
        (variable, campo, elemento); la transferencia se escribe con ``move``."""
        valor = node.value
        if not self._is_place(valor):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(node.restype, genericos) \
                and not _is_pointer(node.restype):
            self._record_copy(node.restype, valor)
            return
        if not type_service.owns_resources(node.restype, self.ctx.scope,
                                           self.ctx.table):
            return
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{node.name}' recibiría un valor de '{node.restype!r}', que "
            "tiene destructor: ligarlo dejaría DOS dueños del mismo recurso y "
            f"lo destruiría dos veces. Transfiérelo con 'move' "
            f"('var {node.restype!r} {node.name} = move ...;') o toma un "
            "puntero si solo quieres leerlo",
            line=node.ln, column=node.col,
        ))

    def _no_owned_global_copy(self, valor, tipo: Optional[Type],
                                       como: str) -> None:
        """SEM032: ``return g;`` / ``throw g;`` (o un campo suyo) con ``g``
        global y un tipo con destructor: entregaría una copia de un dueño vivo."""
        if not isinstance(valor, (ast.Identifier, ast.MemberAccess)) \
                or not self._is_place(valor) \
                or self._borrow_of(valor) is not None:
            return
        if not type_service.owns_resources(tipo, self.ctx.scope, self.ctx.table):
            return
        global_ = self._global_of(valor)
        if global_ is None:
            return
        ruta = _text_of(valor)
        verbo = "devolverla" if como == "return" else "lanzarla"
        leer = (f"; para dejarla leer, devuelve un puntero "
                f"('{format_type(tipo)} ptr') con 'return &{ruta};'"
                if como == "return" else "")
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{como} {ruta}': '{global_}' es una variable global de tipo con "
            f"destructor ('{format_type(tipo)}'), y {verbo} por valor "
            "entregaría una COPIA: la copia y la global serían dos dueños del "
            "mismo recurso, que se destruiría dos veces. Para entregarla, "
            f"'{como} move {ruta};' (la global queda movida){leer}",
            line=valor.ln, column=valor.col,
        ))

    def _global_of(self, expr) -> Optional[str]:
        """El nombre de la variable GLOBAL en la raíz de la ruta ``expr``
        (``g`` en ``g.a.b``; ``lib.g`` si es la de una librería), o ``None``
        si la raíz es local, un parámetro o no es una variable."""
        raiz = expr
        while isinstance(raiz, ast.MemberAccess):
            base = self._import_chain_symbol(raiz.obj)
            if base is not None:
                # 'lib.g': global de una librería importada
                miembro = (base.members or {}).get(raiz.member)
                if miembro is not None and miembro.kind is SymbolKind.VAR:
                    return _text_of(raiz)
                return None
            raiz = raiz.obj
        if not isinstance(raiz, ast.Identifier):
            return None
        simbolo = self.ctx.scope.resolve_value(raiz.name)
        if simbolo is None or simbolo.kind is not SymbolKind.VAR:
            return None
        if self.ctx.table.global_scope.values.get(raiz.name) is not simbolo:
            return None
        return raiz.name

    def _null_coalesce_ownership(self, node: ast.BinaryOp,
                                 contenido: Type) -> None:
        """``x ?? d`` copia el contenido de ``x``: SEM032 si tiene destructor."""
        if _is_pointer(contenido):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(contenido, genericos):
            self._record_copy(contenido, node.left)
            return
        if not type_service.owns_resources(contenido, self.ctx.scope,
                                           self.ctx.table):
            return
        escrito = _name_text(node.left) or "x"
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"'{escrito} ?? ...' entregaria una COPIA del "
            f"contenido, de tipo '{contenido!r}', que tiene destructor: el "
            "original y la copia serian dos dueños del mismo recurso, que se "
            "destruiria dos veces. Desenvuelvelo con 'match', que lo PRESTA "
            "('match (x) { case null { ... } case v { ... } }')",
            line=node.ln, column=node.col,
        ))

    def _owner_assignment(self, node: ast.Assignment,
                             destino: Optional[Type]) -> None:
        """Asignar sobre algo que posee marca ``drops_old`` (el valor viejo
        muere tras evaluar el nuevo); asignar un dueño por nombre es SEM032."""
        if destino is None or _is_pointer(destino):
            return
        genericos = self._generic_params()
        generico = bool(genericos) and type_service.mentions_param(destino, genericos)
        if not generico and not type_service.owns_resources(
                destino, self.ctx.scope, self.ctx.table):
            return
        node.drops_old = True
        valor = node.value
        if not self._is_place(valor):
            return
        if generico:
            self._record_copy(destino, valor)
            return
        nombre = _text_of(valor)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"se asigna '{nombre}', de tipo '{destino!r}', que tiene "
            "destructor: asignarlo dejaría DOS dueños del mismo recurso y lo "
            f"destruiría dos veces. Transfiérelo con 'move' ('= move "
            f"{nombre}') o toma un puntero si solo quieres leerlo",
            line=node.ln, column=node.col,
        ))

    def _owner_field(self, fname: str, valor,
                        tipo: Optional[Type]) -> None:
        """SEM032: ``T{ campo: x }`` con ``x`` un dueño por nombre."""
        if tipo is None or _is_pointer(tipo) or not self._is_place(valor):
            return
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(tipo, genericos):
            self._record_copy(tipo, valor)
            return
        if not type_service.owns_resources(tipo, self.ctx.scope, self.ctx.table):
            return
        nombre = _text_of(valor)
        self.ctx.error(SemanticError.ImplicitOwnershipCopyError(
            f"el campo '{fname}' recibiría '{nombre}', de tipo '{tipo!r}', que "
            "tiene destructor: dejaría DOS dueños del mismo recurso. "
            f"Transfiérelo con 'move' ('{fname}: move {nombre}')",
            line=getattr(valor, "ln", 0), column=getattr(valor, "col", 0),
        ))

    def _owner_of_name(self, expr) -> Optional[str]:
        """Nombre canónico del tipo que nombra ``expr`` (un tipo, o si no, un valor)."""
        escrito = _name_text(expr)
        if escrito is None:
            return None
        resultado = type_service.lookup_type_path(escrito, self.ctx.scope)
        if resultado.status is type_service.TypeLookup.OK:
            return type_service.canonical_name(resultado.symbol, escrito)
        valor = self.ctx.scope.resolve_value(escrito) \
            if "." not in escrito else None
        if valor is None or valor.type is None:
            return None
        return core_nominal_name(self._canonical(valor.type))
