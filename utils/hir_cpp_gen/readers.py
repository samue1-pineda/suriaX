"""El ``case`` del ``_lee`` que lee cada campo del formato de protobuf.

Cada función devuelve el texto de UN ``case <número>: {...}``. ``tipo`` es el
tipo de cable que trae la etiqueta (0 varint, 1 fijo64, 2 con longitud, 5
fijo32); un campo que llega con otro tipo se salta, como hace protobuf.
"""

from .schema import CPP_SCALAR


def read_map_case(f, t: str, m: str) -> str:
    return f"""        case {f.number}: {{
            if (tipo != 2) {{ if (!lector.salta(tipo)) return false; break; }}
            std::size_t hasta;
            if (!lector.largo(hasta, fin)) return false;
            std::string clave;
            {t} valor;
            while (lector.pos() < hasta) {{
                std::uint64_t et;
                if (!lector.varint(et)) return false;
                const int ti = static_cast<int>(et & 7);
                if ((et >> 3) == 1 && ti == 2) {{ if (!lector.texto(clave, hasta)) return false; }}
                else if ((et >> 3) == 2 && ti == 2) {{
                    std::size_t h2;
                    if (!lector.largo(h2, hasta) || !valor._lee(lector, h2)) return false;
                }}
                else if (!lector.salta(ti)) return false;
            }}
            {m}.inserta(clave) = std::move(valor);
            break;
        }}"""


def read_message_case(f, m: str, marca: str) -> str:
    return f"""        case {f.number}: {{
            if (tipo != 2) {{ if (!lector.salta(tipo)) return false; break; }}
            std::size_t hasta;
            if (!lector.largo(hasta, fin)) return false;
{marca}            if (!{m}.crea()._lee(lector, hasta)) return false;
            break;
        }}"""


def read_scalar_case(f, m: str, es_enum: bool, marca: str) -> str:
    if f.type == "string":
        cuerpo = f"if (!lector.texto({m}, fin)) return false;"
        esperado = 2
    elif f.type == "double":
        cuerpo = (f"std::uint64_t bits; if (!lector.fijo64(bits)) return false; "
                  f"{m} = std::bit_cast<double>(bits);")
        esperado = 1
    elif f.type == "float":
        cuerpo = (f"std::uint32_t bits; if (!lector.fijo32(bits)) return false; "
                  f"{m} = std::bit_cast<float>(bits);")
        esperado = 5
    else:
        conv = "static_cast<int>(v)" if es_enum else (
            "v != 0" if f.type == "bool" else f"static_cast<{CPP_SCALAR[f.type]}>(v)")
        cuerpo = f"std::uint64_t v; if (!lector.varint(v)) return false; {m} = {conv};"
        esperado = 0
    return f"""        case {f.number}: {{
            if (tipo != {esperado}) {{ if (!lector.salta(tipo)) return false; break; }}
{marca}            {cuerpo}
            break;
        }}"""


def read_repeated_case(f, t: str, m: str, es_msg: bool, es_enum: bool) -> str:
    if es_msg:
        return f"""        case {f.number}: {{
            if (tipo != 2) {{ if (!lector.salta(tipo)) return false; break; }}
            std::size_t hasta;
            if (!lector.largo(hasta, fin)) return false;
            if (!{m}.emplace_back()._lee(lector, hasta)) return false;
            break;
        }}"""
    if f.type == "string":
        return f"""        case {f.number}: {{
            if (tipo != 2) {{ if (!lector.salta(tipo)) return false; break; }}
            if (!lector.texto({m}.emplace_back(), fin)) return false;
            break;
        }}"""
    if f.type in ("double", "float"):
        raise SystemExit(f"repetido de {f.type} no soportado (campo {f.name})")
    conv = "static_cast<int>(v)" if es_enum else (
        "v != 0" if f.type == "bool" else f"static_cast<{CPP_SCALAR[f.type]}>(v)")
    if es_enum:
        conv = f"static_cast<{t}>(v)"
    return f"""        case {f.number}: {{
            if (tipo == 2) {{   // empaquetado (lo normal en proto3)
                std::size_t hasta;
                if (!lector.largo(hasta, fin)) return false;
                while (lector.pos() < hasta) {{
                    std::uint64_t v;
                    if (!lector.varint(v)) return false;
                    {m}.push_back({conv});
                }}
                if (lector.pos() != hasta) return false;
            }} else if (tipo == 0) {{
                std::uint64_t v;
                if (!lector.varint(v)) return false;
                {m}.push_back({conv});
            }} else if (!lector.salta(tipo)) {{
                return false;
            }}
            break;
        }}"""
