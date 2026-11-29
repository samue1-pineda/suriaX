// Aritmetica de la VM con la semantica del interprete: enteros de ancho fijo, binary32/16, division truncada y el texto de un flotante. Todo inline: lo usa el bucle de despacho.
#pragma once

#include "suriax/mir/vm.hpp"
#include "suriax/mir/externo.hpp"
#include "suriax/mir/rutas.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <iomanip>
#include <sstream>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include "frame.hpp"

namespace suriax::mir::vm {

// 'cast<int8>(300)' -> 44: se queda con los bits bajos y reinterpreta la
// mitad alta como negativa (complemento a dos, como C). En aritmetica sin
// signo, que es donde el desborde esta definido.
inline std::int64_t narrow_int(std::int64_t valor, std::int64_t bits) {
    const std::uint64_t modulo = std::uint64_t{1} << bits;
    const std::uint64_t bajos = static_cast<std::uint64_t>(valor) & (modulo - 1);
    if (bajos >= (modulo >> 1)) {
        return -static_cast<std::int64_t>(modulo - bajos);
    }
    return static_cast<std::int64_t>(bajos);
}
// Redondeo a IEEE-754 binary32, con el desborde a infinito explicito: en C++
// convertir a 'float' un valor fuera de rango es indefinido, y un 'cast' no
// puede depender de eso. El umbral es el punto medio entre FLT_MAX y 2^128.
inline double to_binary32(double x) {
    if (!std::isfinite(x)) return x;
    const double umbral = std::ldexp(2.0 - std::ldexp(1.0, -24), 127);
    if (std::fabs(x) >= umbral) return std::copysign(HUGE_VAL, x);
    return static_cast<double>(static_cast<float>(x));
}
// Redondeo a IEEE-754 binary16 (11 bits de significando, exponente minimo
// -14, subnormales hasta 2^-24), al par mas cercano como 'struct.pack("e")'.
// C++20 no trae 'std::float16_t', asi que se hace a mano: dividir por el
// cuanto del binade es exacto (potencia de dos) y 'nearbyint' redondea al par.
inline double to_binary16(double x) {
    if (!std::isfinite(x) || x == 0.0) return x;
    const double magnitud = std::fabs(x);
    if (magnitud >= 65520.0) return std::copysign(HUGE_VAL, x);   // > 65504
    int exponente = 0;
    // magnitud = m * 2^exponente, m en [0.5, 1): solo interesa el exponente
    static_cast<void>(std::frexp(magnitud, &exponente));
    const int cuanto = std::max(exponente - 11, -24);
    const double redondeado =
        std::ldexp(std::nearbyint(std::ldexp(magnitud, -cuanto)), cuanto);
    return std::copysign(redondeado, x);
}
// Un float escrito EXACTAMENTE como 'str(x)' de Python, que es lo que hace
// el interprete: los MENOS digitos que reproducen el valor ('0.1', no
// '0.10000000000000001'), notacion cientifica si el exponente es < -4 o
// >= 16 ('1e+16', '1.5e-05'), y siempre con parte decimal ('4.0').
// 'setprecision(17)' daba 17 digitos fijos: PI salia '3.1415926535897931'.
inline std::string float_as_python(double x) {
    if (std::isnan(x)) return "nan";
    if (std::isinf(x)) return x > 0 ? "inf" : "-inf";
    char buf[64];
    // 'scientific' sin precision = los digitos mas cortos que ida y vuelta
    // dan el mismo double (C++17)
    const auto r = std::to_chars(buf, buf + sizeof buf, x, std::chars_format::scientific);
    std::string s(buf, r.ptr);
    const bool negativo = !s.empty() && s[0] == '-';
    if (negativo) s.erase(0, 1);
    const std::size_t e = s.find('e');
    const int exponente = std::stoi(s.substr(e + 1));
    std::string digitos;
    for (std::size_t i = 0; i < e; ++i) {
        if (s[i] != '.') digitos += s[i];
    }
    std::string salida;
    if (exponente >= -4 && exponente < 16) {
        if (exponente >= 0) {
            const auto enteros = static_cast<std::size_t>(exponente) + 1;
            if (digitos.size() <= enteros) {
                salida = digitos + std::string(enteros - digitos.size(), '0') + ".0";
            } else {
                salida = digitos.substr(0, enteros) + "." + digitos.substr(enteros);
            }
        } else {
            salida = "0." + std::string(static_cast<std::size_t>(-exponente - 1), '0') +
                     digitos;
        }
    } else {
        salida = digitos.substr(0, 1);
        if (digitos.size() > 1) salida += "." + digitos.substr(1);
        char exp[8];
        std::snprintf(exp, sizeof exp, "e%c%02d", exponente < 0 ? '-' : '+',
                      exponente < 0 ? -exponente : exponente);
        salida += exp;
    }
    return negativo ? "-" + salida : salida;
}
// La division entera TRUNCA HACIA CERO (como C y como 'i64.div_s'), no hacia
// abajo. Va junto al resto porque las dos operaciones se sostienen: con este
// cociente y aquel resto se cumple '(a/b)*b + a%b == a'.
inline std::int64_t div_trunc(std::int64_t a, std::int64_t b) {
    // INT_MIN / -1 desborda: en complemento a dos el resultado no cabe. Se
    // envuelve, que es lo que hace la maquina y lo que hace el interprete.
    if (a == std::numeric_limits<std::int64_t>::min() && b == -1) return a;
    return a / b;
}
inline std::int64_t rem_trunc(std::int64_t a, std::int64_t b) {
    if (a == std::numeric_limits<std::int64_t>::min() && b == -1) return 0;
    return a % b;
}

}  // namespace suriax::mir::vm
