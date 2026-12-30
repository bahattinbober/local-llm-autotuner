// Self-test with a fake Vulkan driver and a fake allocator. Loads no GPU library.
//   selftest                 run all checks
//   selftest --emit-probe    print one probe reading from the fake driver (for the Python tests)
#include <functional>
#include <iostream>

#include "hold_core.h"
#include "probe_core.h"

static int checks = 0, failures = 0;
#define CHECK(x) (++checks, (x) ? void() : (++failures, void(std::cout << "FAILED line " << __LINE__ << ": " #x "\n")))
static bool contains(const std::string& s, const std::string& part) { return s.find(part) != std::string::npos; }

namespace fake {
int devices = 1, live_instances = 0;
bool budget_extension = true, two_heaps = false, no_instance = false;
uint32_t loader = VK_API_1_2, device_api = VK_API_1_2;

VkResult Version(uint32_t* v) { *v = loader; return VK_SUCCESS; }
VkResult Create(const VkInstanceCreateInfo*, const void*, VkInstance* out) {
    if (no_instance) return -9;
    live_instances++; *out = reinterpret_cast<VkInstance>(size_t{1}); return VK_SUCCESS;
}
void Destroy(VkInstance, const void*) { live_instances--; }
VkResult Devices(VkInstance, uint32_t* n, VkPhysicalDevice* out) {
    if (out) for (uint32_t i = 0; i < *n; i++) out[i] = reinterpret_cast<VkPhysicalDevice>(size_t{i} + 1);
    *n = uint32_t(devices); return VK_SUCCESS;
}
VkResult Extensions(VkPhysicalDevice, const char*, uint32_t* n, VkExtensionProperties* out) {
    if (out && budget_extension) strcpy_s(out[0].extensionName, "VK_EXT_memory_budget");
    *n = budget_extension ? 1 : 0; return VK_SUCCESS;
}
void Properties(VkPhysicalDevice d, VkPhysicalDeviceProperties* p) {
    p->apiVersion = device_api; p->driverVersion = 8388999; p->vendorID = 0x1002;
    p->deviceID = 0x7000 + uint32_t(reinterpret_cast<size_t>(d)); p->deviceType = 2; strcpy_s(p->deviceName, "Fake \"GPU\"");
}
void Properties2(VkPhysicalDevice d, VkPhysicalDeviceProperties2* p) {
    Properties(d, &p->properties);
    for (auto* n = static_cast<VkPhysicalDeviceIDProperties*>(p->pNext); n; n = static_cast<VkPhysicalDeviceIDProperties*>(n->pNext)) {
        if (n->sType == ST_ID_PROPERTIES) { n->deviceLUIDValid = 1; n->deviceLUID[0] = 0xcd; n->deviceLUID[1] = 0xab; n->deviceUUID[15] = 7; }
        if (n->sType == ST_DRIVER_PROPERTIES) strcpy_s(reinterpret_cast<VkPhysicalDeviceDriverProperties*>(n)->driverName, "fake driver");
    }
}
void Memory2(VkPhysicalDevice, VkPhysicalDeviceMemoryProperties2* m) {
    auto& p = m->memoryProperties;
    p.memoryHeapCount = two_heaps ? 3 : 2; p.memoryTypeCount = 1; p.memoryTypes[0] = {1, 0};
    p.memoryHeaps[0] = {8 * GIB, HEAP_DEVICE_LOCAL}; p.memoryHeaps[1] = {8 * GIB, 0}; p.memoryHeaps[2] = {256 * MIB, HEAP_DEVICE_LOCAL};
    if (auto* b = static_cast<VkPhysicalDeviceMemoryBudgetPropertiesEXT*>(m->pNext)) { b->heapBudget[0] = 7 * GIB; b->heapUsage[0] = 5 * MIB; }
}
PFN_void Load(VkInstance, const char* name) {
    std::string n = name;
#define FN(key, f) if (n == "vk" key) return reinterpret_cast<PFN_void>(f)
    FN("DestroyInstance", Destroy); FN("EnumeratePhysicalDevices", Devices); FN("EnumerateDeviceExtensionProperties", Extensions);
    FN("GetPhysicalDeviceProperties", Properties); FN("GetPhysicalDeviceProperties2", Properties2); FN("GetPhysicalDeviceMemoryProperties2", Memory2);
    return nullptr;
}
VkApi api() { VkApi a; a.GetInstanceProcAddr = Load; a.EnumerateInstanceVersion = Version; a.CreateInstance = Create; return a; }

struct Backend : HoldBackend {
    std::vector<uint64_t> blocks; int calls = 0; std::string error;
    std::optional<uint64_t> ram = 8 * GIB, room = 7 * GIB;
    std::optional<uint64_t> free_ram() override { return ram; }
    std::optional<uint64_t> budget_room() override { return room; }
    std::string allocate(uint64_t n) override { calls++; if (error.empty()) blocks.push_back(n); return error; }
    uint64_t release_last() override { if (blocks.empty()) return 0; auto n = blocks.back(); blocks.pop_back(); return n; }
};
}  // namespace fake

static std::string no_dxgi(uint32_t, int32_t) { return "null"; }
static std::string open(std::optional<Selector> s = {}) { return Probe(fake::api()).open(s); }

static void probe_tests() {
    { Probe p(fake::api()); CHECK(p.open({}).empty());
      auto s = p.read([](uint32_t low, int32_t high) { return low == 0xabcd && high == 0 ? "\"same luid\"" : "\"wrong\""; });
      CHECK(contains(s, "\"adapter_luid\":\"0x00000000_0x0000abcd\"")); CHECK(contains(s, "\"dxgi\":\"same luid\""));
      CHECK(contains(s, "\"budget_bytes\":7516192768,\"usage_bytes\":5242880")); CHECK(contains(s, "Fake \\\"GPU\\\""));
      CHECK(contains(s, "\"driver_name\":\"fake driver\"")); }
    fake::budget_extension = false;  // must be null, not the zeros left in the struct
    { Probe p(fake::api()); CHECK(p.open({}).empty()); auto s = p.read(no_dxgi); CHECK(contains(s, "\"budget\":null")); CHECK(contains(s, "\"memory_budget_extension\":false")); }
    fake::budget_extension = true; fake::two_heaps = true;  // reported one by one, never summed
    { Probe p(fake::api()); CHECK(p.open({}).empty()); CHECK(contains(p.read(no_dxgi), "\"index\":2,\"size_bytes\":268435456,\"flags\":1,\"device_local\":true")); }
    fake::two_heaps = false; fake::devices = 2;
    CHECK(contains(open(), "ambiguous")); CHECK(open(Selector{0x1002, 0x7002}).empty()); CHECK(contains(open(Selector{0x10de, 1}), "no matching"));
    fake::devices = 0; CHECK(contains(open(), "no matching"));
    fake::devices = 1; fake::loader = 1u << 22; CHECK(contains(open(), "older than 1.1"));
    fake::loader = VK_API_1_2; fake::device_api = 1u << 22; CHECK(contains(open(), "does not support"));
    fake::device_api = VK_API_1_2; fake::no_instance = true; CHECK(contains(open(), "-9")); fake::no_instance = false;
    CHECK(fake::live_instances == 0);
}

static void hold_tests() {
    auto cmd = [](uint64_t bytes, uint64_t used) { return "grow " + std::to_string(bytes) + " " + std::to_string(used); };
    const uint64_t step = 256 * MIB;
    { fake::Backend b; Holder h(b, {}); CHECK(contains(h.handle(cmd(step, GIB)), "\"ok\"")); CHECK(contains(h.handle(cmd(step, GIB)), "\"ok\""));
      CHECK(h.held_bytes() == 2 * step); h.handle("shrink 268435456"); CHECK(h.held_bytes() == step && b.blocks.size() == 1);
      h.handle("quit"); CHECK(b.blocks.empty() && h.is_ended()); }
    { fake::Backend b; { Holder h(b, {}); h.handle(cmd(step, GIB)); } CHECK(b.blocks.empty()); }  // destructor
    // Every refusal releases what is held, ends the session and is never retried.
    auto refused = [&](const std::string& line, const char* reason, std::function<void(fake::Backend&)> change = {}) {
        fake::Backend b; Holder h(b, {}); h.handle(cmd(step, GIB));
        if (change) change(b);
        int before = b.calls;
        auto r = h.handle(line);
        bool ok = contains(r, "stopped") && contains(r, reason) && b.blocks.empty() && h.held_bytes() == 0;
        h.handle(cmd(step, GIB));
        return ok && b.calls == before + (contains(r, "allocation failed") ? 1 : 0);
    };
    CHECK(refused(cmd(step, 6 * GIB), "total dedicated")); CHECK(refused(cmd(step, 7 * GIB), "total dedicated"));
    CHECK(refused(cmd(2 * step, GIB), "step too large")); CHECK(refused(cmd(1000, GIB), "step too large"));
    CHECK(refused("grow 268435456", "no adapter telemetry")); CHECK(refused("grow 268435456 null", "no adapter telemetry"));
    CHECK(refused("grow 268435456 0", "no adapter telemetry")); CHECK(refused("grow -5 1", "malformed")); CHECK(refused("hello", "malformed"));
    CHECK(refused(cmd(step, GIB), "free RAM", [](auto& b) { b.ram = 2 * GIB + 100 * MIB; })); CHECK(refused(cmd(step, GIB), "no RAM", [](auto& b) { b.ram.reset(); }));
    CHECK(refused(cmd(step, GIB), "own OS budget", [](auto& b) { b.room = 0; })); CHECK(refused(cmd(step, GIB), "no OS budget", [](auto& b) { b.room.reset(); }));
    CHECK(refused(cmd(step, GIB), "allocation failed", [](auto& b) { b.error = "x"; }));
    { fake::Backend b; HoldLimits l; Holder h(b, l); std::string r;  // a frozen counter must not hide our own blocks
      for (int i = 0; i < 40 && !h.is_ended(); i++) r = h.handle(cmd(step, 4 * GIB)); CHECK(contains(r, "total dedicated") && b.calls == 8); }
    { fake::Backend b; Holder h(b, {}); std::string r;
      for (int i = 0; i < 40 && !h.is_ended(); i++) r = h.handle(cmd(step, GIB)); CHECK(contains(r, "hold limit") && b.calls == 16); }
    HoldLimits l; CHECK(l.valid()); l.total = HARD_TOTAL + 1; CHECK(!l.valid()); l = {}; l.min_ram = GIB; CHECK(!l.valid()); l = {}; l.lifetime_s = 601; CHECK(!l.valid());
}

int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--emit-probe") {
        Probe p(fake::api());
        if (!p.open({}).empty()) return 1;
        std::cout << p.read(no_dxgi) << std::endl;
        return 0;
    }
    probe_tests(); hold_tests();
    std::cout << checks - failures << "/" << checks << " native checks passed" << std::endl;
    return failures ? 1 : 0;
}
