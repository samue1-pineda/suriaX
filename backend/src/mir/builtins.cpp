// Los intrinsecos: sizeof, las funciones nativas y hash.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_sizeof(const pb::Expr& e, Reg& dst) {
    int destino = -1;
    if (e.sizeof_().hook().owner_type().empty() ||
        !hook_function(e.sizeof_().hook(), destino)) {
        // lo mismo que el interprete: un error al EJECUTARLO (RT011), no
        // un programa que no compila. La VM tampoco tiene un layout
        // nativo que contestar: un struct es un handle.
        Inst fallar;
        fallar.op = Op::Fallar;
        fallar.imm = intern("RT011: sizeof sin '__sizeof__' declarado: el "
                             "layout nativo es del backend");
        fallar.line = e.ln();
        fallar.col = e.col();
        emit(std::move(fallar));
        dst = const_int(0, e.ln(), e.col());
        return true;
    }
    // el hook recibe un valor del tipo y no lo mira: le basta con su
    // firma. Se le pasa cero, igual que el interprete le pasa 'None'.
    Reg falso = new_reg();
    Inst cero;
    cero.op = Op::ConstI;
    cero.dst = falso;
    cero.imm = 0;
    emit(std::move(cero));
    dst = new_reg();
    Inst llamar;
    llamar.op = Op::Call;
    llamar.func = destino;
    llamar.dst = dst;
    llamar.args.push_back(falso);
    llamar.line = e.ln();
    llamar.col = e.col();
    emit(std::move(llamar));
    return true;
}

bool Lowering::lower_native(const pb::Expr& e, Reg& dst) {
    const pb::HookRef& ref = e.call().hook();
    if (ref.kind() == pb::HASH) return hash_of(e, dst);
    if (ref.kind() == pb::PRINT) {
        fail(print_primitive_message(module_.source_file(), ref.owner_type()),
              e.ln(), e.col());
        return false;
    }
    if (ref.kind() != pb::LEN || e.call().args_size() != 1) {
        fail("el unico nativo que baja al MIR es 'len' de una cadena",
              e.ln(), e.col());
        return false;
    }
    Reg string_of = kNoReg;
    if (!lower_expression(e.call().args(0), string_of, false)) return false;
    dst = new_reg();
    Inst inst;
    inst.op = Op::LenStr;
    inst.dst = dst;
    inst.a = string_of;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    return true;
}

bool Lowering::hash_of(const pb::Expr& e, Reg& dst) {
    const pb::Expr& arg = e.call().args_size() == 1
        ? e.call().args(0) : e.call().callee().member().obj();
    Reg valor = kNoReg;
    if (!lower_expression(arg, valor, false)) return false;
    pb::Type t;
    if (!concrete_type_of(arg, t)) {
        fail("el tipo de lo que se pasa a 'hash' no se conoce", e.ln(), e.col());
        return false;
    }
    while (t.kind() == pb::ERROR && t.has_inner()) {
        pb::Type dentro = t.inner();
        t = std::move(dentro);
    }
    int modo = -1;
    if (t.kind() == pb::INT || t.kind() == pb::BOOL || t.kind() == pb::BYTE) modo = 0;
    else if (t.kind() == pb::STR) modo = 1;
    else if (t.kind() == pb::CHAR) modo = 2;
    else if (t.kind() == pb::NOMINAL && is_simple_enum(t.name())) modo = 0;
    if (modo >= 0) {
        dst = new_reg();
        Inst h;
        h.op = Op::Hash;
        h.dst = dst;
        h.a = valor;
        h.imm = modo;
        h.line = e.ln();
        h.col = e.col();
        emit(std::move(h));
        return true;
    }
    std::string sin_hash = "un 'float' no tiene hash: NaN no es igual a si mismo";
    if (t.kind() == pb::NOMINAL) {
        pb::HookRef ref;
        ref.set_owner_type(t.name());
        ref.set_kind(pb::HASH);
        int destino = -1;
        if (image_.hook(ref) != nullptr && hook_function(ref, destino)) {
            dst = new_reg();
            Inst llamar;
            llamar.op = Op::Call;
            llamar.dst = dst;
            llamar.func = hook_instance(destino, t);
            llamar.args = {valor};
            llamar.line = e.ln();
            llamar.col = e.col();
            emit(std::move(llamar));
            return true;
        }
        sin_hash = "'" + t.name() + "' no define '__hash__'";
    }
    // lo mismo que el interprete: un error al EJECUTARLO (RT011)
    Inst fallar;
    fallar.op = Op::Fallar;
    fallar.imm = intern("RT011: " + sin_hash);
    fallar.line = e.ln();
    fallar.col = e.col();
    emit(std::move(fallar));
    dst = const_int(0, e.ln(), e.col());
    return true;
}

}  // namespace suriax::mir::lowering
