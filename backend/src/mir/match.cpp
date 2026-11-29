// Lowering de 'match' (una cadena de comparaciones, no una tabla de saltos).
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_match(const pb::Stmt& s) {
    const pb::MatchStmt& nodo = s.match_stmt();
    // VM002 antes de bajar nada: 'case v' (binds) LIGA el contenido de un
    // 'T?', y una variante sobre un sujeto 'E?' tendria que saltarse el
    // null antes de leer la etiqueta. Ninguna de las dos se baja todavia.
    pb::Type tipo_sujeto;
    const bool opcional = concrete_type_of(nodo.subject(), tipo_sujeto) &&
                          tipo_sujeto.kind() == pb::NULLABLE;
    for (const pb::CaseArm& arm : nodo.cases()) {
        // una variante con payload ('E.A(x)', tambien pelada: 'A(x)') o
        // una variante unidad de un enum SUMA ('E.Nada')
        std::string lower_variant;
        const bool es_variante =
            opcional &&
            (arm.pattern().node_case() == pb::Expr::kCall ||
             sum_of_member(arm.pattern(), lower_variant) != nullptr);
        if (arm.binds() || es_variante) {
            fail(option_message(module_.source_file(),
                                 arm.binds() ? "desenvuelve un 'T?' con 'case v'"
                                             : "compara una variante con un sujeto 'E?'"),
                  arm.pattern().ln(), arm.pattern().col());
            return false;
        }
    }
    Reg sujeto = kNoReg;
    if (!lower_expression(nodo.subject(), sujeto, false)) return false;
    // el sujeto se DESREFERENCIA solo: un puntero a un objeto ya es el
    // objeto (su handle), pero uno a un escalar o a un enum sin payload
    // es una celda, y se compara lo que guarda (antes no coincidia nunca)
    bool flotante = is_float(nodo.subject());
    pb::Type apuntado;
    if (concrete_type_of(nodo.subject(), apuntado) && apuntado.kind() == pb::POINTER &&
        apuntado.has_inner() &&
        (is_scalar(apuntado.inner()) ||
         (apuntado.inner().kind() == pb::NOMINAL && is_simple_enum(apuntado.inner().name())))) {
        sujeto = read_cell(sujeto, s.ln(), s.col());
        flotante = apuntado.inner().kind() == pb::FLOAT;
    }
    const std::uint32_t slot = new_slot(flotante ? Type::F64 : Type::I64, "<sujeto>");
    Inst store;
    store.op = Op::StoreLocal;
    store.slot = slot;
    store.a = sujeto;
    store.line = s.ln();
    store.col = s.col();
    emit(std::move(store));

    const BlockId despues = new_block();
    for (const pb::CaseArm& arm : nodo.cases()) {
        // Un patron que DESESTRUCTURA no se evalua: sus argumentos son
        // nombres que se van a ligar, no valores que leer. Se compara la
        // etiqueta y el payload entra en slots de la rama.
        std::string item;
        const pb::EnumDecl* suma = nullptr;
        if (arm.pattern().node_case() == pb::Expr::kCall) {
            suma = sum_of_member(arm.pattern().call().callee(), item);
        } else {
            suma = sum_of_member(arm.pattern(), item);
        }

        Reg leido = new_reg();
        Inst load;
        load.op = Op::LoadLocal;
        load.dst = leido;
        load.slot = slot;
        load.line = s.ln();
        load.col = s.col();
        emit(std::move(load));

        Reg igual = kNoReg;
        if (suma != nullptr) {
            const int tag_of = variant_index(*suma, item);
            if (tag_of < 0) {
                fail("'" + suma->name() + "' no declara la variante '" +
                          item + "'", arm.pattern().ln(),
                      arm.pattern().col());
                return false;
            }
            Reg suya = new_reg();
            Inst get;
            get.op = Op::GetField;
            get.dst = suya;
            get.a = leido;
            get.imm = 0;
            get.line = s.ln();
            get.col = s.col();
            emit(std::move(get));
            Reg esperada = new_reg();
            Inst cte;
            cte.op = Op::ConstI;
            cte.dst = esperada;
            cte.imm = tag_of;
            cte.line = s.ln();
            cte.col = s.col();
            emit(std::move(cte));
            igual = new_reg();
            Inst cmp;
            cmp.op = Op::EqI;
            cmp.dst = igual;
            cmp.a = suya;
            cmp.b = esperada;
            cmp.line = s.ln();
            cmp.col = s.col();
            emit(std::move(cmp));
        } else {
            Reg patron = kNoReg;
            if (!lower_expression(arm.pattern(), patron, false)) return false;
            igual = new_reg();
            Inst cmp;
            cmp.op = is_float(nodo.subject()) ? Op::EqF : Op::EqI;
            cmp.dst = igual;
            cmp.a = leido;
            cmp.b = patron;
            cmp.line = s.ln();
            cmp.col = s.col();
            emit(std::move(cmp));
        }

        const BlockId cuerpo = new_block();
        const BlockId next_pending = new_block();
        branch(igual, cuerpo, next_pending);
        actual_ = cuerpo;
        // el payload se liga DENTRO de la rama: fuera de ella el nombre
        // no existe, igual que en el interprete
        std::vector<Restoration> tapados;
        if (suma != nullptr &&
            arm.pattern().node_case() == pb::Expr::kCall) {
            const pb::Call& patron = arm.pattern().call();
            // la variante del patron y la unidad que declara el enum: los
            // 'payload_type_ids' son indices del pool de ESA unidad
            const pb::EnumItem* variante_patron =
                sum_item(*suma, patron.callee());
            const pb::Module* dueno = module_with_enum(suma);
            for (int i = 0; i < patron.args_size(); ++i) {
                if (patron.args(i).node_case() !=
                    pb::Expr::kIdentifier) {
                    continue;
                }
                const std::string& nombre =
                    patron.args(i).identifier().name();
                // lo que el binding TAPA vuelve al salir de la rama (antes
                // un nombre de afuera quedaba apuntando al payload)
                Restoration r;
                r.nombre = nombre;
                const auto antes = nombres_.find(nombre);
                r.habia = antes != nombres_.end();
                if (r.habia) {
                    r.slot = antes->second;
                    r.tipo = tipos_.count(nombre) ? tipos_[nombre] : 0;
                }
                tapados.push_back(std::move(r));
                // el TIPO del payload: da el ancho del slot (un float no
                // cabe en uno entero) y deja escribirlo o leer sus campos
                const pb::Type* tipo_payload = nullptr;
                if (variante_patron != nullptr && dueno != nullptr &&
                    i < variante_patron->payload_type_ids_size()) {
                    const std::uint32_t pid = variante_patron->payload_type_ids(i);
                    if (pid < static_cast<std::uint32_t>(dueno->types_size())) {
                        tipo_payload = &dueno->types(static_cast<int>(pid));
                    }
                }
                Type shape = Type::I64;
                std::uint32_t id_local = 0;
                if (tipo_payload != nullptr) {
                    if (tipo_payload->kind() == pb::FLOAT) shape = Type::F64;
                    id_local = dueno == &module_
                        ? variante_patron->payload_type_ids(i)
                        : written_type_id(*tipo_payload);
                    escritos_[nombre] = tipo_payload;
                }
                const std::uint32_t destino = new_slot(shape, nombre);
                nombres_[nombre] = destino;
                if (id_local != 0) tipos_[nombre] = id_local;
                else tipos_.erase(nombre);
                Reg campo = new_reg();
                Inst get;
                get.op = Op::GetField;
                get.dst = campo;
                get.a = leido;
                get.imm = i + 1;
                get.line = s.ln();
                get.col = s.col();
                emit(std::move(get));
                Inst guarda;
                guarda.op = Op::StoreLocal;
                guarda.slot = destino;
                guarda.a = campo;
                guarda.line = s.ln();
                guarda.col = s.col();
                emit(std::move(guarda));
            }
        }
        if (!lower_statement(arm.body())) return false;
        // el payload ligado no existe fuera de su rama
        for (auto it = tapados.rbegin(); it != tapados.rend(); ++it) {
            escritos_.erase(it->nombre);
            if (it->habia) {
                nombres_[it->nombre] = it->slot;
                if (it->tipo != 0) tipos_[it->nombre] = it->tipo;
                else tipos_.erase(it->nombre);
            } else {
                nombres_.erase(it->nombre);
                tipos_.erase(it->nombre);
            }
        }
        jump(despues);
        actual_ = next_pending;
    }
    // Ningun caso encajo: se sale. No se inserta un 'default' — la
    // exhaustividad la comprueba la Semantica (SEM030), y ponerlo aqui
    // seria taparle el trabajo.
    jump(despues);
    actual_ = despues;
    return true;
}

}  // namespace suriax::mir::lowering
