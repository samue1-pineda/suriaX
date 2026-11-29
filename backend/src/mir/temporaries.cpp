// Los TEMPORALES: valores que poseen recursos y que se destruyen al terminar su sentencia.
#include "lowering.hpp"

namespace suriax::mir::lowering {

void Lowering::register_temporary(Reg valor, const pb::HookRef& hook) {
    if (hook.owner_type().empty()) return;
    int destino = -1;
    if (!hook_function(hook, destino)) return;   // el frontend ya lo dijo
    consume(valor);   // lo suelta este camino (con su destructor)
    const std::uint32_t slot = new_slot(
        Type::I64, "<temporal:" + std::to_string(fn_.slots.size()) + ">");
    const std::uint32_t bandera = new_slot(
        Type::I64, "<vivo:temporal:" + std::to_string(slot) + ">");
    banderas_.emplace(slot, bandera);
    temporal_hook_.emplace(slot, destino);
    Inst emit_store;
    emit_store.op = Op::StoreLocal;
    emit_store.slot = slot;
    emit_store.a = valor;
    emit_store.synthetic = true;
    emit(std::move(emit_store));
    set_flag(bandera);
    temporales_.push_back(slot);
    if (!en_try_.empty()) en_try_.back().push_back(slot);
}

void Lowering::register_temporary_by_type(Reg valor) {
    consume(valor);
    const std::uint32_t slot = new_slot(
        Type::I64, "<temporal:" + std::to_string(fn_.slots.size()) + ">");
    const std::uint32_t bandera = new_slot(
        Type::I64, "<vivo:temporal:" + std::to_string(slot) + ">");
    banderas_.emplace(slot, bandera);
    temporal_hook_.emplace(slot, -1);
    Inst emit_store;
    emit_store.op = Op::StoreLocal;
    emit_store.slot = slot;
    emit_store.a = valor;
    emit_store.synthetic = true;
    emit(std::move(emit_store));
    set_flag(bandera);
    temporales_.push_back(slot);
    if (!en_try_.empty()) en_try_.back().push_back(slot);
}

bool Lowering::drop_temporaries(std::size_t marca) {
    while (temporales_.size() > marca) {
        const std::uint32_t slot = temporales_.back();
        temporales_.pop_back();
        if (closed()) continue;   // tras un 'return' ya los solto la salida
        if (!destroy_temporary(slot)) return false;
    }
    return true;
}

bool Lowering::destroy_temporary(std::uint32_t slot) {
    const std::uint32_t bandera = banderas_.at(slot);
    Reg viva = new_reg();
    Inst carga;
    carga.op = Op::LoadLocal;
    carga.dst = viva;
    carga.slot = bandera;
    carga.synthetic = true;
    emit(std::move(carga));
    const BlockId cuerpo = new_block();
    const BlockId sigue = new_block();
    branch(viva, cuerpo, sigue);
    actual_ = cuerpo;
    Reg valor = new_reg();
    Inst leer;
    leer.op = Op::LoadLocal;
    leer.dst = valor;
    leer.slot = slot;
    leer.synthetic = true;
    emit(std::move(leer));
    if (temporal_hook_.at(slot) < 0) {
        emit_destroy(valor);    // por su tipo (ya libera la memoria)
    } else {
        Inst llamar;
        llamar.op = Op::Call;
        llamar.func = temporal_hook_.at(slot);
        llamar.args.push_back(valor);
        llamar.synthetic = true;
        llamar.destructor = true;
        emit(std::move(llamar));
        emit_free(valor);
    }
    clear_flag(bandera);
    jump(sigue);
    actual_ = sigue;
    return true;
}

bool Lowering::destroy_until(std::size_t hasta) {
    for (std::size_t i = ambitos_.size(); i > hasta; --i) {
        if (!destroy(*ambitos_[i - 1])) return false;
        release_owned(i - 1);
        // salir del ambito de un try/catch con 'finally' lo corre
        for (auto r = finales_.rbegin(); r != finales_.rend(); ++r) {
            if (r->ambitos == i - 1 && !emit_finally(*r, false)) return false;
        }
    }
    return true;
}

void Lowering::clear_flag(std::uint32_t slot) {
    Reg cero = new_reg();
    Inst c;
    c.op = Op::ConstI;
    c.dst = cero;
    c.imm = 0;
    emit(std::move(c));
    Inst st;
    st.op = Op::StoreLocal;
    st.slot = slot;
    st.a = cero;
    st.synthetic = true;
    emit(std::move(st));
}

void Lowering::set_flag(std::uint32_t slot) {
    Reg uno = new_reg();
    Inst c;
    c.op = Op::ConstI;
    c.dst = uno;
    c.imm = 1;
    emit(std::move(c));
    Inst st;
    st.op = Op::StoreLocal;
    st.slot = slot;
    st.a = uno;
    st.synthetic = true;
    emit(std::move(st));
}

}  // namespace suriax::mir::lowering
