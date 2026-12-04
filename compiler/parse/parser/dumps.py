"""Los volcados de cada fase (tokens, JSON, HIR, Semántica)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.ast_json import to_json
from typing import List, Optional


class DumpsMixin:
    __slots__ = ()

    def _dump_tokens(self) -> None:
        """Imprime el arreglo completo de tokens via __repr__."""
        print(f"=== #test lexer  ({len(self.tokens)} tokens) ===")
        for i, tok in enumerate(self.tokens):
            print(f"[{i:>3}] {tok!r}")

    def _dump_json(self, target: str, program: ast.Program) -> None:
        """Imprime el AST (o AST-tipado) resultante en formato JSON."""
        print(f"=== #test {target}  ({len(program.items)} items de nivel superior) ===")
        print(to_json(program))
        if self.ctx.errors:
            print(f"\n=== errores de sintaxis ({len(self.ctx.errors)}) ===")
            for err in self.ctx.errors:
                print(f"  {err.code}: {err.message}  ({err.loc})")

    def _dump_hir(self, program: ast.Program, table, sem_errors: List,
                  *, source_path: Optional[str]) -> None:
        """Imprime el HIR en el formato de TEXTO de protobuf (educativo,
        mismo objetivo que ``#test sem``); el binario real lo escribe
        ``--emit-hir`` (``compiler/main.py``). Con errores previos (sintaxis o
        semántica) el HIR NO se emite: la frontera no se cruza con un
        programa inválido."""
        if self.ctx.errors or sem_errors:
            print("=== #test hir — NO emitido: hay errores previos ===")
            for err in (*self.ctx.errors, *sem_errors):
                print(f"  {err.code}: {err.message}  ({err.loc})")
            return
        from compiler.hir.emmit_IR import emit_text  # import diferido (protobuf)
        text, hir_errors = emit_text(program, table,
                                     source_file=source_path or "")
        if hir_errors:
            print(f"=== #test hir — NO emitido ({len(hir_errors)} errores) ===")
            for err in hir_errors:
                print(f"  {err.code}: {err.message}  ({err.loc})")
            return
        print(f"=== #test hir  ({len(program.items)} items de nivel superior) ===")
        print(text)

    def _dump_sem(self, table, sem_errors: List) -> None:
        """Imprime la tabla de simbolos (scope global + hooks) en formato JSON."""
        from compiler.sema.symbol_table import to_debug_dict
        n_syms = len(table.global_scope.values) + len(table.global_scope.types)
        print(f"=== #test sem  ({n_syms} simbolos globales, {len(table.hooks)} hooks) ===")
        print(to_json(to_debug_dict(table)))
        if self.ctx.errors:
            print(f"\n=== errores de sintaxis ({len(self.ctx.errors)}) ===")
            for err in self.ctx.errors:
                print(f"  {err.code}: {err.message}  ({err.loc})")
        if sem_errors:
            print(f"\n=== errores semanticos ({len(sem_errors)}) ===")
            for err in sem_errors:
                print(f"  {err.code}: {err.message}  ({err.loc})")
