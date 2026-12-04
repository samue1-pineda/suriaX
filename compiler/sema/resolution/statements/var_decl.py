"""Declaración de variables: valor inicial, sin valor, capacidad de un contenedor."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import TypeKind
from ... import type_service
from ...extensions import format_type
from ...symbol_table import Symbol, SymbolKind
from ..node_utils import _integer_literal, _is_null_literal, _push_target


class VarDeclMixin:
    __slots__ = ()

    def _capacity_overflow(self, statements) -> None:
        """``int vec.Vector v[2];`` con tres ``push`` seguidos: SEM033.

        Se cuenta lo que NO depende de la ejecucion: los ``push`` que estan
        uno detras de otro en este mismo bloque, sin condicion ni bucle de por
        medio. Cualquier otro (dentro de un ``if``, de un ``while``, tras una
        llamada que pudo hacer lo suyo) no se mira — afirmar ahi que no cabe
        rechazaria programas correctos, y el vector ya lanza en ejecucion.

        Es una comprobacion LOCAL a proposito: no hay analisis de flujo en el
        frontend, y montarlo para esto seria pagar una infraestructura entera
        por el caso que se escribe al aprender.
        """
        capacidad: dict = {}
        for stmt in statements:
            if isinstance(stmt, ast.VarDecl):
                literal = _integer_literal(stmt.capacity)
                if literal is not None:
                    capacidad[stmt.name] = [literal, 0, stmt]
                else:
                    capacidad.pop(stmt.name, None)
                continue
            objetivo = _push_target(stmt)
            if objetivo is None:
                continue
            entrada = capacidad.get(objetivo)
            if entrada is None:
                continue
            entrada[1] += 1
            if entrada[1] > entrada[0]:
                self.ctx.error(SemanticError.ContainerOverflowError(
                    f"'{objetivo}' reservo {entrada[0]} espacio(s) y este es "
                    f"el push numero {entrada[1]}: esta fuera de los limites. "
                    f"Reserva mas en su declaracion "
                    f"('{objetivo}[{entrada[1]}]') o quita los que sobran",
                    line=stmt.ln, column=stmt.col,
                ))
                # una sola vez por variable: el resto de la cuenta diria lo
                # mismo con otro numero.
                capacidad.pop(objetivo, None)

    def _stmt_var_decl(self, node: ast.VarDecl) -> None:
        self._check_var_init(node)
        symbol = Symbol(name=node.name, kind=SymbolKind.VAR, ln=node.ln,
                        col=node.col, type=node.restype,
                        mutable=(node.qualifier != "const"))
        if not self.ctx.scope.define_value(symbol):
            self.ctx.error(SemanticError.DuplicateSymbolError(
                f"'{node.name}' ya está declarado en este scope",
                line=node.ln, column=node.col,
            ))
        elif self.locals is not None:
            self.locals[node.name] = symbol

    def _check_var_init(self, node: ast.VarDecl) -> None:
        if node.inferido:
            # el guardian sin nombre de un 'with': su tipo es el de su valor
            node.restype = self.visit_expr(node.value)
            self._has_owner(node.value)
            return
        # el tipo escrito se valida y canonicaliza PRIMERO: la comparacion de
        # abajo usa 'node.restype', y 'point.Point' y 'Point' son nominales
        # distintos que nunca unificarian. Una global ya lo hizo
        # ('bind_global_type'): enlazarla dos veces repetiria sus errores.
        if id(node) not in self._globals_bound:
            self.types.bind(node)
        if node.value is None:
            self._variable_without_value(node)
            return
        value_type = self.visit_expr(node.value)
        self._has_owner(node.value)   # el binding se queda con el valor
        self._no_owner_copy(node)
        if _is_null_literal(node.value):
            if not type_service.unify_literal_null(node.restype):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"'null' no es asignable a '{node.restype!r}' (no es nullable)",
                    line=node.ln, column=node.col,
                ))
        elif not self._accepts_value(
                node.restype, node.value, value_type,
                lambda e: setattr(node, "value", e)):
            self.ctx.error(ASTError.TypeMismatchError(
                f"no se puede inicializar '{node.name}' ({node.restype!r}) "
                f"con un valor de tipo '{value_type!r}'"
                f"{self._suggestion(node.restype, value_type)}",
                line=node.ln, column=node.col,
            ))

    #: el valor con que se sugiere empezar, por tipo primitivo: el NEUTRO de
    #: cada uno. Es solo el texto del consejo; el compilador no lo pone.
    _EXAMPLE_VALUE = {
        TypeKind.INT: "0", TypeKind.FLOAT: "0.0", TypeKind.BOOL: "false",
        TypeKind.STR: '""', TypeKind.CHAR: "' '", TypeKind.BYTE: "0",
    }

    def _variable_without_value(self, node: ast.VarDecl) -> None:
        """``var T x;`` sin ``= valor``: SEM040, en cualquier ámbito.

        Lo comparten el ``var`` local y el global (los dos pasan por
        ``_check_var_init``). No se inventa un valor por defecto: ese valor
        nadie lo escribió, y un olvido que corre en silencio es peor que uno
        que no compila (ver el docstring de ``UninitializedVariableError``)."""
        tipo = node.restype
        escrito = format_type(tipo) if tipo is not None else "su tipo"
        if tipo is not None and tipo.kind is TypeKind.NULLABLE:
            consejo = (f"si empieza sin valor, dilo: "
                       f"'{node.qualifier or 'var'} {escrito} {node.name} = null;'")
        elif tipo is not None and tipo.kind in self._EXAMPLE_VALUE:
            consejo = (f"escribe con qué empieza: '{node.qualifier or 'var'} "
                       f"{escrito} {node.name} = "
                       f"{self._EXAMPLE_VALUE[tipo.kind]};'")
        else:
            consejo = (f"escribe con qué empieza ('= ...' con un valor de tipo "
                       f"'{escrito}'), o declárala '{escrito}?' y '= null' si "
                       "todavía no lo hay")
        self.ctx.error(SemanticError.UninitializedVariableError(
            f"'{node.name}' se declara sin valor: toda variable nace con un "
            f"valor de su tipo ('{escrito}'), y sin él valdría 'null'. "
            f"{consejo[0].upper()}{consejo[1:]}",
            line=node.ln, column=node.col,
        ))
