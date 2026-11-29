"""Reconocer y validar un decorador de declaración."""

from __future__ import annotations

import ast
from typing import List, Optional, Tuple
from ..errors import EXT020, EXT021, EXT022, EXT023, EXT025, EXT026, EXT027, EXT028, EXT029, ExtensionError
from .hook_decl import HookDecl
from .literals import _literal_bool, _literal_str, _literal_str_list
from .vocabulary import RESERVED_HOOKS, _ARGS, _ARGS_CXX, _DECORATORS, _EXTENDS


def _decorator_name(node: ast.expr) -> Optional[str]:
    """El decorador de firma que hay en ``node``, o ``None``.

    Solo la forma LLAMADA: un ``@signature`` sin paréntesis no trae ni dueño
    ni firma, así que no es una declaración utilizable.
    """
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    nombre = None
    if isinstance(func, ast.Name):
        nombre = func.id
    elif isinstance(func, ast.Attribute):
        nombre = func.attr
    return nombre if nombre in _DECORATORS else None


def _valid_hook_name(name: str) -> bool:
    """Forma ``__x__`` con algo en medio (misma que reconoce el lexer)."""
    return (name.startswith("__") and name.endswith("__") and len(name) > 4
            and name[2:-2].isidentifier())


def _scan_decorator(call: ast.Call, decorator: str, *, func_name: str,
                    module: str, path: str
                    ) -> Tuple[Optional[HookDecl], List[ExtensionError]]:
    """Un ``@signature(...)`` / ``@signature_extends(...)`` -> declaración
    validada, o sus errores."""
    line, column = call.lineno, call.col_offset + 1
    errors: List[ExtensionError] = []
    extiende = decorator in _EXTENDS
    # el alias obsoleto se escanea con las reglas del puro, salvo que 'logic'
    # ahí ya no pasa desapercibido (EXT028).
    aceptados = _ARGS + (_ARGS_CXX if extiende else ())

    def err(code: str, message: str) -> None:
        errors.append(ExtensionError(code, message, file=path, line=line,
                                     column=column))

    raw: dict[str, ast.expr] = {}
    if call.args:
        raw["name"] = call.args[0]
    if len(call.args) > 1:
        err(EXT026, f"el decorador '{decorator}' acepta un solo argumento "
                    "posicional (el nombre); el resto van por palabra clave "
                    f"({', '.join(aceptados[1:])})")
    for kw in call.keywords:
        if kw.arg is None:  # '**kwargs': no es declarable sin ejecutar
            err(EXT025, "'**' no es declarable: el escaneo no ejecuta el "
                        "archivo, así que cada argumento debe ser un literal")
            continue
        if kw.arg in _ARGS_CXX and not extiende:
            # C++ NEGADO POR DEFECTO: no es un argumento desconocido, es uno
            # que existe y que este decorador no puede pedir. El mensaje lo
            # dice con el nombre del que sí puede.
            err(EXT028, f"'{kw.arg}' pide lógica nativa, y '{decorator}' "
                        "declara hooks que se resuelven dentro del lenguaje. "
                        "Bajar a C++ se escribe: @signature_extends(..., "
                        "cxx=True, logic=\"simbolo_cpp\")")
            continue
        if kw.arg not in aceptados:
            err(EXT026, f"argumento desconocido '{kw.arg}' en el decorador "
                        f"'{decorator}' (aceptados: {', '.join(aceptados)})")
            continue
        if kw.arg in raw:
            err(EXT026, f"argumento '{kw.arg}' duplicado")
            continue
        raw[kw.arg] = kw.value

    name = _literal_str(raw["name"]) if "name" in raw else None
    if "name" not in raw:
        err(EXT020, f"el hook declarado en '{func_name}' no tiene nombre: "
                    f"@{decorator}(\"__loquesea__\", owner=...)")
    elif name is None:
        err(EXT025, "el nombre del hook debe ser una cadena literal (el "
                    "escaneo no ejecuta el archivo)")
    elif not _valid_hook_name(name):
        err(EXT020, f"'{name}' no tiene la forma de un hook: se escribe entre "
                    "dobles guiones bajos ('__gravity__')")
        name = None

    owner = _literal_str(raw["owner"]) if "owner" in raw else None
    if "owner" not in raw:
        err(EXT021, f"el hook '{name or func_name}' no declara 'owner' (el "
                    "tipo dueño, p. ej. owner=\"Body\")")
    elif owner is None:
        err(EXT025, "'owner' debe ser una cadena literal")
    elif not owner.isidentifier():
        err(EXT021, f"'owner' no es un tipo con nombre válido: {owner!r}")
        owner = None

    returns = _literal_str(raw["returns"]) if "returns" in raw else None
    if "returns" not in raw:
        err(EXT022, f"el hook '{name or func_name}' no declara 'returns' (su "
                    "tipo de retorno, p. ej. returns=\"void\")")
    elif returns is None:
        err(EXT025, "'returns' debe ser una cadena literal")

    params: Optional[List[str]] = []
    if "params" in raw:
        params = _literal_str_list(raw["params"])
        if params is None:
            err(EXT023, "'params' debe ser una lista de cadenas literales con "
                        "los tipos del lenguaje: params=[\"Body ptr\", \"float\"]")

    # --- el contrato con C++: explícito o no hay ------------------------- #
    logic = ""
    cxx = False
    if extiende:
        declarado = _literal_bool(raw["cxx"]) if "cxx" in raw else None
        if "cxx" in raw and declarado is None:
            err(EXT025, "'cxx' debe ser 'True' o 'False' literal (el escaneo "
                        "no ejecuta el archivo)")
        elif declarado is not True:
            err(EXT029, f"'{name or func_name}' usa '@{decorator}' pero no "
                        "declara 'cxx=True'. Sacar un hook del lenguaje es una "
                        "decisión que se escribe: su cuerpo vivirá en logic_dir "
                        "y el compilador ya no podrá verificarlo. Si no "
                        "necesita C++, decláralo con '@signature'")
        else:
            cxx = True
        if "logic" in raw:
            found = _literal_str(raw["logic"])
            if found is None:
                err(EXT025, "'logic' debe ser una cadena literal (el símbolo "
                            "de la lógica C++ en logic_dir)")
            else:
                logic = found
        elif cxx:
            err(EXT029, f"'{name or func_name}' declara 'cxx=True' pero no "
                        "dice qué símbolo implementarlo: falta "
                        "logic=\"nombre_del_simbolo\", que es lo que "
                        "logic_dir tendrá que definir")

    if name is not None and name in RESERVED_HOOKS:
        err(EXT027, f"'{name}' pertenece al vocabulario fijo del compilador y "
                    "no puede redefinirse desde una extensión; impleméntalo "
                    "como 'hook fn' en un .libsrx")

    if errors:
        return None, errors

    return HookDecl(
        name=name, owner=owner, params=tuple(params or ()), returns=returns,
        logic=logic, cxx=cxx, func=func_name, module=module, file=path,
        line=line, column=column,
    ), []
