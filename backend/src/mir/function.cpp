// Lowering de una funcion entera: el recorrido principal, el desenrollado al salir por una excepcion y la funcion de inicializacion del modulo.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::run(const pb::FunctionDecl& decl,
         const std::vector<hir::Slot>& slots,
         std::uint32_t ln, std::uint32_t col,
         const std::vector<std::string>& direcciones) {
    // VM001 antes que nada: un slot o un retorno de tipo funcion no es un
    // tipo que falte representar, es una construccion que la VM no
    // ejecuta todavia, y el mensaje lo tiene que decir asi.
    //
    // En el PROGRAMA se rechaza al bajar (y 'suri --run compiler' lo
    // ejecuta en el interprete). En una LIBRERIA no: 'array.vector'
    // declara 'sort_by(fn(T ptr, T ptr) -> int cmp)' y todo programa que
    // usa un Vector la importa. La funcion se baja a un cuerpo que FALLA
    // con VM001 si alguien la llama —y quien la llame desde el programa
    // ya se rechazo al bajar, porque le pasa un valor funcion—.
    const pb::Type* function_type = nullptr;
    for (const hir::Slot& slot : slots) {
        function_type = function_type_of(slot.type_id);
        if (function_type != nullptr) break;
    }
    if (function_type == nullptr) function_type = function_type_of(decl.return_type_id());
    if (function_type != nullptr) {
        if (unidad_.empty()) {
            fail(hir::function_values_message(module_.source_file(), *function_type),
                  ln, col);
            return false;
        }
        trap_function_value(decl, slots, *function_type, ln, col);
        return true;
    }
    for (const hir::Slot& slot : slots) {
        Type tipo;
        if (!mir_type_of(module_, slot.type_id, tipo)) {
            fail("el slot '" + slot.name + "' es de tipo " +
                      notation(slot.type_id) + " y el MIR no lo "
                      "representa todavia" + why_not(slot.type_id),
                  ln, col);
            return false;
        }
        fn_.slots.push_back(tipo);
        fn_.slot_names.push_back(slot.name);
        const auto indice = static_cast<std::uint32_t>(fn_.slots.size() - 1);
        tipo_slot_[indice] = slot.type_id;
        if (slot.parameter) {
            fn_.params++;
            nombres_[slot.name] = indice;
            tipos_[slot.name] = slot.type_id;
        } else {
            // Una local es visible desde SU declaracion, y cada
            // declaracion tiene su slot: dos 'var' homonimas en ambitos
            // distintos (un 'str nombre' en un 'if' y un 'Token nombre'
            // despues) compartian el primero, con su tipo. 'resolve'
            // entrega los slots en el orden en que 'lower_var_decl' los va a
            // encontrar.
            pendientes_[slot.name].push_back(Pending{indice, slot.type_id});
        }
    }
    // Un escalar al que se le toma la direccion vive en una CELDA: el
    // slot guarda su handle, leerlo es leer la celda y '&n' es el handle.
    // Es la celda la que se libera al cerrar su ambito, como un objeto
    // propio (por eso entra en 'slot_propio_' y tiene bandera).
    for (std::size_t i = 0; i < fn_.slots.size(); ++i) {
        const auto indice = static_cast<std::uint32_t>(i);
        if (std::find(direcciones.begin(), direcciones.end(), fn_.slot_names[i]) ==
            direcciones.end()) {
            continue;
        }
        const auto tipo = tipo_slot_.find(indice);
        if (tipo == tipo_slot_.end() ||
            tipo->second >= static_cast<std::uint32_t>(module_.types_size())) {
            continue;
        }
        const pb::Type t = concrete(module_.types(static_cast<int>(tipo->second)));
        // un enum SIN payload es un entero: con su direccion tomada vive
        // en una celda, como un 'int' (antes '&e' daba el valor y 'p[0]'
        // fallaba solo en la VM)
        if (is_scalar(t) || t.kind() == pb::STR ||
            (t.kind() == pb::NOMINAL && is_simple_enum(t.name()))) {
            celdas_.insert(indice);
        }
    }

    // Una BANDERA por local destruible. Se crean aqui, con el resto de
    // los slots, porque un slot que naciera a mitad del lowering
    // invalidaria los indices ya emitidos.
    std::vector<std::string> destruibles;
    collect_destructibles(decl.body(), destruibles);
    collect_drops(decl.body());
    const std::size_t declarados = fn_.slots.size();
    for (std::size_t i = 0; i < declarados; ++i) {
        const std::string nombre = fn_.slot_names[i];
        if (std::find(destruibles.begin(), destruibles.end(), nombre) ==
            destruibles.end()) {
            continue;
        }
        fn_.slots.push_back(Type::I64);
        fn_.slot_names.push_back("<vivo:" + nombre + ">");
        banderas_.emplace(static_cast<std::uint32_t>(i),
                          static_cast<std::uint32_t>(fn_.slots.size() - 1));
    }

    // ...y una por slot cuyo valor es un OBJETO PROPIO (aunque no tenga
    // destructor): su memoria se libera al morir su dueño
    for (std::size_t i = 0; i < declarados; ++i) {
        const auto indice = static_cast<std::uint32_t>(i);
        const auto tipo = tipo_slot_.find(indice);
        if (tipo == tipo_slot_.end() ||
            tipo->second >= static_cast<std::uint32_t>(module_.types_size())) {
            continue;
        }
        if (celdas_.count(indice) == 0 &&
            !formas_.is_owned(concrete(module_.types(static_cast<int>(tipo->second))))) {
            continue;
        }
        slot_propio_.insert(indice);
        if (banderas_.count(indice) == 0) {
            fn_.slots.push_back(Type::I64);
            fn_.slot_names.push_back("<vivo:" + fn_.slot_names[i] + ">");
            banderas_.emplace(indice, static_cast<std::uint32_t>(fn_.slots.size() - 1));
        }
    }

    if (decl.return_type_id() < static_cast<std::uint32_t>(module_.types_size())) {
        retorno_ = concrete(module_.types(static_cast<int>(decl.return_type_id())));
    }
    if (!mir_type_of(module_, decl.return_type_id(), fn_.result)) {
        fail("el retorno de '" + decl.name() + "' es de tipo " +
                  notation(decl.return_type_id()) + " y el MIR no lo "
                  "representa todavia" + why_not(decl.return_type_id()),
              ln, col);
        return false;
    }

    actual_ = new_block();
    // Un parametro por valor ES dueño de lo que recibe desde que empieza
    // el cuerpo (la regla de la 0.3.1): su bandera nace ENCENDIDA. Una
    // local la enciende su declaracion; un parametro no tiene
    // declaracion en el cuerpo, y sin esto su 'drop' no corria nunca.
    for (std::uint32_t i = 0; i < fn_.params; ++i) {
        const auto bandera = banderas_.find(i);
        if (bandera != banderas_.end()) set_flag(bandera->second);
    }
    // un parametro escalar al que se le toma la direccion pasa a su celda
    for (std::uint32_t i = 0; i < fn_.params; ++i) {
        if (celdas_.count(i) == 0) continue;
        Reg valor = load_slot(i, ln, col);
        Reg celda = cell_with(valor, ln, col);
        store_in_slot(i, celda, ln, col);
    }
    if (!lower_block(decl.body())) return false;
    // los parametros propios mueren al salir (por el final del cuerpo;
    // 'return' los suelta por su cuenta)
    if (!closed()) release_params();
    // Un cuerpo que se acaba sin 'return': si la funcion devuelve algo, es
    // RT017 al llegar ahi (como en el interprete; antes el llamador recibia
    // un registro sin escribir). Si el camino no se recorre nunca —el
    // bloque de despues de un 'if' cuyas dos ramas devuelven—, no cuesta
    // nada.
    if (fn_.blocks[actual_].term == Term::Unreachable && fn_.result != Type::Void) {
        Inst fallar;
        fallar.op = Op::Fallar;
        fallar.imm = intern("RT017: la función '" + decl.name() + "' terminó sin "
                             "devolver un valor y su tipo de retorno no es 'void'");
        fallar.line = ln;
        fallar.col = col;
        emit(std::move(fallar));
    }
    if (fn_.blocks[actual_].term == Term::Unreachable) {
        fn_.blocks[actual_].term = Term::Return;
        fn_.blocks[actual_].has_value = false;
    }
    return function_cleanup();
}

bool Lowering::function_cleanup() {
    std::vector<std::uint32_t> destruibles;
    for (const auto& [slot, bandera] : banderas_) destruibles.push_back(slot);
    if (destruibles.empty()) return true;
    std::sort(destruibles.begin(), destruibles.end());
    if (fn_.throw_slot < 0) {
        fn_.throw_slot = static_cast<int>(new_slot(Type::I64, "<lanzado>"));
        fn_.tag_slot = static_cast<int>(new_slot(Type::I64, "<etiqueta>"));
    }
    const std::size_t antes = fn_.blocks.size();
    const int previo = protegido_;
    protegido_ = -1;
    const BlockId limpieza = new_block();
    actual_ = limpieza;
    for (auto it = destruibles.rbegin(); it != destruibles.rend(); ++it) {
        if (!destroy_slot(*it)) return false;
    }
    rethrow_in_flight();
    protegido_ = previo;
    // los bloques de ANTES de la limpieza que no tenian 'try' que los
    // atrapara: su excepcion pasa por aqui
    for (std::size_t i = 0; i < antes; ++i) {
        Block& b = fn_.blocks[i];
        if (b.handler < 0) b.handler = static_cast<int>(limpieza);
    }
    return true;
}

void Lowering::rethrow_in_flight() {
    if (closed()) return;
    Reg valor = new_reg();
    Inst leer;
    leer.op = Op::LoadLocal;
    leer.dst = valor;
    leer.slot = static_cast<std::uint32_t>(fn_.throw_slot);
    leer.synthetic = true;
    emit(std::move(leer));
    Block& b = current_block();
    b.term = Term::Throw;
    b.value = valor;
    b.has_value = true;
    b.tag = -1;
}

bool Lowering::destroy_slot(std::uint32_t indice) {
    if (temporal_hook_.count(indice) != 0) return destroy_temporary(indice);
    const std::string nombre = fn_.slot_names[indice];
    const auto drops = drops_por_nombre_.find(nombre);
    if (drops == drops_por_nombre_.end()) {
        release_if_alive(indice);   // sin destructor: solo su memoria
        return true;
    }
    const auto antes = nombres_.find(nombre);
    const bool habia = antes != nombres_.end();
    const std::uint32_t slot_previo = habia ? antes->second : 0;
    const auto tipo_antes = tipos_.find(nombre);
    const bool tenia_tipo = tipo_antes != tipos_.end();
    const std::uint32_t tipo_previo = tenia_tipo ? tipo_antes->second : 0;
    nombres_[nombre] = indice;
    const auto tipo = tipo_slot_.find(indice);
    if (tipo != tipo_slot_.end()) tipos_[nombre] = tipo->second;
    bool ok = true;
    for (const pb::Drop* d : drops->second) {
        if (!destruction(*d)) { ok = false; break; }
    }
    if (habia) nombres_[nombre] = slot_previo; else nombres_.erase(nombre);
    if (tenia_tipo) tipos_[nombre] = tipo_previo; else tipos_.erase(nombre);
    if (ok) release_if_alive(indice);
    return ok;
}

void Lowering::collect_drops(const pb::Block& b) {
    for (const pb::Drop& d : b.drops()) {
        if (d.path_size() == 0) continue;
        auto& lista = drops_por_nombre_[d.path(0)];
        bool repetida = false;
        for (const pb::Drop* otra : lista) {
            if (otra->path_size() != d.path_size()) continue;
            bool igual = true;
            for (int i = 0; i < d.path_size(); ++i) {
                if (otra->path(i) != d.path(i)) { igual = false; break; }
            }
            if (igual) { repetida = true; break; }
        }
        if (!repetida) lista.push_back(&d);
    }
    const auto sub = [this](const pb::Block& x) { collect_drops(x); };
    for (const pb::Stmt& st : b.statements()) {
        switch (st.node_case()) {
            case pb::Stmt::kBlock: sub(st.block()); break;
            case pb::Stmt::kIfStmt: {
                const pb::IfStmt* n = &st.if_stmt();
                while (n != nullptr) {
                    sub(n->then_block());
                    if (n->has_else_block()) { sub(n->else_block()); n = nullptr; }
                    else if (n->has_else_if()) n = &n->else_if();
                    else n = nullptr;
                }
                break;
            }
            case pb::Stmt::kWhileStmt: sub(st.while_stmt().body()); break;
            case pb::Stmt::kMatchStmt:
                for (const pb::CaseArm& arm : st.match_stmt().cases()) {
                    if (arm.body().node_case() == pb::Stmt::kBlock) sub(arm.body().block());
                }
                break;
            case pb::Stmt::kTryStmt:
                sub(st.try_stmt().try_block());
                for (const pb::CatchClause& c : st.try_stmt().catches()) sub(c.block());
                if (st.try_stmt().has_finally_block()) sub(st.try_stmt().finally_block());
                break;
            default: break;
        }
    }
}

bool Lowering::module_level(const pb::Module& modulo) {
    if (fn_.blocks.empty()) actual_ = new_block();
    else actual_ = static_cast<BlockId>(fn_.blocks.size() - 1);
    for (const pb::Decl& decl : modulo.items()) {
        if (decl.node_case() != pb::Decl::kStatement) continue;
        const pb::Stmt& stmt = decl.statement();
        if (stmt.node_case() != pb::Stmt::kVarDecl) continue;
        const int g = global_index(stmt.var_decl().name());
        if (g < 0) continue;
        pb::Type declarado;
        const bool con_tipo = type_by_id(stmt.var_decl().type_id(), declarado);
        Reg valor = kNoReg;
        const bool celda = program_.globals[static_cast<std::size_t>(g)].celda;
        if (!stmt.var_decl().has_value()) {
            // una global arranca en cero, salvo un 'T?': null. Una en
            // celda necesita su celda aunque valga cero.
            if (con_tipo && declarado.kind() == pb::NULLABLE) {
                valor = const_int(-1, stmt.ln(), stmt.col());
            } else if (celda) {
                valor = new_reg();
                Inst cero;
                cero.op = program_.globals[static_cast<std::size_t>(g)].type == Type::F64
                    ? Op::ConstF : Op::ConstI;
                cero.dst = valor;
                emit(std::move(cero));
            } else {
                continue;
            }
        } else {
            if (!lower_expression(stmt.var_decl().value(), valor, false)) return false;
            if (con_tipo) box_scalar(declarado, stmt.var_decl().value(), valor);
            consume(valor);
        }
        if (celda) valor = cell_with(valor, stmt.ln(), stmt.col());
        Inst store;
        store.op = Op::StoreGlobal;
        store.slot = static_cast<std::uint32_t>(g);
        store.a = valor;
        store.line = stmt.ln();
        store.col = stmt.col();
        emit(std::move(store));
    }
    return true;   // NO se cierra aqui: faltan las demas unidades
}

void Lowering::close_init() {
    if (fn_.blocks.empty()) actual_ = new_block();
    if (fn_.blocks[actual_].term == Term::Unreachable) {
        fn_.blocks[actual_].term = Term::Return;
        fn_.blocks[actual_].has_value = false;
    }
}

BlockId Lowering::new_block() {
    fn_.blocks.emplace_back();
    // hereda el 'try' que este abierto: un bloque que nace protegido lo
    // esta desde su primera instruccion, y el de un 'try' anidado gana
    // porque 'protegido_' ya es el suyo.
    fn_.blocks.back().handler = protegido_;
    return static_cast<BlockId>(fn_.blocks.size() - 1);
}

void Lowering::emit(Inst inst) {
    if (closed()) return;
    if (!frescos_.empty() && can_throw(inst.op)) save_fresh();
    fn_.blocks[actual_].insts.push_back(std::move(inst));
}

bool Lowering::can_throw(Op op) {
    switch (op) {
        case Op::Call: case Op::CallHost:
        case Op::DivI: case Op::RemI:
        case Op::GetIndex: case Op::SetIndex:
        case Op::ShlI: case Op::ShrI:
            return true;
        default:
            return false;
    }
}

void Lowering::save_fresh() {
    for (const Reg r : frescos_) {
        if (fresco_slot_.count(r) != 0) continue;
        const auto origen = origen_fresco_.find(r);
        if (origen == origen_fresco_.end()) continue;
        const Origin donde = origen->second;
        const std::uint32_t slot = new_slot(Type::I64, "<fresco>");
        const std::uint32_t bandera = new_slot(Type::I64, "<vivo:<fresco>>");
        banderas_.emplace(slot, bandera);
        slot_propio_.insert(slot);
        // un temporal que el camino de una excepcion suelta nunca llego a
        // su dueño: se destruye POR SU TIPO (su '__free__' tambien)
        por_tipo_.insert(slot);
        // solo lo libera el 'catch' de un 'try' que YA estaba abierto
        // cuando nacio: uno abierto despues (dentro de una rama del
        // 'match' sobre el temporal) no es su dueño
        if (donde.en_try > 0 && donde.en_try <= en_try_.size()) {
            en_try_[donde.en_try - 1].push_back(slot);
        }
        fresco_slot_.emplace(r, slot);
        Reg uno = new_reg();
        std::vector<Inst> emit_store(3);
        emit_store[0].op = Op::StoreLocal;
        emit_store[0].slot = slot;
        emit_store[0].a = r;
        emit_store[0].synthetic = true;
        emit_store[1].op = Op::ConstI;
        emit_store[1].dst = uno;
        emit_store[1].imm = 1;
        emit_store[2].op = Op::StoreLocal;
        emit_store[2].slot = bandera;
        emit_store[2].a = uno;
        emit_store[2].synthetic = true;
        std::vector<Inst>& insts = fn_.blocks[donde.lower_block].insts;
        const std::size_t pos = std::min(donde.pos, insts.size());
        insts.insert(insts.begin() + static_cast<std::ptrdiff_t>(pos),
                     std::make_move_iterator(emit_store.begin()),
                     std::make_move_iterator(emit_store.end()));
        // los demas puntos de nacimiento del mismo bloque se corren
        for (auto& [otro, o] : origen_fresco_) {
            if (otro != r && o.lower_block == donde.lower_block && o.pos >= pos) o.pos += 3;
        }
    }
}

void Lowering::jump(BlockId destino) {
    if (closed()) return;
    Block& b = fn_.blocks[actual_];
    b.term = Term::Jump;
    b.target = destino;
}

void Lowering::branch(Reg cond, BlockId si, BlockId no) {
    if (closed()) return;
    Block& b = fn_.blocks[actual_];
    b.term = Term::Branch;
    b.cond = cond;
    b.target = si;
    b.otherwise = no;
}

}  // namespace suriax::mir::lowering
