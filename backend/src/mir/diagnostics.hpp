// Los codigos y mensajes con que el lowering rechaza lo que la VM no ejecuta
// (VM002-VM005), siempre con su posicion.
#pragma once

#include "hir/view.hpp"
#include "mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>

namespace suriax::mir::lowering {

// VM002: desenvolver un 'T?' ('case v', 'x ?? d', una variante sobre un
// sujeto 'E?') y los enums genericos ('enum Res<T, E>').
inline const char kOptionCode[] = "VM002";
std::string option_message(const std::string& source, const std::string& what);
// VM003: una llamada comprobada contra una cota y no contra un tipo
// ('print(x)' con 'T: Print'): el HIR la marca con un HookRef cuyo dueño es
// el parametro de tipo, y el destino depende de la instancia.
inline const char kBoundCallCode[] = "VM003";
// VM004: una lambda. Va antes que VM001: su tipo es un 'fn(A) -> R', pero lo
// que falta es tambien la captura del marco donde se escribio.
inline const char kLambdaCode[] = "VM004";
std::string lambda_message(const std::string& source);
// VM005: 'print(x)' con 'x' un primitivo: la VM solo escribe por '__write__'
// de 'io', que el programa puede no importar.
inline const char kPrintPrimitiveCode[] = "VM005";
std::string print_primitive_message(const std::string& source, const std::string& type);
std::string bound_call_message(const std::string& source, const std::string& owner);

}  // namespace suriax::mir::lowering
