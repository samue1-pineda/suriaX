"""Etapas del fuente: lectura (UTF-8), léxico, volcado de tokens y la
directiva ``#test``."""

from __future__ import annotations

from compiler.lexer import source_reader
from compiler.lexer.lexer import Lexer
from compiler.parse.parser import Parser
from compiler.errors.lex_error import InvalidUnicodeCharacterError

from ...options import EXIT_COMPILE_ERROR, EXIT_FILE_NOT_FOUND
from ..control import StopCompilation
from ..tooling_bridge import compilerconfig


class SourceStages:
    """Del archivo a la lista de tokens, y la salida corta de ``#test``."""

    __slots__ = ()

    def _read_source(self) -> None:
        self.phase.current = "lectura del fuente"
        try:
            with self._timed("source_reader"):
                self.source = source_reader.read_file(self.path)
        except InvalidUnicodeCharacterError as err:
            # no UTF-8 es un error del programa (LEX008)
            self._publish("errores lexicos", [err])
            self.result.lexer_errors = [err]
            raise StopCompilation(EXIT_COMPILE_ERROR, flush_log=True) from None
        except OSError as exc:
            # existe pero no se puede leer (permisos, es un directorio...)
            self.reporter.warn(f"no se pudo leer el fuente {self.path}: "
                               f"{type(exc).__name__}: {exc}")
            raise StopCompilation(EXIT_FILE_NOT_FOUND) from None

    def _lex(self) -> None:
        self.phase.current = "lexer"
        with self._timed("lexer"):
            self.lexer = Lexer(self.source, file=self.path)
            self.tokens = self.lexer.tokenize()

    def _dump_tokens(self) -> None:
        if self.options.emit_tokens is None:
            return
        out = compilerconfig.dump_tokens_txt(
            self.tokens, source_path=self.path, config=self.config,
            out_path=self.options.emit_tokens or None,
        )
        self.result.artifacts["tokens"] = out
        self.reporter.info(f"tokens volcados en: {out}")

    def _run_test_directive(self) -> bool:
        """Si el fuente pide ``#test <fase>``, vuelca esa fase y el resto del
        pipeline no corre. Devuelve si se ejecutó."""
        self.phase.current = "directiva #test"
        self.parser = Parser(self.tokens)
        return self.parser.run_test_directive(source_path=self.path) is not None

    def _report_lexer_errors(self) -> None:
        # los léxicos primero, en el mismo orden que --emit-diagnostics
        if self.lexer.errors:
            self._publish("errores lexicos", self.lexer.errors)
            self.exit_code = EXIT_COMPILE_ERROR

    def _open_debug_report(self) -> None:
        # --debug retiene lo que las fases ya producen
        if not self.options.debug:
            return
        report = compilerconfig.DebugReport(self.path, self.config)
        report.environment()
        report.dependencies(compilerconfig.check_dependencies())
        report.tokens(self.tokens)
        self.report = report
