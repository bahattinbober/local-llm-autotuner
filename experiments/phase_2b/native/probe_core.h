// Vulkan memory accounting as JSON. No Windows calls here, so the self-test can run it
// against a fake driver. Only physical-device queries: no logical device, no allocation.
#pragma once
#include <chrono>
#include <cstdio>
#include <cstring>
#include <optional>
#include <string>
#include <vector>

#include "vk_min.h"

inline std::string quote(const std::string& s) {
    std::string out = "\"";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += char(c); }
        else if (c < 0x20 || c > 0x7e) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); out += b; }
        else out += char(c);
    }
    return out + "\"";
}
inline std::string fixed(const char* s, size_t n) { return quote(std::string(s, strnlen(s, n))); }
inline std::string hex(const uint8_t* p, size_t n) {
    std::string out;
    for (size_t i = 0; i < n; i++) { char b[3]; snprintf(b, sizeof b, "%02x", p[i]); out += b; }
    return out;
}
inline std::string version(uint32_t v) {
    return quote(std::to_string(v >> 22 & 0x7f) + "." + std::to_string(v >> 12 & 0x3ff) + "." + std::to_string(v & 0xfff));
}
inline long long unix_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
}
inline std::string failure(const std::string& reason) {
    return "{\"status\":\"error\",\"error\":" + quote(reason) + ",\"time_unix_ms\":" + std::to_string(unix_ms()) + "}";
}

struct Selector { uint32_t vendor, device; };

class Probe {
public:
    explicit Probe(VkApi api) : vk(api) {}
    ~Probe() { if (instance) vk.DestroyInstance(instance, nullptr); }
    Probe(const Probe&) = delete;
    Probe& operator=(const Probe&) = delete;

    // Returns an empty string on success, otherwise the reason.
    std::string open(std::optional<Selector> wanted) {
        if (!vk.EnumerateInstanceVersion || vk.EnumerateInstanceVersion(&loader) != VK_SUCCESS || loader < VK_API_1_1)
            return "Vulkan loader older than 1.1";
        VkApplicationInfo app{ST_APPLICATION_INFO, nullptr, "vg_probe", 1, nullptr, 0, loader >= VK_API_1_2 ? VK_API_1_2 : VK_API_1_1};
        VkInstanceCreateInfo info{ST_INSTANCE_CREATE_INFO, nullptr, 0, &app, 0, nullptr, 0, nullptr};
        if (VkResult r = vk.CreateInstance(&info, nullptr, &instance); r != VK_SUCCESS) {
            instance = nullptr;
            return "vkCreateInstance failed: " + std::to_string(r);
        }
#define LOAD(name) vk.name = reinterpret_cast<decltype(vk.name)>(vk.GetInstanceProcAddr(instance, "vk" #name))
        LOAD(DestroyInstance); LOAD(EnumeratePhysicalDevices); LOAD(EnumerateDeviceExtensionProperties);
        LOAD(GetPhysicalDeviceProperties); LOAD(GetPhysicalDeviceProperties2); LOAD(GetPhysicalDeviceMemoryProperties2);
#undef LOAD
        if (!vk.DestroyInstance) { instance = nullptr; return "vkDestroyInstance missing"; }
        if (!vk.EnumeratePhysicalDevices || !vk.EnumerateDeviceExtensionProperties || !vk.GetPhysicalDeviceProperties ||
            !vk.GetPhysicalDeviceProperties2 || !vk.GetPhysicalDeviceMemoryProperties2)
            return "a required Vulkan 1.1 function is missing";
        uint32_t n = 0;
        if (vk.EnumeratePhysicalDevices(instance, &n, nullptr) != VK_SUCCESS) return "device enumeration failed";
        std::vector<VkPhysicalDevice> all(n);
        if (n && vk.EnumeratePhysicalDevices(instance, &n, all.data()) != VK_SUCCESS) return "device enumeration failed";
        int matches = 0;
        for (auto d : all) {
            VkPhysicalDeviceProperties p{};
            vk.GetPhysicalDeviceProperties(d, &p);
            if (wanted && (p.vendorID != wanted->vendor || p.deviceID != wanted->device)) continue;
            matches++; device = d; api = p.apiVersion;
        }
        if (matches == 0) return "no matching Vulkan device";  // never fall back to another GPU
        if (matches > 1) return "ambiguous: " + std::to_string(matches) + " devices match";
        if (api < VK_API_1_1) return "device does not support Vulkan 1.1";
        if (vk.EnumerateDeviceExtensionProperties(device, nullptr, &n, nullptr) != VK_SUCCESS) return "extension query failed";
        extensions.resize(n);
        if (n && vk.EnumerateDeviceExtensionProperties(device, nullptr, &n, extensions.data()) != VK_SUCCESS) return "extension query failed";
        return "";
    }

    bool has(const char* name) const {
        for (auto& e : extensions) if (!strncmp(e.extensionName, name, sizeof e.extensionName)) return true;
        return false;
    }

    // One reading. `dxgi` is a JSON value supplied by the caller for the same LUID.
    template <class Dxgi> std::string read(Dxgi dxgi) const {
        const bool budget_ok = has("VK_EXT_memory_budget");
        const bool driver_ok = api >= VK_API_1_2 || has("VK_KHR_driver_properties");
        VkPhysicalDeviceDriverProperties driver{ST_DRIVER_PROPERTIES};
        VkPhysicalDeviceIDProperties id{ST_ID_PROPERTIES, driver_ok ? &driver : nullptr};
        VkPhysicalDeviceProperties2 props{ST_PROPERTIES_2, &id};
        vk.GetPhysicalDeviceProperties2(device, &props);
        VkPhysicalDeviceMemoryBudgetPropertiesEXT budget{ST_MEMORY_BUDGET_EXT};
        VkPhysicalDeviceMemoryProperties2 memory{ST_MEMORY_PROPERTIES_2, budget_ok ? &budget : nullptr};
        vk.GetPhysicalDeviceMemoryProperties2(device, &memory);
        const long long now = unix_ms();
        auto& p = props.properties;
        auto& m = memory.memoryProperties;
        if (m.memoryHeapCount > 16 || m.memoryTypeCount > 32) return failure("driver returned invalid memory counts");

        // Windows names adapters luid_<high>_<low>; the LUID bytes are little-endian, low part first.
        uint32_t luid[2];
        memcpy(luid, id.deviceLUID, 8);
        char name[32];
        snprintf(name, sizeof name, "0x%08x_0x%08x", luid[1], luid[0]);

        std::string s = "{\"status\":\"ok\",\"time_unix_ms\":" + std::to_string(now) + ",\"loader_api_version\":" + version(loader);
        s += ",\"device\":{\"name\":" + fixed(p.deviceName, sizeof p.deviceName);
        s += ",\"vendor_id\":" + std::to_string(p.vendorID) + ",\"device_id\":" + std::to_string(p.deviceID);
        s += ",\"device_type\":" + std::to_string(p.deviceType) + ",\"device_api_version\":" + version(p.apiVersion);
        s += ",\"driver_version_raw\":" + std::to_string(p.driverVersion);
        s += ",\"driver_name\":" + (driver_ok ? fixed(driver.driverName, 256) : "null");
        s += ",\"driver_info\":" + (driver_ok ? fixed(driver.driverInfo, 256) : "null");
        s += ",\"device_uuid\":" + quote(hex(id.deviceUUID, 16));
        s += ",\"adapter_luid\":" + (id.deviceLUIDValid ? quote(name) : "null");
        s += std::string(",\"memory_budget_extension\":") + (budget_ok ? "true" : "false") + ",\"heaps\":[";
        for (uint32_t i = 0; i < m.memoryHeapCount; i++) {
            auto& h = m.memoryHeaps[i];
            s += (i ? "," : "") + std::string("{\"index\":") + std::to_string(i) + ",\"size_bytes\":" + std::to_string(h.size);
            s += ",\"flags\":" + std::to_string(h.flags) + ",\"device_local\":" + (h.flags & HEAP_DEVICE_LOCAL ? "true" : "false") + "}";
        }
        s += "],\"memory_types\":[";
        for (uint32_t i = 0; i < m.memoryTypeCount; i++)
            s += (i ? "," : "") + std::string("{\"index\":") + std::to_string(i) + ",\"heap\":" +
                 std::to_string(m.memoryTypes[i].heapIndex) + ",\"flags\":" + std::to_string(m.memoryTypes[i].propertyFlags) + "}";
        s += "],\"extensions\":[";
        for (size_t i = 0; i < extensions.size(); i++) s += (i ? "," : "") + fixed(extensions[i].extensionName, 256);
        s += "]},\"budget\":";
        if (budget_ok) {
            s += "[";
            for (uint32_t i = 0; i < m.memoryHeapCount; i++)
                s += (i ? "," : "") + std::string("{\"index\":") + std::to_string(i) + ",\"budget_bytes\":" +
                     std::to_string(budget.heapBudget[i]) + ",\"usage_bytes\":" + std::to_string(budget.heapUsage[i]) + "}";
            s += "]";
        } else s += "null";
        return s + ",\"dxgi\":" + (id.deviceLUIDValid ? dxgi(luid[0], int32_t(luid[1])) : "null") + "}";
    }

private:
    VkApi vk;
    VkInstance instance = nullptr;
    VkPhysicalDevice device = nullptr;
    uint32_t loader = 0, api = 0;
    std::vector<VkExtensionProperties> extensions;
};
