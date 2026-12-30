// vg_probe: reads Vulkan and DXGI memory accounting for one GPU. Allocates no GPU memory.
//   vg_probe --live --once  [--select 1002:7590]     one JSON line
//   vg_probe --live --serve [--select 1002:7590]     one JSON line per "read" line on stdin
// Without --live nothing is loaded. The owner's authorization is checked by the Python tool.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <dxgi1_4.h>
#include <windows.h>
#include <wrl/client.h>

#include <iostream>
#include <thread>

#include "probe_core.h"
using Microsoft::WRL::ComPtr;

static std::string dxgi_memory(uint32_t low, int32_t high) {
    HMODULE lib = LoadLibraryExW(L"dxgi.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    auto create = lib ? reinterpret_cast<HRESULT(WINAPI*)(REFIID, void**)>(GetProcAddress(lib, "CreateDXGIFactory1")) : nullptr;
    ComPtr<IDXGIFactory4> factory;
    ComPtr<IDXGIAdapter3> adapter;
    LUID luid{low, high};
    if (!create || FAILED(create(IID_PPV_ARGS(&factory))) || FAILED(factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(&adapter)))) return "null";
    DXGI_ADAPTER_DESC d{};
    if (FAILED(adapter->GetDesc(&d))) return "null";
    std::string s = "{\"vendor_id\":" + std::to_string(d.VendorId) + ",\"device_id\":" + std::to_string(d.DeviceId) +
                    ",\"dedicated_video_memory_bytes\":" + std::to_string(d.DedicatedVideoMemory);
    const char* names[] = {"local", "non_local"};
    for (int i = 0; i < 2; i++) {
        DXGI_QUERY_VIDEO_MEMORY_INFO v{};
        if (FAILED(adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP(i), &v))) return "null";
        s += ",\"" + std::string(names[i]) + "\":{\"budget_bytes\":" + std::to_string(v.Budget) + ",\"usage_bytes\":" + std::to_string(v.CurrentUsage) + "}";
    }
    return s + "}";
}

static int fail(const std::string& reason) { std::cout << failure(reason) << std::endl; return 2; }

int main(int argc, char** argv) {
    bool live = false, once = false, serve = false;
    std::optional<Selector> wanted;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        unsigned v, d; char end;
        if (a == "--live") live = true;
        else if (a == "--once") once = true;
        else if (a == "--serve") serve = true;
        else if (a == "--select" && i + 1 < argc && sscanf_s(argv[++i], "%4x:%4x%c", &v, &d, &end, 1) == 2) wanted = Selector{v, d};
        else return fail("bad argument: " + a);
    }
    if (!live || once == serve) return fail("refused: needs --live and one of --once, --serve");
    std::thread([] { Sleep(900'000); ExitProcess(3); }).detach();  // finite lifetime in every mode

    SetEnvironmentVariableW(L"VK_LOADER_LAYERS_DISABLE", L"~implicit~");  // same as the harness
    HMODULE lib = LoadLibraryExW(L"vulkan-1.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    VkApi api;
    if (lib) api.GetInstanceProcAddr = reinterpret_cast<decltype(api.GetInstanceProcAddr)>(GetProcAddress(lib, "vkGetInstanceProcAddr"));
    if (!api.GetInstanceProcAddr) return fail("Vulkan loader not available");
    api.EnumerateInstanceVersion = reinterpret_cast<decltype(api.EnumerateInstanceVersion)>(api.GetInstanceProcAddr(nullptr, "vkEnumerateInstanceVersion"));
    api.CreateInstance = reinterpret_cast<decltype(api.CreateInstance)>(api.GetInstanceProcAddr(nullptr, "vkCreateInstance"));
    if (!api.CreateInstance) return fail("vkCreateInstance missing");
    Probe probe(api);
    if (auto reason = probe.open(wanted); !reason.empty()) return fail(reason);
    if (once) { std::cout << probe.read(dxgi_memory) << std::endl; return 0; }
    for (std::string line; std::getline(std::cin, line);) {
        if (line != "read") break;
        std::cout << probe.read(dxgi_memory) << std::endl;
    }
    return 0;
}
