// Los mensajes de rechazo del lowering.
#include "diagnostics.hpp"

namespace suriax::mir::lowering {

std::string option_message(const std::string& source, const std::string& what) {
    return std::string(kOptionCode) + ": '" + source + "' " + what +
           ": la VM todavia no lo ejecuta. Ejecutalo con el interprete: "
           "python compiler/main.py <fuente>.srcx --run interpreter";
}

std::string lambda_message(const std::string& source) {
    return std::string(kLambdaCode) + ": '" + source + "' usa una lambda: la "
           "VM todavia no las ejecuta (ni el valor funcion ni lo que lee de su "
           "entorno). Ejecutalo con el interprete: python compiler/main.py "
           "<fuente>.srcx --run interpreter";
}

std::string print_primitive_message(const std::string& source, const std::string& type) {
    return std::string(kPrintPrimitiveCode) + ": '" + source + "' escribe un '" +
           type + "' con 'print(x)': la VM todavia no lo ejecuta. Usa un "
           "f-string ('stdp.print(f\"{x}\")') o ejecutalo con el interprete: "
           "python compiler/main.py <fuente>.srcx --run interpreter";
}

std::string bound_call_message(const std::string& source, const std::string& owner) {
    return std::string(kBoundCallCode) + ": '" + source + "' llama a algo que "
           "promete una cota de '" + owner + "' (un 'print' de 'Print' o un "
           "metodo de un trait): la VM todavia no despacha por el tipo de la "
           "instancia. Ejecutalo con el interprete: python compiler/main.py "
           "<fuente>.srcx --run interpreter";
}

}  // namespace suriax::mir::lowering
