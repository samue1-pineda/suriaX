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
        """SEM002: la rama declara, en su nivel, un nombre que liga su patron
        (``case v { var str v = ...; }``, ``case F.C(r) { var str r ...}``).

        Lo que liga un patron vive en el ambito del ``case`` y el cuerpo es
        un bloque anidado, asi que se podia TAPAR sin diagnostico (H05),
        mientras que un parametro, lo que atrapa un ``catch`` y el parametro
        de una lambda dan SEM002: los cuatro ligan un nombre para el cuerpo
        que los sigue. No se fusionan los ambitos: lo que liga el patron es
        PRESTADO y no debe entrar en las destrucciones del bloque. Como en
        el ``catch``, un bloque anidado DENTRO de la rama si puede tapar."""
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
        """Declara los nombres de ``case Nodo.Literal(n)`` con el tipo de su
        payload. Cada uno vive SOLO en el cuerpo de esa rama."""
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
                # 'case Par(x, x)': el segundo 'x' tapaba al primero en
                # silencio (se veia el ultimo valor). Es un error de C, de
                # Rust y de Python ('multiple assignments to name')
                self.ctx.error(SemanticError.DuplicateSymbolError(
                    f"el patron liga '{arg.name}' dos veces: cada nombre de un "
                    "patron recibe un valor distinto de la variante. Usa otro "
                    "nombre (y compara dentro de la rama si querias que fueran "
                    "iguales)",
                    line=arg.ln, column=arg.col,
                ))

    def _same_instance(self, pattern_type: Optional[Type], pattern) -> None:
        """AST006: el patron nombra una variante de OTRA instancia del enum
        generico del sujeto (``case Res<str, int>.Ok(x)`` sobre un
        ``Res<int, str>``). Sin esto ``x`` se ligaria con un tipo que no es
        el del payload. Solo se mira un enum generico: el resto de patrones
        sigue la regla de siempre."""
        # el 'match' desreferencia solo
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
        """Declara en el scope de la rama un nombre que liga un patron: el
        payload de ``case E.A(x)`` o el contenido de ``case v`` sobre un
        ``T?``. Las dos ligaduras son la MISMA: lo ligado sigue siendo del
        sujeto (prestado: cederlo es SEM036), no se reasigna, y su contenido
        se modifica solo si el sujeto se puede modificar. ``False`` si el
        nombre ya estaba en ese scope."""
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
        """¿``case <pattern>`` sobre un ``T?`` LIGA el contenido?

        Liga un nombre suelto que no existe. Uno que existe es ambiguo —en
        un ``match`` sobre un ``int`` ``case limite`` COMPARA con la variable
        ``limite``, y aqui LIGARIA uno nuevo que la tapa—, asi que se rechaza
        (SEM002) en vez de elegir en silencio una de las dos lecturas, y se
        liga igual para no encadenar errores en el cuerpo. Una variante de un
        enum escrita sin su tipo (``ROJO``) no entra: es su patron."""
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
