// Las llamadas al host de la libreria 'text'.
#include "machine.hpp"

namespace suriax::mir::vm {

bool Machine::text_call(const std::string& nombre, const Inst& inst,
                      Frame& frame, RunStatus& status) {
    const auto arg = [&](std::size_t i) -> Value { return frame.regs[inst.args[i]]; };
    const auto texto = [&](std::size_t i) -> std::string {
        const std::string* t = string_of(arg(i).i);
        return t == nullptr ? std::string() : *t;
    };
    const auto devolver = [&](std::int64_t v) {
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = v;
    };
    status = RunStatus{};
    if (nombre == "__trozo__" && inst.args.size() == 3) {
        const std::string s = texto(0);
        const std::size_t largo = code_points_of(arg(0).i, s).largo;
        const std::int64_t desde = arg(1).i;
        const std::int64_t hasta = arg(2).i;
        if (desde < 0 || desde > hasta || static_cast<std::size_t>(hasta) > largo) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               "el trozo [" + std::to_string(desde) + ", " +
                                   std::to_string(hasta) + ") no cabe en una cadena de " +
                                   std::to_string(largo) + " caracteres",
                               inst.line, inst.col);
            return true;
        }
        const std::size_t a = byte_of(s, static_cast<std::size_t>(desde));
        const std::size_t b = byte_of(s, static_cast<std::size_t>(hasta));
        devolver(internal_error(s.substr(a, b - a)));
        return true;
    }
    if (nombre == "__buscar__" && inst.args.size() == 3) {
        const std::string s = texto(0);
        const std::size_t largo = code_points_of(arg(0).i, s).largo;
        const std::int64_t desde = arg(2).i;
        if (desde < 0 || static_cast<std::size_t>(desde) > largo) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               "buscar desde " + std::to_string(desde) +
                                   " en una cadena de " + std::to_string(largo) +
                                   " caracteres",
                               inst.line, inst.col);
            return true;
        }
        const std::size_t pos = s.find(texto(1), byte_of(s, static_cast<std::size_t>(desde)));
        devolver(pos == std::string::npos
                     ? -1 : static_cast<std::int64_t>(chars_until(s, pos)));
        return true;
    }
    if (nombre == "__empieza__" && inst.args.size() == 2) {
        const std::string s = texto(0);
        const std::string p = texto(1);
        devolver(s.size() >= p.size() && s.compare(0, p.size(), p) == 0 ? 1 : 0);
        return true;
    }
    if (nombre == "__termina__" && inst.args.size() == 2) {
        const std::string s = texto(0);
        const std::string p = texto(1);
        devolver(s.size() >= p.size() &&
                 s.compare(s.size() - p.size(), p.size(), p) == 0 ? 1 : 0);
        return true;
    }
    if (nombre == "__unir__" && inst.args.size() == 3) {
        const HeapObject* block = object(arg(0).i);
        const std::int64_t n = arg(1).i;
        if (block == nullptr || n < 0 || static_cast<std::size_t>(n) > block->cells()) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               "unir " + std::to_string(n) +
                                   " partes de un bloque que no las tiene",
                               inst.line, inst.col);
            return true;
        }
        const std::string separador = texto(2);
        std::string salida;
        for (std::int64_t i = 0; i < n; ++i) {
            if (i != 0) salida += separador;
            // se vuelve a pedir: 'cadena' no mueve el monton, pero no cuesta
            const std::string* parte = string_of(object(arg(0).i)->campos[static_cast<std::size_t>(i)].i);
            if (parte != nullptr) salida += *parte;
        }
        devolver(internal_error(std::move(salida)));
        return true;
    }
    if (nombre == "__entero_de__" && inst.args.size() == 1) {
        const std::string s = texto(0);
        std::size_t i = (!s.empty() && (s[0] == '+' || s[0] == '-')) ? 1 : 0;
        bool bien = i < s.size();
        for (std::size_t k = i; k < s.size(); ++k) {
            if (s[k] < '0' || s[k] > '9') bien = false;
        }
        if (!bien) {
            status = raise_exception("ConversionInvalida", "EXC004",
                               "'" + s + "' no es un entero", inst.line, inst.col);
            return true;
        }
        // acumulado en negativo: el minimo de 64 bits cabe, su opuesto no
        const bool negativo = s[0] == '-';
        std::int64_t v = 0;
        for (std::size_t k = i; k < s.size(); ++k) {
            const int d = s[k] - '0';
            if (v < (std::numeric_limits<std::int64_t>::min() + d) / 10) {
                status = raise_exception("ConversionInvalida", "EXC004",
                                   "'" + s + "' no cabe en un int", inst.line, inst.col);
                return true;
            }
            v = v * 10 - d;
        }
        if (!negativo) {
            if (v == std::numeric_limits<std::int64_t>::min()) {
                status = raise_exception("ConversionInvalida", "EXC004",
                                   "'" + s + "' no cabe en un int", inst.line, inst.col);
                return true;
            }
            v = -v;
        }
        devolver(v);
        return true;
    }
    if (nombre == "__flotante_de__" && inst.args.size() == 1) {
        // la gramatica de 'text.parse_float' (la misma que el interprete),
        // y despues 'strtod': el 'double' mas cercano, como 'float()' de
        // Python. La VM no llama a 'setlocale': el punto decimal es '.'.
        const std::string s = texto(0);
        std::size_t i = 0;
        const auto cifras = [&]() {
            const std::size_t desde = i;
            while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
            return i > desde;
        };
        if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
        bool bien = cifras();
        if (bien && i < s.size() && s[i] == '.') {
            ++i;
            bien = cifras();
        }
        if (bien && i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
            ++i;
            if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
            bien = cifras();
        }
        if (!bien || i != s.size()) {
            status = raise_exception("ConversionInvalida", "EXC004",
                               "'" + s + "' no es un float", inst.line, inst.col);
            return true;
        }
        const double x = std::strtod(s.c_str(), nullptr);
        if (std::isinf(x)) {
            status = raise_exception("ConversionInvalida", "EXC004",
                               "'" + s + "' no cabe en un float", inst.line, inst.col);
            return true;
        }
        if (inst.dst != kNoReg) frame.regs[inst.dst].f = x;
        return true;
    }
    if (nombre == "__bits_de_float__" && inst.args.size() == 1) {
        const double x = arg(0).f;
        std::int64_t bits = 0;
        std::memcpy(&bits, &x, sizeof bits);
        devolver(bits);
        return true;
    }
    if (nombre == "__float_de_bits__" && inst.args.size() == 1) {
        const std::int64_t bits = arg(0).i;
        double x = 0;
        std::memcpy(&x, &bits, sizeof x);
        if (inst.dst != kNoReg) frame.regs[inst.dst].f = x;
        return true;
    }
    if (nombre == "__utf8_largo__" && inst.args.size() == 1) {
        devolver(static_cast<std::int64_t>(texto(0).size()));
        return true;
    }
    if (nombre == "__utf8_a_bytes__" && inst.args.size() == 3) {
        const std::string s = texto(0);
        HeapObject* destino = object(arg(1).i);
        const std::int64_t n = arg(2).i;
        if (destino == nullptr || !destino->de_bytes ||
            static_cast<std::size_t>(n) != s.size() || s.size() > destino->octetos.size()) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               std::to_string(n) + " bytes no caben en el bloque",
                               inst.line, inst.col);
            return true;
        }
        std::copy(s.begin(), s.end(), destino->octetos.begin());
        devolver(0);
        return true;
    }
    if (nombre == "__utf8_de_bytes__" && inst.args.size() == 2) {
        const HeapObject* datos = object(arg(0).i);
        const std::int64_t n = arg(1).i;
        if (datos == nullptr || !datos->de_bytes || n < 0 ||
            static_cast<std::size_t>(n) > datos->octetos.size()) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               std::to_string(n) + " bytes de un bloque que no los tiene",
                               inst.line, inst.col);
            return true;
        }
        std::string s(datos->octetos.begin(), datos->octetos.begin() + n);
        if (!is_utf8(s)) {
            status = raise_exception("ConversionInvalida", "EXC004",
                               "los bytes no son UTF-8 valido", inst.line, inst.col);
            return true;
        }
        devolver(internal_error(std::move(s)));
        return true;
    }
    return false;
}

}  // namespace suriax::mir::vm
