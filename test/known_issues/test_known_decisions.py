"""Decisiones de diseño tomadas y todavía sin implementar.

Aquí el oráculo no es el intérprete: es la norma decidida (las decisiones de
la tanda 0, registradas en ``c_errorstfix.md``). Cada prueba afirma lo que
la norma dice y lleva la marca de su entrada; el día que la implementación
la cumpla, la prueba pasa y la corrida pide cerrar la entrada.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import known_issue  # noqa: E402
from known_issues_support import interpreter_gives, rejected_at_compile  # noqa: E402


@known_issue("TYP-1", "ligar la 'e' de un 'catch (e)' a otro tipo debe ser AST006")
def test_catch_binds_any():
    rejected_at_compile("typ1_catch_binds_any", "AST006")


@known_issue("TYP-4", "un 'match' sin rama que encaje debe lanzar una excepción")
def test_match_without_arm_throws():
    # sin "after": la excepción sin atrapar termina el programa con 70
    interpreter_gives("typ4_match_no_arm", [], 70)


@known_issue("C3-16", "'move x;' sin receptor debe destruir x en ese punto")
def test_move_statement_destroys():
    interpreter_gives("caza3/move_statement_leak", ["free 1", "after"], 0)


@known_issue("DEC-1", "la asignación es una sentencia: 'x = y = 3' no compila")
def test_chained_assignment_rejected():
    rejected_at_compile("chained_assignment")


@known_issue("DEC-2", "una lambda que captura x no puede ir con un préstamo mutable de x en la misma llamada")
def test_lambda_with_mutable_borrow_rejected():
    rejected_at_compile("lambda_captures_mut_borrow")


@known_issue("C3-21", "dos préstamos mutables simultáneos del mismo lugar deben rechazarse al compilar")
def test_two_mutable_borrows_rejected():
    rejected_at_compile("caza3/two_mut_borrows")
