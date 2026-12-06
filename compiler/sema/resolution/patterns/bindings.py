"""Lo que liga un patrón."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, unwrap
from typing import Optional
from ... import type_service
from ...symbol_table import Symbol, SymbolKind


class PatternBindingsMixin:
    __slots__ = ()

    def _no_shadowed_pattern_names(self, body) -> None:
        """SEM002: el primer nivel de la rama redeclara un nombre que liga su
        patrón (``case v { var str v = ...; }``)."""
        if not isinstance(body, ast.Block):
            return
        bound = self.ctx.scope.values
        for stmt in body.statements:
            if isinstance(stmt, ast.VarDecl) and stmt.name in bound:
                self.ctx.error(SemanticError.DuplicateSymbolError(
                    f"'{stmt.name}' ya está declarado en este scope: lo liga "
                    "el patron de este 'case'. Usa otro nombre",
                    line=stmt.ln, column=stmt.col,
                ))

    def _bind_pattern_payload(self, patron: ast.Call, variante: Symbol) -> None:
        """Declara los nombres de ``case Nodo.Literal(n)`` con el tipo de su payload."""
        esperados = variante.param_types or ()
        if len(patron.args) != len(esperados):
            self.ctx.error(SemanticError.CallArityError(
                f"la variante '{variante.name}' lleva {len(esperados)} "
                f"valor(es) y el patron liga {len(patron.args)}",
                line=patron.ln, column=patron.col,
            ))
            return
        for arg, tipo in zip(patron.args, esperados):
            if not isinstance(arg, ast.Identifier):
                self.ctx.error(SemanticError.UndefinedSymbolError(
                    "un patron de variante liga NOMBRES, no expresiones: "
                    f"escribe 'case {variante.name}(x)' y compara dentro",
                    line=getattr(arg, "ln", patron.ln),
                    column=getattr(arg, "col", patron.col),
                ))
                continue
            if not self._bind_pattern_name(arg, tipo):
                # 'case Par(x, x)'
                self.ctx.error(SemanticError.DuplicateSymbolError(
                    f"el patron liga '{arg.name}' dos veces: cada nombre de un "
                    "patron recibe un valor distinto de la variante. Usa otro "
                    "nombre (y compara dentro de la rama si querias que fueran "
                    "iguales)",
                    line=arg.ln, column=arg.col,
                ))

    def _same_instance(self, pattern_type: Optional[Type], pattern) -> None:
        """AST006: el patrón es una variante de otra instancia del enum
        genérico del sujeto (``case Res<str, int>.Ok(x)`` sobre ``Res<int, str>``)."""
        subject = unwrap(self._match_subject, TypeKind.POINTER)
        if pattern_type is None or subject is None \
                or pattern_type.kind is not TypeKind.NOMINAL \
                or subject.kind is not TypeKind.NOMINAL \
                or not (pattern_type.args or subject.args) \
                or pattern_type.name != subject.name \
                or type_service.same_type(pattern_type, subject):
            return
        self.ctx.error(ASTError.TypeMismatchError(
            f"el patron es una variante de '{pattern_type!r}' y el sujeto es "
            f"'{subject!r}': un enum generico con otros argumentos es otro "
            "tipo. Escribe los argumentos del sujeto",
            line=pattern.ln, column=pattern.col,
        ))

    def _bind_pattern_name(self, name: ast.Identifier,
                           typ: Optional[Type]) -> bool:
        """Declara en la rama un nombre que liga un patrón (payload o
        contenido de un ``T?``): prestado, no reasignable, modificable si el
        sujeto lo es. ``False`` si ya estaba en el scope."""
        simbolo = Symbol(name=name.name, kind=SymbolKind.VAR, ln=name.ln,
                         col=name.col, type=typ, mutable=False)
        self._del_patron.add(id(simbolo))
        self._pattern_subjects[id(simbolo)] = self._match_subject_text
        if self._subject_read_only is None:
            self._writable_bindings.add(id(simbolo))
        else:
            self._pattern_read_only[id(simbolo)] = self._subject_read_only
        if not self.ctx.scope.define_value(simbolo):
            return False
        if self.locals is not None:
            self.locals[name.name] = simbolo
        name.restype = typ
        return True

    def _binds_content(self, pattern) -> bool:
        """¿``case <pattern>`` sobre un ``T?`` liga el contenido? Sí con un
        nombre suelto; si el nombre ya existe es SEM002 (ambiguo) y se liga
        igual. Una variante sin prefijo no liga."""
        if not isinstance(pattern, ast.Identifier):
            return False
        existing = self.ctx.scope.resolve_value(pattern.name)
        if existing is None:
            return True
        if existing.kind is SymbolKind.ENUM_ITEM:
            return False
        self.ctx.error(SemanticError.DuplicateSymbolError(
            f"en un 'match' sobre un '{self._optional_content!r}?', 'case "
            f"{pattern.name}' liga un nombre NUEVO al contenido, y "
            f"'{pattern.name}' ya existe (linea {existing.ln}): no se sabe si "
            "querias ligar o comparar con el. Para ligar, usa otro nombre; "
            f"para comparar, escribe un 'if' con '== {pattern.name}' antes "
            "del match",
            line=pattern.ln, column=pattern.col,
        ))
        return True
