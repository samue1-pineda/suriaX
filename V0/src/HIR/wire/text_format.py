"""El formato de texto de protobuf (--hir-text)."""

from __future__ import annotations

from typing import Any, List
from ..schema import DEFAULTS


# --------------------------------------------------------------------------- #
# el formato de TEXTO
# --------------------------------------------------------------------------- #
# La vista legible del HIR ('--emit-hir --text', el playground, el golden).
# Es el mismo formato que imprime 'text_format.MessageToString' de protobuf,
# reproducido aqui por la misma razon que el resto del modulo: era la ultima
# llamada que ataba el proyecto a la libreria.

_ESCAPES = {
    ord("\n"): "\\n", ord("\r"): "\\r", ord("\t"): "\\t",
    ord('"'): '\\"', ord("'"): "\\'", ord("\\"): "\\\\",
}


def _quoted(texto: str) -> str:
    """Una cadena como la escribe protobuf: comillas dobles y escapes de C.

    Los bytes no imprimibles salen en OCTAL (``\\303``), no en hexadecimal ni
    como el carácter: es lo que hace 'text_format', y el volcado tiene que
    coincidir byte a byte con el que se guardó como golden.
    """
    salida = ['"']
    for byte in texto.encode("utf-8"):
        if byte in _ESCAPES:
            salida.append(_ESCAPES[byte])
        elif 0x20 <= byte < 0x7F:
            salida.append(chr(byte))
        else:
            salida.append("\\%03o" % byte)
    salida.append('"')
    return "".join(salida)


def _scalar_text(valor: Any, tipo: str) -> str:
    if tipo == "string":
        return _quoted(valor)
    if tipo == "bool":
        return "true" if valor else "false"
    if tipo in ("double", "float"):
        return repr(float(valor))
    return str(valor)


def message_to_text(msg: "Message", sangria: int = 0) -> str:
    """El mensaje en el formato de texto de protobuf."""
    lineas: List[str] = []
    espacio = "  " * sangria
    esq = msg._esquema
    for numero in sorted(msg._desc.by_number):
        desc = msg._desc.by_number[numero]
        if desc.name not in msg._valores:
            continue
        valor = msg._valores[desc.name]
        if desc.is_map:
            for clave in sorted(valor):
                lineas.append(f"{espacio}{desc.name} {{")
                lineas.append(f"{espacio}  key: {_quoted(clave)}")
                lineas.append(f"{espacio}  value {{")
                cuerpo = message_to_text(valor[clave], sangria + 2)
                if cuerpo:
                    lineas.append(cuerpo)
                lineas.append(f"{espacio}  }}")
                lineas.append(f"{espacio}}}")
            continue
        clase = esq.kind_of(desc.type)
        # la MISMA regla de presencia que al serializar: un escalar que vale
        # su default no esta, salvo dentro de un 'oneof'. Sin esto el texto
        # mostraria campos que el .phir no lleva.
        if not desc.repeated and clase != "message" and desc.oneof is None:
            defecto = 0 if clase == "enum" else DEFAULTS[desc.type]
            if valor == defecto:
                continue
        items = valor if desc.repeated else [valor]
        for item in items:
            if clase == "message":
                lineas.append(f"{espacio}{desc.name} {{")
                cuerpo = message_to_text(item, sangria + 1)
                if cuerpo:
                    lineas.append(cuerpo)
                lineas.append(f"{espacio}}}")
            elif clase == "enum":
                nombre = next((k for k, v in esq.enums[desc.type].items()
                               if v == item), str(item))
                lineas.append(f"{espacio}{desc.name}: {nombre}")
            else:
                lineas.append(
                    f"{espacio}{desc.name}: {_scalar_text(item, desc.type)}")
    return "\n".join(lineas)
