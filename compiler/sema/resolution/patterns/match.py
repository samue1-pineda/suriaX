"""El match y cada rama."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import TypeKind
from ...symbol_table import ScopeKind
from ..node_utils import _text_of
from ..type_utils import _optional_content


class MatchMixin:
    __slots__ = ()

    def _stmt_match(self, node: ast.MatchStmt) -> None:
        subject_type = self.visit_expr(node.subject)
        content = _optional_content(subject_type)
        saved = self._subject_read_only
        saved_content = self._optional_content
        saved_subject = self._match_subject
        self._subject_read_only = self._read_only_reason(node.subject)
        self._optional_content = content
        self._match_subject = content if content is not None else subject_type
        saved_text = self._match_subject_text
        self._match_subject_text = _text_of(node.subject)
        try:
            for arm in node.cases:
                self._stmt_case_arm(arm)
        finally:
            self._subject_read_only = saved
            self._optional_content = saved_content
            self._match_subject = saved_subject
            self._match_subject_text = saved_text
        if content is None:
            # un sujeto 'E ptr' se desreferencia solo (un arbol con 'Expr
            # ptr'): sus ramas se comprueban como las de 'E' (A05: SEM030
            # callaba sobre el puntero)
            pointee = subject_type
            if pointee is not None and pointee.kind is TypeKind.POINTER:
                pointee = pointee.inner
            self._no_repeated_case(node, pointee)
            self._enum_match_exhaustive(node, pointee)
            return
        # un 'T?': las variantes de un 'E?' se comparan contra 'E'
        self._no_repeated_case(node, content)
        self._unreachable_after_binding(node)
        self._optional_match_exhaustive(node, subject_type, content)

    def _stmt_case_arm(self, node: ast.CaseArm) -> None:
        """``case <patron> ...``.

        Un patron es una EXPRESION corriente —``case 0``, ``case Color.ROJO``—
        salvo uno: ``case Nodo.Literal(n)`` DESESTRUCTURA una variante y liga
        ``n`` al payload. Sintacticamente es la misma llamada que construye la
        variante, asi que la gramatica no cambia; lo que cambia es que aqui
        sus argumentos son nombres que se DECLARAN, no valores que se leen.
        """
        if self._optional_content is not None \
                and self._binds_content(node.pattern):
            # 'case v' sobre un 'T?': 'v' es el contenido, de tipo 'T', y
            # vive solo en la rama. Es la misma ligadura que el payload de
            # 'case E.A(x)': PRESTADO (cederlo es SEM036) y modificable solo
            # si el sujeto lo es.
            node.binds = True
            self.ctx.push_scope(ScopeKind.BLOCK, f"case @{node.ln}")
            self._bind_pattern_name(node.pattern, self._optional_content)
            self._no_shadowed_pattern_names(node.body)
            self.visit_stmt(node.body)
            self._pop_scope()
            return
        variante = (self._named_variant(node.pattern.callee)
                    if isinstance(node.pattern, ast.Call) else None)
        if variante is None:
            self._same_instance(self.visit_expr(node.pattern), node.pattern)
            self.visit_stmt(node.body)
            return
        self._same_instance(variante.type, node.pattern)
        self.ctx.push_scope(ScopeKind.BLOCK, f"case @{node.ln}")
        self._bind_pattern_payload(node.pattern, variante)
        self._no_shadowed_pattern_names(node.body)
        self.visit_stmt(node.body)
        self._pop_scope()
