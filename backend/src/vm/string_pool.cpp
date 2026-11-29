// El barrido de cadenas que ya nadie alcanza y la liberacion de las globales al terminar.
#include "machine.hpp"

namespace suriax::mir::vm {

void Machine::sweep_strings() {
    barrido_pendiente_ = false;
    std::vector<std::uint8_t> viva(textos_.size(), 0);
    const auto marcar = [&](const Value& v) {
        if (v.i >= 0 && static_cast<std::uint64_t>(v.i) < viva.size()) {
            viva[static_cast<std::size_t>(v.i)] = 1;
        }
    };
    for (const Frame* f : marcos_) {
        for (const Value& v : f->slots) marcar(v);
        for (const Value& v : f->regs) marcar(v);
    }
    for (const Value& v : globales_) marcar(v);
    for (const HeapObject& obj : monton_) {
        if (!obj.vivo) continue;
        for (const Value& v : obj.campos) marcar(v);
    }
    std::uint64_t vivas = 0;
    for (std::size_t i = constantes_; i < textos_.size(); ++i) {
        if (muerta_[i] != 0) continue;
        if (viva[i] != 0) {
            ++vivas;
            continue;
        }
        indice_de_texto_.erase(std::string_view(textos_[i]));
        puntos_.erase(static_cast<std::int64_t>(i));
        sub_bytes(textos_[i].size());
        std::string().swap(textos_[i]);
        muerta_[i] = 1;
        huecos_texto_.push_back(i);
        ++memoria_.cadenas_recogidas;
    }
    cadenas_nuevas_ = 0;
    umbral_cadenas_ = std::max<std::uint64_t>(4096, vivas + memoria_.vivos);
}

void Machine::release_globals() {
    for (std::size_t i = globales_.size(); i > 0; --i) {
        if (!program_.globals[i - 1].propia) continue;
        release(globales_[i - 1].i);
        globales_[i - 1].i = -1;
    }
}

}  // namespace suriax::mir::vm
