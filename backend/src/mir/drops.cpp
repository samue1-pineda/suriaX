// Las destrucciones de un ambito y la liberacion de memoria.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::destroy(const pb::Block& b) {
    for (const pb::Drop& d : b.drops()) {
        if (closed()) break;   // tras un 'return' no queda nada que morir
        if (!destruction(d)) return false;
    }
    return true;
}

bool Lowering::destruction(const pb::Drop& d) {
    if (d.path_size() == 0) return true;
    const std::string& base = d.path(0);
    const auto vigente = nombres_.find(base);
    if (vigente == nombres_.end()) return true;   // no vive en este marco
    const auto bandera = banderas_.find(vigente->second);
    if (bandera == banderas_.end()) return true;  // no se destruye

    int destino = -1;
    if (d.by_type()) {
        // por su TIPO: solo si lo que hay puede tener algo que destruir
        if (!destructible_by_type(d, vigente->second)) return true;
    } else if (!hook_function(d.hook(), destino)) {
        // el hook no esta ligado: el frontend ya lo dijo, y bajar una
        // llamada a nada seria peor que no bajarla.
        return true;
    }

    // Los indices del camino ANTES de emitir nada: cada tramo es un campo
    // del tipo del tramo ANTERIOR ('e.c.b' busca 'b' en el struct de
    // 'c', no en el de 'e'). Antes se buscaba siempre en el de la base, y
    // si no estaba se salia con un bloque abierto: el destructor de un
    // campo anidado no corria nunca.
    std::vector<int> indices;
    {
        // un 'catch (e)' sin tipo no tiene tipo anotado: sin camino que bajar
        const auto con_tipo = tipos_.find(base);
        const pb::Type* actual = con_tipo == tipos_.end() ? nullptr
                                                           : nominal_of(con_tipo->second);
        if (actual == nullptr && d.path_size() > 1) return true;
        pb::Type concreto_actual;
        if (actual != nullptr) concreto_actual = concrete(*actual);
        for (int i = 1; i < d.path_size(); ++i) {
            if (actual == nullptr) return true;
            const Shapes::Declaration decl = formas_.declaration(concreto_actual.name());
            if (decl.estructura == nullptr) return true;
            int indice = -1;
            for (int k = 0; k < decl.estructura->fields_size(); ++k) {
                if (decl.estructura->fields(k).name() == d.path(i)) { indice = k; break; }
            }
            if (indice < 0) return true;
            indices.push_back(indice);
            const pb::Type* campo = Shapes::type_in(
                *decl.modulo, decl.estructura->fields(indice).type_id());
            if (campo == nullptr) { actual = nullptr; continue; }
            Substitution sus;
            for (int k = 0; k < decl.estructura->type_params_size() &&
                            k < concreto_actual.args_size(); ++k) {
                sus.emplace(decl.estructura->type_params(k), concreto_actual.args(k));
            }
            pb::Type next_pending = substitute(*campo, sus);
            while ((next_pending.kind() == pb::POINTER || next_pending.kind() == pb::NULLABLE) &&
                   next_pending.has_inner()) {
                pb::Type dentro = next_pending.inner();
                next_pending = std::move(dentro);
            }
            concreto_actual = next_pending;
            actual = next_pending.kind() == pb::NOMINAL ? &concreto_actual : nullptr;
        }
    }

    // if (bandera) { __free__(valor); bandera = 0; }
    Reg viva = new_reg();
    Inst carga;
    carga.op = Op::LoadLocal;
    carga.dst = viva;
    carga.slot = bandera->second;
    carga.synthetic = true;
    emit(std::move(carga));

    const BlockId cuerpo = new_block();
    const BlockId sigue = new_block();
    branch(viva, cuerpo, sigue);
    actual_ = cuerpo;

    // el valor a destruir: el local, y despues los campos del camino
    Reg valor = new_reg();
    Inst leer;
    leer.op = Op::LoadLocal;
    leer.dst = valor;
    leer.slot = nombres_.at(base);
    leer.synthetic = true;
    emit(std::move(leer));
    for (const int indice : indices) {
        Reg campo = new_reg();
        Inst get;
        get.op = Op::GetField;
        get.dst = campo;
        get.a = valor;
        get.imm = indice;
        get.synthetic = true;
        emit(std::move(get));
        valor = campo;
    }
    if (d.path_size() > 1) {
        // un campo cedido ('move c.dentro') quedo en -1: ya no es de 'c'
        Reg vacio = new_reg();
        Inst menos_uno;
        menos_uno.op = Op::ConstI;
        menos_uno.dst = vacio;
        menos_uno.imm = -1;
        menos_uno.synthetic = true;
        emit(std::move(menos_uno));
        Reg cedido = new_reg();
        Inst cmp;
        cmp.op = Op::EqI;
        cmp.dst = cedido;
        cmp.a = valor;
        cmp.b = vacio;
        cmp.synthetic = true;
        emit(std::move(cmp));
        const BlockId destruye = new_block();
        branch(cedido, sigue, destruye);
        actual_ = destruye;
    }

    if (d.by_type()) {
        // 'Destruir' corre el glue y ya libera la memoria de lo que
        // destruye. Un 'catch (e)' sin tipo pasa su etiqueta: lo lanzado
        // puede no ser un objeto ('throw 7').
        Reg tag_of = kNoReg;
        const auto sin_tipo = etiqueta_de_slot_.find(vigente->second);
        if (d.path_size() == 1 && sin_tipo != etiqueta_de_slot_.end()) {
            tag_of = load_slot(sin_tipo->second, 0, 0);
        }
        emit_destroy(valor, tag_of, d.path_size() > 1);
        if (d.path_size() == 1) clear_flag(bandera->second);
        jump(sigue);
        actual_ = sigue;
        return true;
    }
    Inst llamar;
    llamar.op = Op::Call;
    llamar.func = destino;
    llamar.args.push_back(valor);
    llamar.synthetic = true;
    llamar.destructor = true;
    emit(std::move(llamar));
    // La destruccion de la RAIZ la deja muerta: su memoria se libera y su
    // bandera se apaga. La de un CAMPO ('c.dentro') solo corre el
    // destructor del campo: la raiz sigue viva hasta que la libera su
    // ambito (con el campo dentro), y apagar su bandera aqui se saltaba
    // los demas campos y la raiz.
    if (d.path_size() == 1) {
        if (is_owned_slot(nombres_.at(base))) emit_free(valor);
        clear_flag(bandera->second);
    }
    jump(sigue);
    actual_ = sigue;
    return true;
}

bool Lowering::destructible_by_type(const pb::Drop& d, std::uint32_t slot) const {
    if (d.path_size() > 1) return true;
    if (etiqueta_de_slot_.count(slot) != 0) return true;
    const auto con_tipo = tipos_.find(d.path(0));
    if (con_tipo == tipos_.end() || con_tipo->second == 0 ||
        con_tipo->second >= static_cast<std::uint32_t>(module_.types_size())) {
        return false;
    }
    return formas_.is_owned(concrete(module_.types(static_cast<int>(con_tipo->second))));
}

void Lowering::emit_destroy(Reg r, Reg tag_of, bool solo_bloque) {
    Inst d;
    d.op = Op::Destruir;
    d.a = r;
    d.b = tag_of;
    d.imm = solo_bloque ? 1 : 0;
    d.synthetic = true;
    emit(std::move(d));
}

void Lowering::emit_free(Reg r) {
    Inst f;
    f.op = Op::Free;
    f.a = r;
    f.synthetic = true;
    emit(std::move(f));
}

void Lowering::release_if_alive(std::uint32_t slot, bool por_tipo) {
    if (!is_owned_slot(slot) || closed()) return;
    const auto bandera = banderas_.find(slot);
    if (bandera == banderas_.end()) return;
    Reg viva = new_reg();
    Inst carga;
    carga.op = Op::LoadLocal;
    carga.dst = viva;
    carga.slot = bandera->second;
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
    const auto sin_tipo = etiqueta_de_slot_.find(slot);
    if (por_tipo || por_tipo_.count(slot) != 0) {
        emit_destroy(valor, sin_tipo == etiqueta_de_slot_.end()
                                   ? kNoReg : load_slot(sin_tipo->second, 0, 0));
    } else if (sin_tipo == etiqueta_de_slot_.end()) {
        emit_free(valor);
    } else {
        Reg tag_of = new_reg();
        Inst leer_et;
        leer_et.op = Op::LoadLocal;
        leer_et.dst = tag_of;
        leer_et.slot = sin_tipo->second;
        leer_et.synthetic = true;
        emit(std::move(leer_et));
        Inst f;
        f.op = Op::FreeLanzado;
        f.a = valor;
        f.b = tag_of;
        f.synthetic = true;
        emit(std::move(f));
    }
    clear_flag(bandera->second);
    jump(sigue);
    actual_ = sigue;
}

void Lowering::release_owned(std::size_t nivel) {
    if (nivel >= propios_.size()) return;
    const std::vector<std::uint32_t>& lista = propios_[nivel];
    for (auto it = lista.rbegin(); it != lista.rend(); ++it) release_if_alive(*it);
}

bool Lowering::is_owned_local(const pb::Expr& e) const {
    if (e.node_case() != pb::Expr::kIdentifier) return false;
    const auto slot = nombres_.find(e.identifier().name());
    return slot != nombres_.end() && is_owned_slot(slot->second) &&
           !is_cell(slot->second);
}

}  // namespace suriax::mir::lowering
