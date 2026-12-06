"""Funciones puras sobre nodos del AST."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import Optional
from ..symbol_table import Symbol


def _captured_reason(name: str, frame) -> str:
    """El porqué común de lo que una lambda no puede hacer con lo capturado."""
    return (f"'{name}' lo captura la lambda de la linea {frame.node.ln}, y una "
            "lambda solo LEE lo que captura (no lo asigna, no lo mueve, no lo "
            "libera, no lo modifica ni escribe a traves de el). Si hace falta "
            "cambiarlo, hazlo fuera de la lambda con lo que ella devuelve, o "
            "usa una funcion con nombre que lo reciba como 'ptr mutable'")


def _call_name(node: ast.Call, symbol: Symbol) -> str:
    """El nombre de lo llamado tal como se escribió (``func.map``), o el del símbolo."""
    if isinstance(node.callee, (ast.Identifier, ast.MemberAccess)):
        return _name_text(node.callee) or symbol.name
    return symbol.name


def _is_name(expr) -> bool:
    """¿``expr`` es un nombre simple o calificado (``a`` / ``dt.int8``)?"""
    return _name_text(expr) is not None


def _freed_names(block) -> set:
    """Los campos que algún ``free`` del cuerpo nombra (``c.r`` -> ``r``),
    también en bloques anidados."""
    salida: set = set()
    if block is None:
        return salida
    for stmt in getattr(block, "statements", ()):
        if isinstance(stmt, ast.FreeStmt):
            objetivo = stmt.target
            if isinstance(objetivo, ast.AddrOf):
                objetivo = objetivo.operand
            escrito = _name_text(objetivo)
            if escrito:
                salida.add(escrito.rsplit(".", 1)[-1])
        elif isinstance(stmt, ast.Block):
            salida |= _freed_names(stmt)
        elif isinstance(stmt, ast.IfStmt):
            # la cadena de 'else if' y el 'else' final
            rama = stmt
            while isinstance(rama, ast.IfStmt):
                salida |= _freed_names(rama.then_block)
                rama = rama.else_branch
            if rama is not None:
                salida |= _freed_names(rama)
        elif isinstance(stmt, ast.WhileStmt):
            salida |= _freed_names(stmt.body)
    return salida


def _name_text(expr) -> Optional[str]:
    """El nombre escrito, con sus puntos; ``None`` si no es un nombre."""
    if isinstance(expr, ast.Identifier):
        return expr.name
    if isinstance(expr, ast.MemberAccess):
        base = _name_text(expr.obj)
        return f"{base}.{expr.member}" if base is not None else None
    return None


def _literal_value(expr) -> Optional[int]:
    """El entero que escribe un literal, con el signo unario opcional.

    Solo enteros: el redondeo de un flotante no es un recorte de rango.
    """
    signo = 1
    if isinstance(expr, ast.UnaryOp) and expr.operator == "-":
        signo, expr = -1, expr.operand
    if isinstance(expr, ast.Literal) and expr.literal_kind == "int":
        return signo * expr.value
    return None


def _is_null_literal(expr: ast.Expression) -> bool:
    return isinstance(expr, ast.Literal) and expr.literal_kind == "null"


def _text_of(expr) -> str:
    """El fuente de un nombre, campo o elemento, para citarlo en un mensaje."""
    if isinstance(expr, ast.Identifier):
        return expr.name
    if isinstance(expr, ast.MemberAccess):
        return f"{_text_of(expr.obj)}.{expr.member}"
    if isinstance(expr, ast.Index):
        return f"{_text_of(expr.obj)}[...]"
    if isinstance(expr, ast.Call):
        return f"{_text_of(expr.callee)}(...)"
    return "el argumento"


def _integer_literal(expr) -> Optional[int]:
    """El valor de ``expr`` si es un literal entero escrito; ``None`` si no
    (una constante con nombre no cuenta: no se evalúa nada)."""
    if isinstance(expr, ast.Literal) and isinstance(expr.value, int) \
            and not isinstance(expr.value, bool):
        return expr.value
    return None


def _push_target(stmt) -> Optional[str]:
    """El nombre de la variable de un ``v.push(x);`` suelto, o ``None``."""
    if not isinstance(stmt, ast.ExprStmt):
        return None
    call = stmt.expr
    if not isinstance(call, ast.Call):
        return None
    callee = call.callee
    if not isinstance(callee, ast.MemberAccess) or callee.member != "push":
        return None
    return callee.obj.name if isinstance(callee.obj, ast.Identifier) else None


def _print_statement(arg, ln: int, col: int) -> ast.ExprStmt:
    """``print(arg);`` en la posición del argumento: una pieza de un
    ``print`` variádico, para que un error señale cuál no se puede escribir."""
    callee = ast.Identifier(ln=ln, col=col, name="print")
    return ast.ExprStmt(ln=ln, col=col,
                        expr=ast.Call(ln=ln, col=col, callee=callee,
                                      args=[arg]))
