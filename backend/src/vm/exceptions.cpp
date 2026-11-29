// Las excepciones del runtime (EXCxxx) y los errores internos (RTxxx).
#include "machine.hpp"

namespace suriax::mir::vm {

RunStatus Machine::raise_exception(const std::string& tipo, const char* codigo,
                    const std::string& mensaje, std::uint32_t ln,
                    std::uint32_t col) {
    const std::string clave = "9:excepciones." + tipo + ":0:():[]";
    std::int64_t tag_of = -1;
    for (std::size_t i = 0; i < program_.tags.size(); ++i) {
        if (program_.tags[i] == clave) tag_of = static_cast<std::int64_t>(i);
    }
    const std::int64_t texto = internal_error(mensaje);
    const std::int64_t handle = new_object(3, -1);
    HeapObject* valor = object(handle);
    valor->campos[0].i = texto;
    valor->campos[1].i = static_cast<std::int64_t>(ln);
    valor->campos[2].i = static_cast<std::int64_t>(col);
    excepciones_[handle] = std::string(codigo) + ": " + mensaje + " (" +
                           std::to_string(ln) + ":" + std::to_string(col) + ")";
    RunStatus lanzada;
    lanzada.thrown = true;
    lanzada.thrown_value = handle;
    lanzada.thrown_tag = tag_of;
    return lanzada;
}

std::string Machine::describe_thrown(std::int64_t valor, std::int64_t tag_of) {
    Value v{};
    v.i = valor;
    if (tag_of >= 0 && static_cast<std::size_t>(tag_of) < program_.tags_texto.size()) {
        const std::int64_t modo = program_.tags_texto[static_cast<std::size_t>(tag_of)];
        std::string texto;
        Inst sin_posicion;
        if (modo >= 0 && write_value(v, modo, sin_posicion, texto).ok) return texto;
    }
    return std::to_string(valor);
}

bool Machine::describe_exception(std::int64_t handle, std::string& texto) const {
    const auto it = excepciones_.find(handle);
    if (it == excepciones_.end()) return false;
    texto = it->second;
    return true;
}

std::int64_t Machine::internal_error(std::string texto) {
    const auto it = indice_de_texto_.find(texto);
    if (it != indice_de_texto_.end()) return it->second;
    std::size_t i = 0;
    if (!huecos_texto_.empty()) {
        i = huecos_texto_.back();
        huecos_texto_.pop_back();
        textos_[i] = std::move(texto);
        muerta_[i] = 0;
    } else {
        textos_.push_back(std::move(texto));
        muerta_.push_back(0);
        i = textos_.size() - 1;
    }
    const auto indice = static_cast<std::int64_t>(i);
    indice_de_texto_.emplace(textos_[i], indice);
    ++memoria_.cadenas_creadas;
    add_bytes(textos_[i].size());
    if (++cadenas_nuevas_ >= umbral_cadenas_) barrido_pendiente_ = true;
    return indice;
}

}  // namespace suriax::mir::vm
