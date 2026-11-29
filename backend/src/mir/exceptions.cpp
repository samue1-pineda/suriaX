// Lowering de 'try'/'catch'/'finally' y de 'throw'.
#include "lowering.hpp"

namespace suriax::mir::lowering {

int Lowering::tag_of(const pb::Type& tipo) {
    std::string clave = hir::type_key(tipo);
    for (std::size_t i = 0; i < program_.tags.size(); ++i) {
        if (program_.tags[i] == clave) return static_cast<int>(i);
    }
    program_.tags.push_back(std::move(clave));
    program_.tags_objeto.push_back(formas_.is_owned(tipo) ? 1 : 0);
    program_.tags_texto.push_back(formas_.text_mode(tipo));
    return static_cast<int>(program_.tags.size() - 1);
}

void Lowering::declarations_in(const pb::Block& b, std::vector<const pb::VarDecl*>& out) {
    for (const pb::Stmt& s : b.statements()) {
        switch (s.node_case()) {
            case pb::Stmt::kVarDecl: out.push_back(&s.var_decl()); break;
            case pb::Stmt::kBlock: declarations_in(s.block(), out); break;
            case pb::Stmt::kIfStmt: {
                const pb::IfStmt* n = &s.if_stmt();
                while (n != nullptr) {
                    declarations_in(n->then_block(), out);
                    if (n->else_branch_case() == pb::IfStmt::kElseBlock) {
                        declarations_in(n->else_block(), out);
                    }
                    n = n->else_branch_case() == pb::IfStmt::kElseIf ? &n->else_if()
                                                                     : nullptr;
                }
                break;
            }
            case pb::Stmt::kWhileStmt: declarations_in(s.while_stmt().body(), out); break;
            case pb::Stmt::kTryStmt:
                declarations_in(s.try_stmt().try_block(), out);
                for (const pb::CatchClause& c : s.try_stmt().catches()) {
                    declarations_in(c.block(), out);
                }
                if (s.try_stmt().has_finally_block()) {
                    declarations_in(s.try_stmt().finally_block(), out);
                }
                break;
            case pb::Stmt::kMatchStmt:
                for (const pb::CaseArm& arm : s.match_stmt().cases()) {
                    if (arm.body().node_case() == pb::Stmt::kBlock) {
                        declarations_in(arm.body().block(), out);
                    }
                }
                break;
            default: break;
        }
    }
}

void Lowering::inject_slots(const pb::Block& b) {
    std::vector<const pb::VarDecl*> decls;
    declarations_in(b, decls);
    std::vector<Pending> nuevos;
    for (const pb::VarDecl* v : decls) {
        Type shape = Type::I64;
        mir_type_of(module_, v->type_id(), shape);
        const std::uint32_t slot = new_slot(shape, v->name());
        tipo_slot_[slot] = v->type_id();
        const bool is_owned =
            v->type_id() < static_cast<std::uint32_t>(module_.types_size()) &&
            formas_.is_owned(concrete(module_.types(static_cast<int>(v->type_id()))));
        if (is_owned) slot_propio_.insert(slot);
        if (is_owned || drops_por_nombre_.count(v->name()) != 0) {
            banderas_.emplace(slot, new_slot(Type::I64, "<vivo:" + v->name() + ">"));
        }
        nuevos.push_back(Pending{slot, v->type_id()});
    }
    for (std::size_t i = decls.size(); i > 0; --i) {
        pendientes_[decls[i - 1]->name()].push_front(nuevos[i - 1]);
    }
}

void Lowering::consume_slots(const pb::Block& b) {
    std::vector<const pb::VarDecl*> decls;
    declarations_in(b, decls);
    for (const pb::VarDecl* v : decls) {
        auto cola = pendientes_.find(v->name());
        if (cola != pendientes_.end() && !cola->second.empty()) cola->second.pop_front();
    }
}

bool Lowering::emit_finally(const Finalizer& r, bool en_vuelo) {
    if (closed()) return true;
    const int previo = protegido_;
    std::uint32_t valor_guardado = 0;
    std::uint32_t etiqueta_guardada = 0;
    if (en_vuelo) {
        valor_guardado = new_slot(Type::I64, "<en_vuelo>");
        etiqueta_guardada = new_slot(Type::I64, "<en_vuelo_etiqueta>");
        copy_slot(static_cast<std::uint32_t>(fn_.throw_slot), valor_guardado);
        copy_slot(static_cast<std::uint32_t>(fn_.tag_slot), etiqueta_guardada);
        const BlockId aborta = new_block();
        const BlockId sigue = actual_;
        actual_ = aborta;
        Inst fallar;
        fallar.op = Op::Fallar;
        fallar.imm = intern("RT022: el 'finally' lanzó mientras ya viajaba otra "
                             "excepción: un 'finally' no puede lanzar durante un "
                             "desenrollado. Si limpiar puede fallar, registra el "
                             "fallo y deja que el 'finally' termine");
        fallar.line = r.line;
        fallar.col = r.col;
        emit(std::move(fallar));
        current_block().term = Term::Return;   // nunca se llega: Fallar termina
        actual_ = sigue;
        protegido_ = static_cast<int>(aborta);
    } else {
        protegido_ = r.fuera;
    }
    // el finally en su propio bloque, con el manejador que le toca
    const BlockId entrada = new_block();
    jump(entrada);
    actual_ = entrada;
    inject_slots(*r.lower_block);
    const bool ok = lower_block(*r.lower_block);
    protegido_ = previo;
    if (!ok) return false;
    // lo que sigue vuelve al manejador de antes
    const BlockId despues = new_block();
    jump(despues);
    actual_ = despues;
    if (en_vuelo) {
        copy_slot(valor_guardado, static_cast<std::uint32_t>(fn_.throw_slot));
        copy_slot(etiqueta_guardada, static_cast<std::uint32_t>(fn_.tag_slot));
    }
    return true;
}

void Lowering::copy_slot(std::uint32_t desde, std::uint32_t hacia) {
    Reg r = new_reg();
    Inst leer;
    leer.op = Op::LoadLocal;
    leer.dst = r;
    leer.slot = desde;
    leer.synthetic = true;
    emit(std::move(leer));
    Inst guardar_v;
    guardar_v.op = Op::StoreLocal;
    guardar_v.slot = hacia;
    guardar_v.a = r;
    guardar_v.synthetic = true;
    emit(std::move(guardar_v));
}

bool Lowering::lower_throw(const pb::Stmt& s) {
    Reg valor = kNoReg;
    if (!lower_expression(s.throw_stmt().value(), valor, false)) return false;
    consume(valor);   // lo lanzado es del 'catch' que lo atrape
    // lanzar un local propio lo cede (el frontend inserta el 'move' solo
    // para lo que tiene destructor)
    if (is_owned_local(s.throw_stmt().value()) &&
        !lower_move(s.throw_stmt().value())) {
        return false;
    }
    if (closed()) return true;
    // 'catch (e) { ...; throw e; }': 'e' no tiene tipo al compilar, pero
    // el valor LLEGO con una etiqueta. Se relanza con esa (como 'raise'
    // en Python), no con la del tipo desconocido: si no, un 'catch (T x)'
    // de mas arriba no lo reconocia. Mismo arreglo que en el interprete.
    const pb::Expr& lanzado = s.throw_stmt().value();
    int etiqueta_fija = tag_of_id(type_id_of(lanzado));
    if (lanzado.node_case() == pb::Expr::kIdentifier) {
        const auto llego = etiqueta_de_binding_.find(lanzado.identifier().name());
        if (llego != etiqueta_de_binding_.end()) {
            Reg etiqueta_original = new_reg();
            Inst leer;
            leer.op = Op::LoadLocal;
            leer.dst = etiqueta_original;
            leer.slot = llego->second;
            leer.synthetic = true;
            emit(std::move(leer));
            Inst emit_store;
            emit_store.op = Op::StoreLocal;
            emit_store.slot = static_cast<std::uint32_t>(fn_.tag_slot);
            emit_store.a = etiqueta_original;
            emit_store.synthetic = true;
            emit(std::move(emit_store));
            etiqueta_fija = -1;   // -1 = la que esta en <etiqueta>
        }
    }
    Block& b = current_block();
    b.term = Term::Throw;
    b.value = valor;
    b.has_value = true;
    b.tag = etiqueta_fija;
    return true;
}

std::uint32_t Lowering::new_slot(Type tipo, const std::string& nombre) {
    fn_.slots.push_back(tipo);
    fn_.slot_names.push_back(nombre);
    return static_cast<std::uint32_t>(fn_.slots.size() - 1);
}

bool Lowering::lower_try(const pb::Stmt& s) {
    const pb::TryStmt& nodo = s.try_stmt();
    if (fn_.throw_slot < 0) {
        fn_.throw_slot =
            static_cast<int>(new_slot(Type::I64, "<lanzado>"));
        fn_.tag_slot =
            static_cast<int>(new_slot(Type::I64, "<etiqueta>"));
    }

    const BlockId pad = new_block();
    const BlockId fin = new_block();

    // el cuerpo protegido: TODO bloque que nazca aqui dentro manda sus
    // excepciones al pad
    const int previo = protegido_;
    protegido_ = static_cast<int>(pad);
    const BlockId inicio = new_block();
    jump(inicio);
    actual_ = inicio;
    en_try_.emplace_back();
    const bool con_finally = nodo.has_finally_block();
    Finalizer region{con_finally ? &nodo.finally_block() : nullptr,
                       ambitos_.size(), previo, s.ln(), s.col()};
    if (con_finally && nodo.finally_block().statements_size() > 0) {
        region.line = nodo.finally_block().statements(0).ln();
        region.col = nodo.finally_block().statements(0).col();
    }
    if (con_finally) finales_.push_back(region);
    const bool ok = lower_block(nodo.try_block());
    if (con_finally) finales_.pop_back();
    std::vector<std::uint32_t> declarados = std::move(en_try_.back());
    en_try_.pop_back();
    // lo declarado en este try tambien esta dentro del de afuera
    if (!en_try_.empty()) {
        en_try_.back().insert(en_try_.back().end(), declarados.begin(),
                              declarados.end());
    }
    protegido_ = previo;
    if (!ok) return false;
    // la salida normal del try pasa por el 'finally'
    if (con_finally && !emit_finally(region, false)) return false;
    jump(fin);
    // Con 'finally', lo que sale de un 'catch' por una excepcion —y lo que
    // ninguna rama atrapa— pasa por 'pad_catch': destruye lo del catch,
    // corre el 'finally' y relanza hacia afuera.
    const BlockId pad_catch = con_finally ? new_block() : 0;

    // el pad. Primero el DESENROLLADO del bloque protegido: lo que se
    // declaro dentro y sigue vivo se destruye antes de que corra el
    // 'catch', como en el interprete. Despues decide QUE rama atrapa,
    // comparando etiquetas.
    actual_ = pad;
    for (auto it = declarados.rbegin(); it != declarados.rend(); ++it) {
        if (banderas_.count(*it) != 0 && !destroy_slot(*it)) return false;
    }
    Reg etiqueta_viva = new_reg();
    Inst carga;
    carga.op = Op::LoadLocal;
    carga.dst = etiqueta_viva;
    carga.slot = static_cast<std::uint32_t>(fn_.tag_slot);
    emit(std::move(carga));

    if (con_finally) {
        protegido_ = static_cast<int>(pad_catch);
        en_try_.emplace_back();
    }
    for (const pb::CatchClause& rama : nodo.catches()) {
        const BlockId cuerpo = new_block();
        BlockId next_pending = cuerpo;
        if (rama.has_type()) {
            next_pending = new_block();
            Reg esperada = new_reg();
            Inst cte;
            cte.op = Op::ConstI;
            cte.dst = esperada;
            cte.imm = tag_of(rama.type());
            emit(std::move(cte));
            Reg igual = new_reg();
            Inst cmp;
            cmp.op = Op::EqI;
            cmp.dst = igual;
            cmp.a = etiqueta_viva;
            cmp.b = esperada;
            emit(std::move(cmp));
            branch(igual, cuerpo, next_pending);
        } else {
            jump(cuerpo);
        }

        actual_ = cuerpo;
        // El binding vive SOLO en el ambito de su rama: si tapa un
        // nombre de fuera, ese nombre vuelve al salir. Sin restaurarlo,
        // un 'catch (x)' se llevaba por delante la 'x' del resto de la
        // funcion.
        const bool tapaba = nombres_.count(rama.name()) != 0;
        const std::uint32_t previo_slot =
            tapaba ? nombres_[rama.name()] : 0;
        const auto tipo_previo = tipos_.find(rama.name());
        const bool tenia_tipo = tipo_previo != tipos_.end();
        const std::uint32_t tipo_anterior = tenia_tipo ? tipo_previo->second : 0;
        // El binding de una rama con tipo ES de ese tipo: anotarlo es lo
        // que deja escribirlo en un f-string ('{e}') o leer sus campos.
        // Sin tipo ('catch (e)') queda desconocido, como en la Semantica.
        const std::uint32_t tipo_rama =
            rama.has_type() ? written_type_id(rama.type()) : 0;
        Type shape = Type::I64;
        if (tipo_rama != 0) mir_type_of(module_, tipo_rama, shape);
        const std::uint32_t slot = new_slot(shape, rama.name());
        nombres_[rama.name()] = slot;
        if (tipo_rama != 0) tipos_[rama.name()] = tipo_rama;
        else tipos_.erase(rama.name());
        // el tipo ESCRITO de la rama, por si no esta en el pool de la
        // unidad (un 'catch (cu.Error e)' que nada mas de la unidad usa)
        const auto escrito_previo = escritos_.find(rama.name());
        const pb::Type* escrito_anterior =
            escrito_previo != escritos_.end() ? escrito_previo->second : nullptr;
        if (rama.has_type()) escritos_[rama.name()] = &rama.type();
        else escritos_.erase(rama.name());
        Reg atrapado = new_reg();
        Inst leer;
        leer.op = Op::LoadLocal;
        leer.dst = atrapado;
        leer.slot = static_cast<std::uint32_t>(fn_.throw_slot);
        emit(std::move(leer));
        Inst guardar_val;
        guardar_val.op = Op::StoreLocal;
        guardar_val.slot = slot;
        guardar_val.a = atrapado;
        emit(std::move(guardar_val));
        const auto etiqueta_previa = etiqueta_de_binding_.find(rama.name());
        const bool tenia_etiqueta = etiqueta_previa != etiqueta_de_binding_.end();
        const std::uint32_t etiqueta_anterior =
            tenia_etiqueta ? etiqueta_previa->second : 0;
        if (!rama.has_type()) {
            const std::uint32_t guarda = new_slot(Type::I64,
                                                    "<etiqueta:" + rama.name() + ">");
            Reg viva = new_reg();
            Inst leer_et;
            leer_et.op = Op::LoadLocal;
            leer_et.dst = viva;
            leer_et.slot = static_cast<std::uint32_t>(fn_.tag_slot);
            leer_et.synthetic = true;
            emit(std::move(leer_et));
            Inst guardar_et;
            guardar_et.op = Op::StoreLocal;
            guardar_et.slot = guarda;
            guardar_et.a = viva;
            guardar_et.synthetic = true;
            emit(std::move(guardar_et));
            etiqueta_de_binding_[rama.name()] = guarda;
        } else {
            etiqueta_de_binding_.erase(rama.name());
        }
        // El 'catch' es DUEÑO de lo que atrapa y lo destruye al cerrar su
        // bloque (el frontend anota ese drop). Su slot nace aqui, asi que
        // su bandera tambien: sin ella el valor lanzado no se destruia.
        // Lo atrapado es del 'catch'. Con tipo, si es un objeto propio;
        // sin tipo, quiza (lo decide la etiqueta al ejecutar).
        const bool sin_tipo = !rama.has_type();
        const bool is_owned = sin_tipo || formas_.is_owned(concrete(rama.type()));
        if (is_owned) {
            slot_propio_.insert(slot);
            if (sin_tipo) etiqueta_de_slot_[slot] = etiqueta_de_binding_.at(rama.name());
            propios_al_entrar_.push_back(slot);
        }
        if ((drops_por_nombre_.count(rama.name()) != 0 || is_owned) &&
            banderas_.count(slot) == 0) {
            const std::uint32_t bandera = new_slot(Type::I64,
                                                     "<vivo:" + rama.name() + ">");
            banderas_.emplace(slot, bandera);
            set_flag(bandera);
        }
        if (con_finally) {
            en_try_.back().push_back(slot);
            finales_.push_back(region);
        }
        const bool bien = lower_block(rama.block());
        if (con_finally) finales_.pop_back();
        if (!bien) return false;
        if (tapaba) nombres_[rama.name()] = previo_slot;
        else nombres_.erase(rama.name());
        if (tenia_tipo) tipos_[rama.name()] = tipo_anterior;
        else tipos_.erase(rama.name());
        if (escrito_anterior != nullptr) escritos_[rama.name()] = escrito_anterior;
        else escritos_.erase(rama.name());
        if (tenia_etiqueta) etiqueta_de_binding_[rama.name()] = etiqueta_anterior;
        else etiqueta_de_binding_.erase(rama.name());
        // la salida normal del catch tambien pasa por el 'finally'
        if (con_finally && !emit_finally(region, false)) return false;
        jump(fin);
        actual_ = next_pending;
    }

    if (con_finally) {
        // ninguna rama lo atrapo: el 'finally' corre y la excepcion sigue
        jump(pad_catch);
        protegido_ = previo;
        std::vector<std::uint32_t> del_catch = std::move(en_try_.back());
        en_try_.pop_back();
        if (!en_try_.empty()) {
            en_try_.back().insert(en_try_.back().end(), del_catch.begin(),
                                  del_catch.end());
        }
        actual_ = pad_catch;
        for (auto it = del_catch.rbegin(); it != del_catch.rend(); ++it) {
            if (banderas_.count(*it) != 0 && !destroy_slot(*it)) return false;
        }
        if (!emit_finally(region, true)) return false;
        if (!closed()) {
            Reg valor = new_reg();
            Inst leer;
            leer.op = Op::LoadLocal;
            leer.dst = valor;
            leer.slot = static_cast<std::uint32_t>(fn_.throw_slot);
            emit(std::move(leer));
            Block& b = current_block();
            b.term = Term::Throw;
            b.value = valor;
            b.has_value = true;
            b.tag = -1;   // se relanza con la etiqueta que ya traia
        }
        // sus declaraciones originales ya no se usan: cada copia tuvo las suyas
        consume_slots(nodo.finally_block());
        actual_ = fin;
        return true;
    }

    // ninguna rama sabe manejarlo: sigue propagandose. Es lo que hace util
    // filtrar por tipo — un 'catch' que no entiende el fallo no se lo
    // queda.
    if (!closed()) {
        Reg valor = new_reg();
        Inst leer;
        leer.op = Op::LoadLocal;
        leer.dst = valor;
        leer.slot = static_cast<std::uint32_t>(fn_.throw_slot);
        emit(std::move(leer));
        Block& b = current_block();
        b.term = Term::Throw;
        b.value = valor;
        b.has_value = true;
        b.tag = -1;   // se relanza con la etiqueta que ya traia
    }

    actual_ = fin;
    return true;
}

}  // namespace suriax::mir::lowering
