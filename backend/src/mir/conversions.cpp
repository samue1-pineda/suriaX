// Las conversiones ('cast'), por tabla y por el hook '__cast__'.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_conversion(const pb::Expr& e, Reg& dst) {
    const pb::CastExpr& nodo = e.cast_expr();
    Type destino = Type::I64;
    if (nodo.has_type() && nodo.type().kind() == pb::STR) {
        // 'cast<str>(x)': la misma escritura que un f-string ('{x}'),
        // con la misma instruccion. Una cadena ya es una cadena.
        Reg valor = kNoReg;
        if (!lower_expression(nodo.value(), valor, false)) return false;
        const int modo = as_text_of(nodo.value());
        if (modo < 0) {
            fail("un 'cast<str>' desde ese tipo no baja al MIR todavia",
                  e.ln(), e.col());
            return false;
        }
        if (modo == 4) {
            dst = valor;
            return true;
        }
        dst = new_reg();
        Inst texto;
        texto.op = Op::ToStr;
        texto.dst = dst;
        texto.a = valor;
        texto.imm = modo;
        texto.line = e.ln();
        texto.col = e.col();
        emit(std::move(texto));
        return true;
    }
    // Con un tipo NOMINAL de algun lado, manda la TABLA de conversiones
    // de la imagen: el par (origen estatico, destino), igual que en el
    // interprete. Antes el MIR dejaba pasar el valor intacto y
    // 'cast<dt.int8>(300)' daba 300 en vez de 44, sin avisar.
    if (nodo.has_type()) {
        const std::uint32_t origen = type_id_of(nodo.value());
        // un enum SIN payload ya es un entero: 'cast<int>(e)' no pasa
        // por ninguna tabla
        const bool origen_nominal =
            origen < static_cast<std::uint32_t>(module_.types_size()) &&
            module_.types(static_cast<int>(origen)).kind() == pb::NOMINAL &&
            !is_simple_enum(module_.types(static_cast<int>(origen)).name());
        if (nodo.type().kind() == pb::NOMINAL || origen_nominal) {
            return table_conversion(e, dst);
        }
    }
    if (nodo.has_type()) {
        switch (nodo.type().kind()) {
            case pb::FLOAT: destino = Type::F64; break;
            case pb::INT: case pb::CHAR: case pb::BOOL: case pb::BYTE:
                destino = Type::I64; break;
            default:
                fail("un 'cast' hacia ese tipo no baja al MIR todavia",
                      e.ln(), e.col());
                return false;
        }
    }
    Reg valor = kNoReg;
    if (!lower_expression(nodo.value(), valor, false)) return false;
    const bool origen_flotante = is_float(nodo.value());
    if (nodo.has_type() && nodo.type().kind() == pb::BYTE) {
        // hacia 'byte': los 8 bits de abajo (modulo 256), como el
        // interprete. De un 'byte' ya estan en rango y no cuesta nada.
        pb::Type origen;
        if (concrete_type_of(nodo.value(), origen) && origen.kind() == pb::BYTE) {
            dst = valor;
            return true;
        }
        dst = mask_byte(valor, e);
        return true;
    }
    if ((destino == Type::F64) == origen_flotante) {
        dst = valor;   // mismo ancho: no hay nada que convertir
        return true;
    }
    dst = new_reg();
    Inst inst;
    inst.op = destino == Type::F64 ? Op::IntToFloat : Op::FloatToInt;
    inst.dst = dst;
    inst.a = valor;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    return true;
}

bool Lowering::table_conversion(const pb::Expr& e, Reg& dst) {
    const pb::CastExpr& nodo = e.cast_expr();
    const pb::Type& hacia = nodo.type();
    if (hacia.kind() == pb::NOMINAL && is_simple_enum(hacia.name())) {
        return lower_expression(nodo.value(), dst, false);
    }
    const std::uint32_t origen = type_id_of(nodo.value());
    if (origen >= static_cast<std::uint32_t>(module_.types_size())) {
        fail("el origen de este 'cast' no tiene tipo en el HIR", e.ln(), e.col());
        return false;
    }
    const std::string desde = hir::type_key(module_.types(static_cast<int>(origen)));
    const pb::Symbol* simbolo = image_.cast(desde, hir::type_key(hacia));
    if (simbolo == nullptr) {
        fail("no hay un '__cast__' registrado de " + notation(origen) +
              " a '" + hir::format_type(hacia) + "'", e.ln(), e.col());
        return false;
    }
    const int funcion = cast_function(*simbolo);
    if (funcion < 0) {
        fail("el '__cast__' de este 'cast' (" + simbolo->name() + " @" +
              std::to_string(simbolo->ln()) + ") no esta entre las "
              "funciones de la imagen", e.ln(), e.col());
        return false;
    }
    Reg valor = kNoReg;
    if (!lower_expression(nodo.value(), valor, false)) return false;
    if (!resolved_.functions[static_cast<std::size_t>(funcion)].prototype) {
        dst = new_reg();
        Inst llamar;
        llamar.op = Op::Call;
        llamar.dst = dst;
        llamar.func = static_cast<std::uint32_t>(funcion);
        llamar.args.push_back(valor);
        llamar.line = e.ln();
        llamar.col = e.col();
        emit(std::move(llamar));
        return true;
    }
    if (hacia.kind() != pb::NOMINAL) {
        dst = valor;   // vuelta al primitivo: el valor ya cabe
        return true;
    }
    // el nombre SIMPLE: el host aporta "un entero de 8 bits", no "el
    // int8 de tal libreria" (misma regla que 'intrinsics.lookup_cast')
    const std::string& completo = hacia.name();
    const std::size_t punto = completo.rfind('.');
    const std::string simple =
        punto == std::string::npos ? completo : completo.substr(punto + 1);
    Op op = Op::NarrowI;
    std::int64_t bits = 0;
    if (simple == "int8") bits = 8;
    else if (simple == "int16") bits = 16;
    else if (simple == "int32") bits = 32;
    else if (simple == "float16") { op = Op::NarrowF; bits = 16; }
    else if (simple == "float32") { op = Op::NarrowF; bits = 32; }
    else if (simple == "float64") {
        dst = valor;   // ya es un binary64
        return true;
    } else {
        fail("el host no trae la conversion nativa a '" + completo + "'",
              e.ln(), e.col());
        return false;
    }
    dst = new_reg();
    Inst angosta;
    angosta.op = op;
    angosta.dst = dst;
    angosta.a = valor;
    angosta.imm = bits;
    angosta.line = e.ln();
    angosta.col = e.col();
    emit(std::move(angosta));
    return true;
}

bool Lowering::is_simple_enum(const std::string& nombre) const {
    const auto& tipos = module_.symbols().types();
    if (!tipos.contains(nombre)) return false;
    if (tipos.at(nombre).kind() != pb::ENUM) return false;
    for (const pb::Decl& d : module_.items()) {
        if (d.node_case() != pb::Decl::kEnumDecl) continue;
        if (d.enum_decl().name() != nombre) continue;
        for (const pb::EnumItem& it : d.enum_decl().items()) {
            if (it.payload_type_ids_size() > 0) return false;
        }
        return true;
    }
    return true;
}

int Lowering::cast_function(const pb::Symbol& simbolo) const {
    if (simbolo.param_types_size() == 0) return -1;
    const std::string desde = hir::type_key(simbolo.param_types(0));
    const std::string hacia = hir::type_key(simbolo.type());
    for (std::size_t i = 0; i < resolved_.functions.size(); ++i) {
        const hir::Function& f = resolved_.functions[i];
        if (f.name != simbolo.name() || f.decl == nullptr) continue;
        if (f.decl->params_size() == 0) continue;
        const hir::Unit* suya = unit_of(f.unit);
        if (suya == nullptr) continue;
        const pb::Module& m = suya->module();
        const std::uint32_t p0 = f.decl->params(0).type_id();
        const std::uint32_t r = f.decl->return_type_id();
        if (p0 >= static_cast<std::uint32_t>(m.types_size()) ||
            r >= static_cast<std::uint32_t>(m.types_size())) {
            continue;
        }
        if (hir::type_key(m.types(static_cast<int>(p0))) == desde &&
            hir::type_key(m.types(static_cast<int>(r))) == hacia) {
            return static_cast<int>(i);
        }
    }
    return -1;
}

}  // namespace suriax::mir::lowering
