// El texto de un valor: escapes, formatos, structs, hash y 'print'.
#include "machine.hpp"

namespace suriax::mir::vm {

void Machine::with_escapes(const std::string& texto, char comilla, std::string& out) {
    out += comilla;
    for (const char c : texto) {
        switch (c) {
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\t': out += "\\t"; break;
            case '\r': out += "\\r"; break;
            case '\0': out += "\\0"; break;
            default:
                if (c == comilla) out += '\\';
                out += c;
        }
    }
    out += comilla;
}

std::string Machine::formatted(Value v, const Formato& f, std::string texto) {
    const std::int64_t base = f.modo & 7;
    const bool nulable = (f.modo & kTextoNulable) != 0;
    if (!nulable && f.clase != 0) {
        if (f.clase == 'd') {
            texto = std::to_string(v.i);
        } else if (f.clase == 'x' || f.clase == 'X' || f.clase == 'b' || f.clase == 'o') {
            const int radix = f.clase == 'b' ? 2 : f.clase == 'o' ? 8 : 16;
            const char* digitos = f.clase == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
            // el valor absoluto sin desbordar (el minimo de 64 bits no tiene opuesto)
            std::uint64_t u = v.i < 0 ? 0 - static_cast<std::uint64_t>(v.i)
                                      : static_cast<std::uint64_t>(v.i);
            std::string al_reves;
            do {
                al_reves += digitos[u % static_cast<std::uint64_t>(radix)];
                u /= static_cast<std::uint64_t>(radix);
            } while (u != 0);
            texto = v.i < 0 ? "-" : "";
            texto.append(al_reves.rbegin(), al_reves.rend());
        } else if (f.clase == 'f') {
            const double x = v.f;
            if (std::isnan(x)) texto = "nan";
            else if (std::isinf(x)) texto = x > 0 ? "inf" : "-inf";
            else {
                const int p = f.precision < 0 ? 6 : f.precision;
                const int n = std::snprintf(nullptr, 0, "%.*f", p, x);
                std::string s(static_cast<std::size_t>(n) + 1, '\0');
                std::snprintf(s.data(), s.size(), "%.*f", p, x);
                s.resize(static_cast<std::size_t>(n));
                texto = std::move(s);
            }
        }
    }
    const auto ancho = static_cast<std::size_t>(f.ancho);
    const std::size_t largo = code_points(texto).size();
    if (f.ancho <= 0 || largo >= ancho) return texto;
    const bool numero = !nulable && (base == 0 || base == 1);
    if (numero && f.cero) {
        const bool signo = !texto.empty() && texto[0] == '-';
        std::string salida = signo ? "-" : "";
        salida.append(ancho - largo, '0');
        salida += signo ? texto.substr(1) : texto;
        return salida;
    }
    if (numero) return std::string(ancho - largo, ' ') + texto;
    return texto + std::string(ancho - largo, ' ');
}

RunStatus Machine::write_value(Value v, std::int64_t imm, const Inst& inst, std::string& out,
                   bool repr) {
    const std::int64_t modo = imm & 7;
    if ((imm & kTextoNulable) != 0) {
        if (v.i == -1) {
            out += "null";
            return RunStatus{};
        }
        // un escalar anulable viene en su celda
        if (modo <= 3) {
            const HeapObject* caja = object(v.i);
            if (caja == nullptr || caja->campos.empty()) {
                return not_an_object(inst, v.i, "escribir");
            }
            v = caja->campos[0];
        }
    }
    if (modo == 6) {
        const auto tabla = static_cast<std::size_t>(imm >> 4);
        if (tabla < program_.enums.size()) {
            for (const auto& [valor, nombre] : program_.enums[tabla].items) {
                if (valor == v.i) {
                    if (repr) out += short_name(program_.enums[tabla].nombre) + ".";
                    out += nombre;
                    return RunStatus{};
                }
            }
        }
        // un entero que no es ninguna variante (un cast): su numero
        out += std::to_string(v.i);
        return RunStatus{};
    }
    if (modo == 4) {
        const std::string* s = string_of(v.i);
        if (s == nullptr) {
            return RunStatus::failure("escribir algo que no es una cadena",
                                      inst.line, inst.col);
        }
        if (repr) with_escapes(*s, '"', out);
        else out += *s;
        return RunStatus{};
    }
    if (modo == 3 && repr) {
        with_escapes(text_of(v, 3), '\'', out);
        return RunStatus{};
    }
    if (modo == 7) return write_struct(v, inst, out);
    if (modo != 5) {
        out += text_of(v, modo);
        return RunStatus{};
    }
    const HeapObject* obj = object(v.i);
    if (obj == nullptr || obj->campos.empty() || obj->layout < 0 ||
        static_cast<std::size_t>(obj->layout) >= program_.layouts.size()) {
        return not_an_object(inst, v.i, "escribir");
    }
    const Layout& shape = program_.layouts[static_cast<std::size_t>(obj->layout)];
    if (repr) out += short_name(shape.nombre) + ".";
    const auto tag_of = static_cast<std::size_t>(obj->campos[0].i);
    if (tag_of >= shape.variantes.size() || tag_of >= shape.textos.size()) {
        return RunStatus::failure("escribir un enum sin su forma", inst.line, inst.col);
    }
    const std::vector<std::int32_t>& modos = shape.textos[tag_of];
    out += shape.variantes[tag_of];
    if (modos.empty()) return RunStatus{};
    out += "(";
    // se copian los valores antes de recursar: escribir no crea objetos,
    // pero no hace falta apostar a que el puntero siga valiendo
    const std::vector<Value> campos = obj->campos;
    for (std::size_t k = 0; k < modos.size(); ++k) {
        if (k) out += ", ";
        if (k + 1 >= campos.size() || modos[k] < 0) {
            return RunStatus::failure("el payload de '" + shape.variantes[tag_of] +
                                          "' no se sabe escribir",
                                      inst.line, inst.col);
        }
        RunStatus estado = write_value(campos[k + 1], modos[k], inst, out, repr);
        if (!estado.ok) return estado;
    }
    out += ")";
    return RunStatus{};
}

RunStatus Machine::write_struct(Value v, const Inst& inst, std::string& out) {
    const HeapObject* obj = object(v.i);
    if (obj == nullptr || obj->layout < 0 ||
        static_cast<std::size_t>(obj->layout) >= program_.layouts.size()) {
        return not_an_object(inst, v.i, "escribir");
    }
    const Layout& shape = program_.layouts[static_cast<std::size_t>(obj->layout)];
    std::string nombre = shape.nombre;
    const auto generico = nombre.find('<');   // 'Caja<int>' se escribe 'Caja'
    if (generico != std::string::npos) nombre.resize(generico);
    out += short_name(nombre) + "{";
    const std::vector<Value> campos = obj->campos;
    const std::vector<std::int32_t> modos =
        shape.textos.empty() ? std::vector<std::int32_t>{} : shape.textos[0];
    for (std::size_t k = 0; k < shape.campos.size(); ++k) {
        if (k) out += ", ";
        out += shape.campos[k] + ": ";
        if (k >= campos.size() || k >= modos.size() || modos[k] < 0) {
            return RunStatus::failure("el campo '" + shape.campos[k] +
                                          "' no se sabe escribir",
                                      inst.line, inst.col);
        }
        RunStatus estado = write_value(campos[k], modos[k], inst, out, true);
        if (!estado.ok) return estado;
    }
    out += "}";
    return RunStatus{};
}

std::int64_t Machine::hash_of(Value v, std::int64_t modo) const {
    if (modo == 0) {
        std::uint64_t z = static_cast<std::uint64_t>(v.i) + 0x9E3779B97F4A7C15ull;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return static_cast<std::int64_t>(z ^ (z >> 31));
    }
    std::string texto;
    if (modo == 2) {
        texto = text_of(v, 3);   // el char en UTF-8
    } else if (const std::string* s = string_of(v.i)) {
        texto = *s;
    }
    std::uint64_t h = 0xCBF29CE484222325ull;
    for (const char c : texto) {
        h = (h ^ static_cast<unsigned char>(c)) * 0x100000001B3ull;
    }
    return static_cast<std::int64_t>(h);
}

std::string Machine::text_of(Value v, std::int64_t modo) const {
    switch (modo) {
        case 0: return std::to_string(v.i);
        case 1: return float_as_python(v.f);
        case 2: return v.i != 0 ? "true" : "false";
        case 3: {
            // un char es un punto de codigo: se escribe en UTF-8
            std::string s;
            const std::uint32_t c = static_cast<std::uint32_t>(v.i);
            if (c < 0x80u) s += static_cast<char>(c);
            else if (c < 0x800u) {
                s += static_cast<char>(0xC0u | (c >> 6));
                s += static_cast<char>(0x80u | (c & 0x3Fu));
            } else if (c < 0x10000u) {
                s += static_cast<char>(0xE0u | (c >> 12));
                s += static_cast<char>(0x80u | ((c >> 6) & 0x3Fu));
                s += static_cast<char>(0x80u | (c & 0x3Fu));
            } else {
                s += static_cast<char>(0xF0u | (c >> 18));
                s += static_cast<char>(0x80u | ((c >> 12) & 0x3Fu));
                s += static_cast<char>(0x80u | ((c >> 6) & 0x3Fu));
                s += static_cast<char>(0x80u | (c & 0x3Fu));
            }
            return s;
        }
        default: return "";
    }
}

}  // namespace suriax::mir::vm
