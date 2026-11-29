// Los bloques de 'mem': copia celda a celda.
#include "machine.hpp"

namespace suriax::mir::vm {

RunStatus Machine::copy_blocks(const Inst& inst, Frame& frame) {
    const std::int64_t destino = frame.regs[inst.args[0]].i;
    const std::int64_t origen = frame.regs[inst.args[1]].i;
    const std::int64_t n = frame.regs[inst.args[2]].i;
    if (object(destino) == nullptr) return not_an_object(inst, destino, "'__copy__' hacia");
    if (object(origen) == nullptr) return not_an_object(inst, origen, "'__copy__' desde");
    const std::size_t largo_origen = object(origen)->cells();
    const std::size_t largo_destino = object(destino)->cells();
    if (n < 0 || static_cast<std::size_t>(n) > largo_origen ||
        static_cast<std::size_t>(n) > largo_destino) {
        return raise_exception("IndiceFueraDeRango", "EXC002",
                         "__copy__ de " + std::to_string(n) +
                             " elementos excede el tamaño de origen (" +
                             std::to_string(largo_origen) + ") o destino (" +
                             std::to_string(largo_destino) + ")",
                         inst.line, inst.col);
    }
    if (object(origen)->de_bytes && object(destino)->de_bytes) {
        std::copy_n(object(origen)->octetos.begin(), static_cast<std::size_t>(n), object(destino)->octetos.begin());
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
        return RunStatus{};
    }
    const bool objetos = object(origen)->elem_layout >= 0;
    for (std::size_t i = 0; i < static_cast<std::size_t>(n); ++i) {
        // 'object()' se vuelve a pedir en cada vuelta: copiar un objeto
        // puede hacer crecer el monton y mover los que ya estaban
        Value v = object(origen)->campos[i];
        if (objetos) {
            release(object(destino)->campos[i].i);
            if (object(v.i) != nullptr) v.i = copy_object(v.i);
        }
        object(destino)->campos[i] = v;
    }
    if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
    return RunStatus{};
}

}  // namespace suriax::mir::vm
