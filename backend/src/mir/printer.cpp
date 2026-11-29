// La vista legible del MIR (write_mir) y los nombres de sus tipos, terminadores y operaciones.
#include "lowering.hpp"

namespace suriax::mir {
using namespace suriax::mir::lowering;

const char* to_string(Type type) {
    switch (type) {
        case Type::I64: return "i64";
        case Type::F64: return "f64";
        case Type::Void: return "void";
    }
    return "?";
}

const char* to_string(Term term) {
    switch (term) {
        case Term::Jump: return "jump";
        case Term::Branch: return "branch";
        case Term::Return: return "return";
        case Term::Throw: return "throw";
        case Term::Unreachable: return "unreachable";
    }
    return "?";
}

const char* to_string(Op op) {
    switch (op) {
        case Op::ConstI: return "const.i";
        case Op::ConstF: return "const.f";
        case Op::Move: return "move";
        case Op::LoadLocal: return "load";
        case Op::StoreLocal: return "store";
        case Op::AddI: return "add.i";
        case Op::SubI: return "sub.i";
        case Op::MulI: return "mul.i";
        case Op::DivI: return "div.i";
        case Op::RemI: return "rem.i";
        case Op::AddF: return "add.f";
        case Op::SubF: return "sub.f";
        case Op::MulF: return "mul.f";
        case Op::DivF: return "div.f";
        case Op::RemF: return "rem.f";
        case Op::EqI: return "eq.i";
        case Op::NeI: return "ne.i";
        case Op::LtI: return "lt.i";
        case Op::LeI: return "le.i";
        case Op::GtI: return "gt.i";
        case Op::GeI: return "ge.i";
        case Op::EqF: return "eq.f";
        case Op::NeF: return "ne.f";
        case Op::LtF: return "lt.f";
        case Op::LeF: return "le.f";
        case Op::GtF: return "gt.f";
        case Op::GeF: return "ge.f";
        case Op::NegI: return "neg.i";
        case Op::NegF: return "neg.f";
        case Op::Not: return "not";
        case Op::AndI: return "and.i";
        case Op::OrI: return "or.i";
        case Op::XorI: return "xor.i";
        case Op::ShlI: return "shl.i";
        case Op::ShrI: return "shr.i";
        case Op::NotI: return "not.i";
        case Op::ConstStr: return "const.s";
        case Op::LoadGlobal: return "load.g";
        case Op::StoreGlobal: return "store.g";
        case Op::IntToFloat: return "i2f";
        case Op::FloatToInt: return "f2i";
        case Op::NarrowI: return "narrow.i";
        case Op::NarrowF: return "narrow.f";
        case Op::Alloc: return "alloc";
        case Op::GetField: return "get";
        case Op::SetField: return "set";
        case Op::Copy: return "copy";
        case Op::Free: return "free";
        case Op::FreeLanzado: return "free.lanzado";
        case Op::Destruir: return "destruir";
        case Op::Fallar: return "fallar";
        case Op::CallHost: return "call.host";
        case Op::GetIndex: return "get.idx";
        case Op::SetIndex: return "set.idx";
        case Op::LenStr: return "len.str";
        case Op::ConcatStr: return "concat.str";
        case Op::EqStr: return "eq.str";
        case Op::NeStr: return "ne.str";
        case Op::Hash: return "hash";
        case Op::LtStr: return "lt.str";
        case Op::LeStr: return "le.str";
        case Op::GtStr: return "gt.str";
        case Op::GeStr: return "ge.str";
        case Op::EqCaja: return "eq.caja";
        case Op::Formatear: return "formatear";
        case Op::ToStr: return "to.str";
        case Op::IndexStr: return "index.str";
        case Op::MarkMoved: return "mark.moved";
        case Op::Borrow: return "borrow";
        case Op::Call: return "call";
    }
    return "?";
}

void write_mir(const Program& program, std::ostream& out) {
    out << "MIR — " << program.functions.size() << " funciones, entrada: "
        << (program.entry < 0
                ? std::string("(ninguna)")
                : program.functions[static_cast<std::size_t>(program.entry)].name)
        << "\n";

    if (!program.globals.empty()) {
        out << "\nglobales\n";
        for (std::size_t i = 0; i < program.globals.size(); ++i) {
            out << "  g" << i << " " << to_string(program.globals[i].type)
                << " " << program.globals[i].name << "\n";
        }
    }
    if (!program.strings.empty()) {
        out << "\ncadenas\n";
        for (std::size_t i = 0; i < program.strings.size(); ++i) {
            out << "  s" << i << " \"" << program.strings[i] << "\"\n";
        }
    }
    if (!program.hosts.empty()) {
        out << "\nhost   (lo aporta quien ejecuta)\n";
        for (std::size_t i = 0; i < program.hosts.size(); ++i) {
            out << "  h" << i << " " << program.hosts[i] << "\n";
        }
    }

    for (const Function& fn : program.functions) {
        out << "\nfn " << hir::Program::key(fn.unit, fn.name) << " -> "
            << to_string(fn.result);
        if (fn.prototype) out << "   (prototipo)";
        else if (fn.blocks.empty()) out << "   (sin bajar)";
        out << "\n";
        for (std::size_t i = 0; i < fn.slots.size(); ++i) {
            out << "  slot " << i << " " << to_string(fn.slots[i]);
            if (i < fn.slot_names.size() && !fn.slot_names[i].empty()) {
                out << "  " << fn.slot_names[i];
            }
            out << (i < fn.params ? "  (param)" : "") << "\n";
        }
        for (std::size_t b = 0; b < fn.blocks.size(); ++b) {
            const Block& lower_block = fn.blocks[b];
            out << "  bb" << b << ":\n";
            for (const Inst& inst : lower_block.insts) {
                out << "    ";
                if (inst.dst != kNoReg) out << "r" << inst.dst << " = ";
                out << to_string(inst.op);
                switch (inst.op) {
                    case Op::ConstI: out << " " << inst.imm; break;
                    case Op::ConstF: out << " " << inst.fimm; break;
                    case Op::LoadLocal:
                    case Op::Borrow:
                        out << " slot" << inst.slot;
                        break;
                    case Op::MarkMoved:
                        out << " slot" << inst.slot;
                        if (inst.libera) out << "  (free)";
                        if (inst.imm >= 0) out << "  (apaga slot" << inst.imm << ")";
                        break;
                    case Op::StoreLocal:
                        out << " slot" << inst.slot << ", r" << inst.a;
                        break;
                    case Op::ConstStr: out << " s" << inst.imm; break;
                    case Op::LoadGlobal: out << " g" << inst.slot; break;
                    case Op::StoreGlobal:
                        out << " g" << inst.slot << ", r" << inst.a;
                        break;
                    case Op::Alloc:
                        out << " " << inst.imm << " campos";
                        if (inst.layout >= 0) {
                            out << "  (" << program.layouts[
                                static_cast<std::size_t>(inst.layout)].nombre << ")";
                        }
                        break;
                    case Op::NarrowI:
                    case Op::NarrowF:
                        out << " r" << inst.a << ", " << inst.imm << " bits";
                        break;
                    case Op::GetField:
                        out << " r" << inst.a << "[" << inst.imm << "]";
                        break;
                    case Op::SetField:
                        out << " r" << inst.a << "[" << inst.imm << "], r"
                            << inst.b;
                        break;
                    case Op::CallHost:
                        out << " h" << inst.func << "(";
                        for (std::size_t k = 0; k < inst.args.size(); ++k) {
                            if (k > 0) out << ", ";
                            out << "r" << inst.args[k];
                        }
                        out << ")";
                        if (inst.layout >= 0) {
                            out << "  (celdas " << program.layouts[
                                static_cast<std::size_t>(inst.layout)].nombre << ")";
                        }
                        break;
                    case Op::Call:
                        out << " #" << inst.func << "(";
                        for (std::size_t k = 0; k < inst.args.size(); ++k) {
                            if (k > 0) out << ", ";
                            out << "r" << inst.args[k];
                        }
                        out << ")";
                        if (inst.destructor) out << "  (destructor)";
                        break;
                    default:
                        if (inst.a != kNoReg) out << " r" << inst.a;
                        if (inst.b != kNoReg) out << ", r" << inst.b;
                        break;
                }
                out << "\n";
            }
            out << "    " << to_string(lower_block.term);
            switch (lower_block.term) {
                case Term::Jump: out << " bb" << lower_block.target; break;
                case Term::Branch:
                    out << " r" << lower_block.cond << " ? bb" << lower_block.target
                        << " : bb" << lower_block.otherwise;
                    break;
                case Term::Return:
                    if (lower_block.has_value) out << " r" << lower_block.value;
                    break;
                case Term::Throw:
                    out << " r" << lower_block.value;
                    if (lower_block.tag >= 0 &&
                        lower_block.tag < static_cast<int>(program.tags.size())) {
                        out << " : " << program.tags[lower_block.tag];
                    } else {
                        out << " (relanza)";
                    }
                    break;
                case Term::Unreachable: break;
            }
            // la arista de excepcion, que es la que no se ve en el orden de
            // los bloques
            if (lower_block.handler >= 0) out << "   [lanza -> bb" << lower_block.handler << "]";
            out << "\n";
        }
    }

    out << "\n" << program.unsupported.size()
        << " construccion(es) sin bajar\n";
    for (const Unsupported& fail : program.unsupported) {
        out << "  " << fail.line << ":" << fail.col << "  " << fail.what
            << "\n";
    }
}

}  // namespace suriax::mir
