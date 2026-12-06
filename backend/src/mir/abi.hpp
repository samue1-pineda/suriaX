// Como cruza a C++ un tipo de la frontera ('#extern cpp') y la firma de un
// prototipo del host.
#pragma once

#include "hir/view.hpp"
#include "mir/mir.hpp"

#include <algorithm>
#include <deque>
#include <unordered_set>
#include <map>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>
#include "instances.hpp"

namespace suriax::mir::lowering {

// Como cruza a C++ un tipo de la frontera, o por que no cruza (las palabras
// de 'runtime/extern_cpp/abi.py').
bool abi_of(const pb::Type& t, Abi& out, std::string& why_not);
Firma prototype_signature(const hir::Image& image, const hir::Function& f);

}  // namespace suriax::mir::lowering
