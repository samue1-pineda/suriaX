// La funcion que implementa un hook para un tipo concreto (__free__, __eq__ y los demas).
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::hook_function(const pb::HookRef& ref, int& indice) const {
    const pb::Symbol* simbolo = image_.hook(ref);
    if (simbolo == nullptr) return false;
    int unico = -1;
    int candidatos = 0;
    for (std::size_t i = 0; i < resolved_.functions.size(); ++i) {
        if (resolved_.functions[i].name != simbolo->name()) continue;
        ++candidatos;
        if (unico < 0) unico = static_cast<int>(i);
        // desempate por el DUENO: el primer parametro de un hook es el
        // valor sobre el que actua. Su 'type_id' es del pool de la unidad
        // que DECLARA el hook, no de la que lo llama: leerlo en el pool
        // propio daba otro tipo, y 'sizeof(dt.int8)' caia en el de int16.
        const pb::FunctionDecl* decl = resolved_.functions[i].decl;
        if (decl == nullptr || decl->params_size() == 0) continue;
        const hir::Unit* suya = unit_of(resolved_.functions[i].unit);
        if (suya == nullptr) continue;
        const pb::Type* dueno = nominal_of(
            suya->module(), decl->params(0).type_id());
        if (dueno != nullptr && dueno->name() == ref.owner_type()) {
            indice = static_cast<int>(i);
            return true;
        }
    }
    if (candidatos == 1) {
        indice = unico;
        return true;
    }
    return false;
}

bool Lowering::hook_equality(const pb::Expr& e, Reg izq, Reg der, Reg& dst,
                       bool& hecho) {
    const pb::BinaryOp& nodo = e.binary();
    // el tipo CONCRETO: en una instancia de un generico, 'x == y' con
    // 'T' = un struct con '__eq__' es ese '__eq__' (antes se comparaban
    // los handles y dos claves iguales daban distinto). Tambien de una
    // celda ('self.keys[i] == k'), que el HIR no anota.
    pb::Type tipo;
    if (!concrete_type_of(nodo.left(), tipo)) return true;
    if (tipo.kind() != pb::NOMINAL || is_simple_enum(tipo.name())) return true;
    pb::HookRef ref;
    ref.set_owner_type(tipo.name());
    ref.set_kind(pb::EQ);
    if (image_.hook(ref) == nullptr) return true;
    int destino = -1;
    if (!hook_function(ref, destino)) {
        fail("el '__eq__' de '" + tipo.name() + "' no esta ligado a ninguna "
              "funcion de la imagen", e.ln(), e.col());
        return false;
    }
    destino = hook_instance(destino, tipo);
    Reg igual = new_reg();
    Inst llamar;
    llamar.op = Op::Call;
    llamar.dst = igual;
    llamar.func = static_cast<std::uint32_t>(destino);
    llamar.args = {izq, der};
    llamar.line = e.ln();
    llamar.col = e.col();
    emit(std::move(llamar));
    dst = igual;
    if (nodo.op() == "!=") {
        dst = new_reg();
        Inst no;
        no.op = Op::Not;
        no.dst = dst;
        no.a = igual;
        no.line = e.ln();
        no.col = e.col();
        emit(std::move(no));
    }
    hecho = true;
    return true;
}

}  // namespace suriax::mir::lowering
