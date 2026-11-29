// El MONTON: objetos con generacion, huecos reutilizables, destruccion, movimiento, copia y sus estadisticas.
#include "machine.hpp"

namespace suriax::mir::vm {

void Machine::add_bytes(std::uint64_t n) {
    memoria_.bytes += n;
    memoria_.bytes_maximo = std::max(memoria_.bytes_maximo, memoria_.bytes);
    if (limite_bytes_ != 0 && memoria_.bytes > limite_bytes_) excedida_ = true;
}

std::int64_t Machine::new_object(std::size_t campos, std::int32_t layout) {
    std::uint32_t i = 0;
    if (!huecos_.empty()) {
        i = huecos_.back();
        huecos_.pop_back();
    } else {
        i = static_cast<std::uint32_t>(monton_.size());
        monton_.emplace_back();
    }
    HeapObject& obj = monton_[i];
    obj.campos.assign(campos, Value{0});
    add_bytes(campos * sizeof(Value));
    obj.layout = layout;
    obj.elem_layout = -1;
    obj.block = false;
    obj.de_bytes = false;
    obj.vivo = true;
    ++memoria_.creados;
    ++memoria_.vivos;
    memoria_.maximo = std::max(memoria_.maximo, memoria_.vivos);
    return static_cast<std::int64_t>(
        (static_cast<std::uint64_t>(obj.generacion) << 32) | i);
}

const std::vector<std::uint32_t>* Machine::of_shape(
    const HeapObject& obj,
    std::vector<std::vector<std::uint32_t>> Layout::*lista) const {
    if (obj.layout < 0 ||
        static_cast<std::size_t>(obj.layout) >= program_.layouts.size()) {
        return nullptr;
    }
    const Layout& shape = program_.layouts[static_cast<std::size_t>(obj.layout)];
    const auto& listas = shape.*lista;
    if (!shape.suma) return listas.empty() ? nullptr : &listas[0];
    if (obj.campos.empty()) return nullptr;
    const auto tag_of = static_cast<std::size_t>(obj.campos[0].i);
    return tag_of < listas.size() ? &listas[tag_of] : nullptr;
}

bool Machine::owned_block(const HeapObject& obj, std::uint32_t c) {
    const auto* lista = of_shape(obj, &Layout::bloques);
    if (lista == nullptr || c >= obj.campos.size()) return false;
    if (std::find(lista->begin(), lista->end(), c) == lista->end()) return false;
    const HeapObject* b = object(obj.campos[c].i);
    return b != nullptr && b->block;
}

RunStatus Machine::destroy(std::int64_t raiz, const Inst& inst) {
    std::vector<std::int64_t> pendientes{raiz};
    std::vector<std::uint32_t> campos;
    while (!pendientes.empty()) {
        const std::int64_t h = pendientes.back();
        pendientes.pop_back();
        // se vuelve a pedir en cada vuelta: un '__free__' crea objetos y
        // puede mover el monton
        const HeapObject* obj = object(h);
        if (obj == nullptr) continue;
        if (obj->block) {
            if (obj->elem_layout < 0) continue;   // celdas escalares
            // apiladas en orden: la ULTIMA sale primero
            for (const Value& celda : obj->campos) pendientes.push_back(celda.i);
            continue;
        }
        if (obj->layout >= 0 &&
            static_cast<std::size_t>(obj->layout) < program_.layouts.size()) {
            const std::int32_t hook =
                program_.layouts[static_cast<std::size_t>(obj->layout)].destructor;
            if (hook >= 0) {
                RunStatus estado = call_destructor(hook, h, inst);
                if (!estado.ok) return estado;
                continue;
            }
        }
        campos.clear();
        if (const auto* propios = owned_of(*obj)) {
            campos.insert(campos.end(), propios->begin(), propios->end());
        }
        if (const auto* bloques = of_shape(*obj, &Layout::bloques)) {
            for (std::uint32_t c : *bloques) {
                if (owned_block(*obj, c)) campos.push_back(c);
            }
        }
        std::sort(campos.begin(), campos.end());
        for (std::uint32_t c : campos) {
            if (c < obj->campos.size()) pendientes.push_back(obj->campos[c].i);
        }
    }
    release(raiz);
    return RunStatus{};
}

RunStatus Machine::call_destructor(std::int32_t func, std::int64_t valor, const Inst& inst) {
    Value salida{0};
    Value v{};
    v.i = valor;
    RunStatus status = call(static_cast<std::size_t>(func), {v}, salida);
    if (status.thrown) {
        const Function& destructor = program_.functions[static_cast<std::size_t>(func)];
        return RunStatus::failure(
            "RT021: el " + destructor.name +
                (destructor.unit.empty() ? std::string()
                                         : " de '" + destructor.unit + "'") +
                " lanzo: un destructor nunca puede lanzar. Si liberar puede "
                "fallar, registra el fallo y deja que el __free__ termine "
                "normalmente",
            inst.line, inst.col);
    }
    if (!status.ok && status.line == 0) {
        status.line = inst.line;
        status.col = inst.col;
    }
    return status;
}

RunStatus Machine::move_blocks(const Inst& inst, Frame& frame) {
    const std::int64_t destino = frame.regs[inst.args[0]].i;
    const std::int64_t origen = frame.regs[inst.args[1]].i;
    const std::int64_t n = frame.regs[inst.args[2]].i;
    if (object(destino) == nullptr) return not_an_object(inst, destino, "'__move__' hacia");
    if (object(origen) == nullptr) return not_an_object(inst, origen, "'__move__' desde");
    const std::size_t largo_origen = object(origen)->cells();
    const std::size_t largo_destino = object(destino)->cells();
    if (n < 0 || static_cast<std::size_t>(n) > largo_origen ||
        static_cast<std::size_t>(n) > largo_destino) {
        return raise_exception("IndiceFueraDeRango", "EXC002",
                         "__move__ de " + std::to_string(n) +
                             " elementos excede el tamaño de origen (" +
                             std::to_string(largo_origen) + ") o destino (" +
                             std::to_string(largo_destino) + ")",
                         inst.line, inst.col);
    }
    if (object(origen)->de_bytes && object(destino)->de_bytes) {
        HeapObject* o = object(origen);
        std::copy_n(o->octetos.begin(), static_cast<std::size_t>(n), object(destino)->octetos.begin());
        std::fill_n(o->octetos.begin(), static_cast<std::size_t>(n), std::uint8_t{0});
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
        return RunStatus{};
    }
    const bool objetos = object(origen)->elem_layout >= 0;
    for (std::size_t i = 0; i < static_cast<std::size_t>(n); ++i) {
        if (objetos) release(object(destino)->campos[i].i);
        object(destino)->campos[i] = object(origen)->campos[i];
        object(origen)->campos[i].i = 0;
    }
    if (inst.dst != kNoReg) frame.regs[inst.dst].i = 0;
    return RunStatus{};
}

void Machine::release(std::int64_t handle) {
    std::vector<std::int64_t> pendientes{handle};
    while (!pendientes.empty()) {
        const std::int64_t h = pendientes.back();
        pendientes.pop_back();
        HeapObject* obj = object(h);
        if (obj == nullptr) continue;
        if (obj->block && obj->elem_layout >= 0) {
            for (const Value& celda : obj->campos) pendientes.push_back(celda.i);
        } else if (!obj->block) {
            if (const auto* propios = owned_of(*obj)) {
                for (std::uint32_t c : *propios) {
                    if (c < obj->campos.size()) pendientes.push_back(obj->campos[c].i);
                }
            }
            // el almacenamiento de un contenedor muere con el
            if (const auto* bloques = of_shape(*obj, &Layout::bloques)) {
                for (std::uint32_t c : *bloques) {
                    if (owned_block(*obj, c)) pendientes.push_back(obj->campos[c].i);
                }
            }
        }
        obj->vivo = false;
        sub_bytes(obj->campos.size() * sizeof(Value) + obj->octetos.size());
        ++obj->generacion;
        if (obj->generacion == 0x80000000u) obj->generacion = 1;  // 31 bits
        std::vector<Value>().swap(obj->campos);   // devuelve la memoria
        std::vector<std::uint8_t>().swap(obj->octetos);
        huecos_.push_back(index_of(h));
        excepciones_.erase(h);
        ++memoria_.liberados;
        --memoria_.vivos;
    }
}

std::int64_t Machine::copy_object(std::int64_t handle) {
    const HeapObject* origen = object(handle);
    if (origen == nullptr) return handle;
    const std::size_t n = origen->campos.size();
    const std::int32_t layout = origen->layout;
    const std::int32_t elem = origen->elem_layout;
    const bool block = origen->block;
    const std::int64_t nuevo = new_object(n, layout);
    // 'new_object' puede mover el monton: se vuelve a pedir todo
    object(nuevo)->campos = object(handle)->campos;
    object(nuevo)->octetos = object(handle)->octetos;
    // los campos ya los conto 'new_object' (los mismos que el origen)
    add_bytes(object(nuevo)->octetos.size());
    object(nuevo)->de_bytes = object(handle)->de_bytes;
    object(nuevo)->elem_layout = elem;
    object(nuevo)->block = block;
    std::vector<std::uint32_t> propios;
    if (block && elem >= 0) {
        for (std::uint32_t i = 0; i < n; ++i) propios.push_back(i);
    } else if (!block) {
        if (const auto* p = owned_of(*object(nuevo))) propios = *p;
        // copiar un contenedor copia su almacenamiento: dos vectores, no
        // dos nombres para el mismo bloque
        if (const auto* bl = of_shape(*object(nuevo), &Layout::bloques)) {
            for (std::uint32_t c : *bl) {
                if (owned_block(*object(nuevo), c)) propios.push_back(c);
            }
        }
    }
    for (std::uint32_t c : propios) {
        if (c >= n) continue;
        const std::int64_t hijo = object(nuevo)->campos[c].i;
        if (object(hijo) == nullptr) continue;
        const std::int64_t copia = copy_object(hijo);
        object(nuevo)->campos[c].i = copia;
    }
    return nuevo;
}

Memoria Machine::memory_stats() const {
    Memoria m = memoria_;
    for (std::size_t i = constantes_; i < textos_.size(); ++i) {
        if (muerta_[i] == 0) ++m.cadenas_vivas;
    }
    for (const HeapObject& obj : monton_) {
        if (!obj.vivo) continue;
        std::string tipo = "objeto";
        if (obj.block && obj.de_bytes) {
            tipo = "bloque de byte";
        } else if (obj.block) {
            tipo = obj.elem_layout >= 0
                ? "bloque de " + program_.layouts[static_cast<std::size_t>(
                      obj.elem_layout)].nombre
                : "bloque";
        } else if (obj.layout >= 0) {
            tipo = program_.layouts[static_cast<std::size_t>(obj.layout)].nombre;
        }
        ++m.vivos_por_tipo[tipo];
    }
    return m;
}

}  // namespace suriax::mir::vm
