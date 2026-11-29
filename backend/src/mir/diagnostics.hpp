// Los codigos y mensajes con que el lowering RECHAZA lo que la VM no ejecuta (VM002, VM003, VM004, VM005).
#pragma once

#include "suriax/hir/view.hpp"
#include "suriax/mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>

namespace suriax::mir::lowering {

// VM002: desenvolver un 'T?' ('case v' en un 'match', 'x ?? d', una variante
// sobre un sujeto 'E?') y los enums GENERICOS ('enum Res<T, E>'). Los ejecuta
// el interprete; la VM los RECHAZA al bajar a MIR, con su posicion, nunca
// ejecuta otra cosa: leido sin su campo 'binds', 'case v' seria comparar con
// un slot 'v' sin valor (no entraria nunca, en silencio), y el payload 'T' de
// un enum generico se bajaria con el ancho de un entero sin sustituir.
inline const char kOptionCode[] = "VM002";
std::string option_message(const std::string& source, const std::string& what);
// VM003: una llamada que la Semantica comprobo contra una COTA y no contra un
// tipo ('print(x)' con 'T: Print', 'x.area()' con 'T: Forma'). El HIR la
// marca con un HookRef cuyo dueño es el PARAMETRO de tipo ('T'), igual que
// 'hash(x)': el destino depende de la instancia. El interprete la despacha
// con el tipo del valor; la VM todavia no, y la RECHAZA al bajar a MIR con su
// posicion. Sin esto salia como una llamada 'SIN RESOLVER', sin codigo.
inline const char kBoundCallCode[] = "VM003";
// VM004: una LAMBDA ('lambda (int x) -> bool: x > k'). La ejecuta el
// interprete, con un cuerpo que ve el marco donde se escribio (sus capturas);
// la VM todavia no tiene ni el valor ni ese marco, y la RECHAZA al bajar a
// MIR con su posicion. Va ANTES que VM001: su tipo es un 'fn(A) -> R', pero
// lo que falta no es solo el valor funcion sino la captura.
inline const char kLambdaCode[] = "VM004";
std::string lambda_message(const std::string& source);
// VM005: 'print(x)' con 'x' un PRIMITIVO ('print(5)'). El interprete y el
// target web lo escriben como un f-string escribe '{x}'; la VM no tiene una
// instruccion que escriba sin pasar por '__write__' de 'io', que el programa
// puede no importar, y lo RECHAZA al bajar a MIR con su posicion. Antes
// salia sin codigo ('el unico nativo que baja al MIR es len...').
inline const char kPrintPrimitiveCode[] = "VM005";
std::string print_primitive_message(const std::string& source, const std::string& type);
std::string bound_call_message(const std::string& source, const std::string& owner);

}  // namespace suriax::mir::lowering
