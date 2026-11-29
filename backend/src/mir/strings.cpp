// El texto de un valor, los formatos y las cadenas interpoladas.
#include "lowering.hpp"

namespace suriax::mir::lowering {

std::int64_t Lowering::format_index(int modo, bool repr, const std::string& spec) {
    Formato f;
    f.modo = modo;
    f.repr = repr;
    std::size_t i = 0;
    if (i < spec.size() && spec[i] == '0') { f.cero = true; ++i; }
    while (i < spec.size() && spec[i] >= '0' && spec[i] <= '9') {
        f.ancho = f.ancho * 10 + (spec[i] - '0');
        ++i;
    }
    if (i < spec.size() && spec[i] == '.') {
        ++i;
        f.precision = 0;
        while (i < spec.size() && spec[i] >= '0' && spec[i] <= '9') {
            f.precision = f.precision * 10 + (spec[i] - '0');
            ++i;
        }
    }
    if (i < spec.size()) f.clase = spec[i];
    std::vector<Formato>& todos = program_.formatos;
    for (std::size_t k = 0; k < todos.size(); ++k) {
        const Formato& o = todos[k];
        if (o.modo == f.modo && o.repr == f.repr && o.cero == f.cero &&
            o.ancho == f.ancho && o.precision == f.precision && o.clase == f.clase) {
            return static_cast<std::int64_t>(k);
        }
    }
    todos.push_back(f);
    return static_cast<std::int64_t>(todos.size() - 1);
}

bool Lowering::lower_interpolated(const pb::Expr& e, Reg& dst) {
    bool primero = true;
    for (const pb::InterpolatedString::Part& parte : e.interp().parts()) {
        Reg trozo = kNoReg;
        if (parte.part_case() ==
            pb::InterpolatedString::Part::kText) {
            trozo = new_reg();
            Inst cte;
            cte.op = Op::ConstStr;
            cte.dst = trozo;
            cte.imm = intern(parte.text());
            cte.line = e.ln();
            cte.col = e.col();
            emit(std::move(cte));
        } else {
            Reg valor = kNoReg;
            if (!lower_expression(parte.expr(), valor, false)) return false;
            const int modo = as_text_of(parte.expr());
            if (modo < 0) {
                fail("el MIR no sabe escribir este valor dentro de un "
                      "f-string", parte.expr().ln(), parte.expr().col());
                return false;
            }
            if (parte.repr() || !parte.spec().empty()) {
                trozo = new_reg();
                Inst texto;
                texto.op = Op::Formatear;
                texto.dst = trozo;
                texto.a = valor;
                texto.imm = format_index(modo, parte.repr(), parte.spec());
                texto.line = e.ln();
                texto.col = e.col();
                emit(std::move(texto));
            } else if (modo == 4) {
                trozo = valor;
            } else {
                trozo = new_reg();
                Inst texto;
                texto.op = Op::ToStr;
                texto.dst = trozo;
                texto.a = valor;
                texto.imm = modo;
                texto.line = e.ln();
                texto.col = e.col();
                emit(std::move(texto));
            }
        }
        if (primero) {
            dst = trozo;
            primero = false;
            continue;
        }
        Reg unido = new_reg();
        Inst pega;
        pega.op = Op::ConcatStr;
        pega.dst = unido;
        pega.a = dst;
        pega.b = trozo;
        pega.line = e.ln();
        pega.col = e.col();
        emit(std::move(pega));
        dst = unido;
    }
    if (primero) {   // f"" — una cadena vacia sigue siendo una cadena
        dst = new_reg();
        Inst cte;
        cte.op = Op::ConstStr;
        cte.dst = dst;
        cte.imm = intern("");
        emit(std::move(cte));
    }
    return true;
}

}  // namespace suriax::mir::lowering
