// vg_hold: holds a bounded amount of GPU memory for a short time. No shaders, no GPU work.
//   vg_hold --dry-run                              same rules and protocol, no GPU
//   vg_hold --live --luid 0x00000000_0x0000abcd    real D3D12 heaps on exactly that adapter
//   options: --total-mib N  --hold-mib N  --lifetime-s N   (only stricter than the hard limits)
// Reads commands from stdin (see hold_core.h) and exits when stdin closes, when no command
// arrives for 15 s, or when the lifetime ends. Windows frees GPU memory when a process ends.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <d3d12.h>
#include <dxgi1_4.h>
#include <windows.h>
#include <wrl/client.h>

#include <atomic>
#include <iostream>
#include <memory>
#include <thread>
#include <vector>

#include "hold_core.h"
using Microsoft::WRL::ComPtr;

static std::string hr_text(const char* what, HRESULT hr) { char b[96]; snprintf(b, sizeof b, "%s 0x%08lx", what, static_cast<unsigned long>(hr)); return b; }
static int fail(const std::string& reason) { std::cout << "{\"status\":\"error\",\"reason\":\"" << reason << "\",\"requested_bytes_held\":0}" << std::endl; return 2; }

struct RamInfo : HoldBackend {
    std::optional<uint64_t> free_ram() override {
        MEMORYSTATUSEX m{sizeof m};
        return GlobalMemoryStatusEx(&m) ? std::optional<uint64_t>(m.ullAvailPhys) : std::nullopt;
    }
};
struct DryRun : RamInfo {
    std::vector<uint64_t> blocks;
    std::optional<uint64_t> budget_room() override { return HARD_HOLD; }
    std::string allocate(uint64_t bytes) override { blocks.push_back(bytes); return ""; }
    uint64_t release_last() override { if (blocks.empty()) return 0; auto n = blocks.back(); blocks.pop_back(); return n; }
};
struct D3D12Heaps : RamInfo {
    ComPtr<IDXGIAdapter3> adapter;
    ComPtr<ID3D12Device> device;
    std::vector<ComPtr<ID3D12Heap>> blocks;

    std::string open(LUID luid) {
        HMODULE dxgi = LoadLibraryExW(L"dxgi.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32), d3d = LoadLibraryExW(L"d3d12.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!dxgi || !d3d) return "D3D12 not available";
        auto factory_fn = reinterpret_cast<HRESULT(WINAPI*)(REFIID, void**)>(GetProcAddress(dxgi, "CreateDXGIFactory1"));
        auto device_fn = reinterpret_cast<PFN_D3D12_CREATE_DEVICE>(GetProcAddress(d3d, "D3D12CreateDevice"));
        if (!factory_fn || !device_fn) return "D3D12 entry points missing";
        ComPtr<IDXGIFactory4> factory;
        HRESULT hr = factory_fn(IID_PPV_ARGS(&factory));
        if (FAILED(hr)) return hr_text("CreateDXGIFactory1", hr);
        if (FAILED(hr = factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(&adapter)))) return hr_text("adapter not found", hr);
        if (FAILED(hr = device_fn(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&device)))) return hr_text("D3D12CreateDevice", hr);
        LUID made = device->GetAdapterLuid();
        if (made.LowPart != luid.LowPart || made.HighPart != luid.HighPart) return "device was created on another adapter";
        D3D12_FEATURE_DATA_ARCHITECTURE arch{};
        if (FAILED(hr = device->CheckFeatureSupport(D3D12_FEATURE_ARCHITECTURE, &arch, sizeof arch))) return hr_text("architecture query", hr);
        return arch.UMA ? "adapter has no dedicated memory pool" : "";
    }
    std::optional<uint64_t> budget_room() override {
        DXGI_QUERY_VIDEO_MEMORY_INFO v{};
        if (FAILED(adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &v))) return std::nullopt;
        return v.Budget > v.CurrentUsage ? v.Budget - v.CurrentUsage : 0;
    }
    std::string allocate(uint64_t bytes) override {
        D3D12_HEAP_DESC d{};
        d.SizeInBytes = bytes;
        d.Properties.Type = D3D12_HEAP_TYPE_DEFAULT;
        d.Flags = D3D12_HEAP_FLAG_ALLOW_ONLY_BUFFERS;  // resident on creation by default; still measured outside
        ComPtr<ID3D12Heap> heap;
        HRESULT hr = device->CreateHeap(&d, IID_PPV_ARGS(&heap));
        if (FAILED(hr)) return hr_text("CreateHeap", hr);
        blocks.push_back(heap);
        return "";
    }
    uint64_t release_last() override {
        if (blocks.empty()) return 0;
        uint64_t n = blocks.back()->GetDesc().SizeInBytes;
        blocks.pop_back();
        return n;
    }
};

int main(int argc, char** argv) {
    bool live = false, dry = false, have_luid = false;
    LUID luid{};
    HoldLimits limits;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        unsigned high, low, n; char end;
        const char* v = i + 1 < argc ? argv[i + 1] : "";
        const bool number = sscanf_s(v, "%u%c", &n, &end, 1) == 1 && v[0] != '-';
        if (a == "--live") { live = true; continue; }
        if (a == "--dry-run") { dry = true; continue; }
        if (a == "--luid" && sscanf_s(v, "0x%8x_0x%8x%c", &high, &low, &end, 1) == 2) { luid = {low, LONG(high)}; have_luid = true; }
        else if (a == "--total-mib" && number) limits.total = n * MIB;
        else if (a == "--hold-mib" && number) limits.hold = n * MIB;
        else if (a == "--lifetime-s" && number) limits.lifetime_s = n;
        else return fail("bad argument: " + std::string(a == "--luid" ? "luid" : "see source"));
        i++;
    }
    if (live == dry) return fail("refused: needs exactly one of --live, --dry-run");
    if (live && !have_luid) return fail("refused: --live needs an explicit --luid");
    if (!limits.valid()) return fail("limits are outside the project hard limits");

    // Runs beside the command loop, so it also works while a driver call hangs.
    static std::atomic<ULONGLONG> last{GetTickCount64()};
    const ULONGLONG end = GetTickCount64() + 1000ull * limits.lifetime_s;
    std::thread([end] {
        for (;; Sleep(200)) if (GetTickCount64() > end || GetTickCount64() - last > 1000ull * HEARTBEAT_S) TerminateProcess(GetCurrentProcess(), 3);
    }).detach();
    SetConsoleCtrlHandler([](DWORD) -> BOOL { TerminateProcess(GetCurrentProcess(), 4); return TRUE; }, TRUE);

    std::string adapter = "null";  // read back from the created device, not copied from the argument
    std::unique_ptr<HoldBackend> backend;
    if (dry) backend = std::make_unique<DryRun>();
    else {
        auto gpu = std::make_unique<D3D12Heaps>();
        if (auto reason = gpu->open(luid); !reason.empty()) return fail(reason);
        LUID made = gpu->device->GetAdapterLuid();
        char text[32];
        snprintf(text, sizeof text, "\"0x%08lx_0x%08lx\"", static_cast<unsigned long>(made.HighPart), made.LowPart);
        adapter = text;
        backend = std::move(gpu);
    }
    Holder holder(*backend, limits);
    std::cout << "{\"status\":\"ready\",\"reason\":\"\",\"requested_bytes_held\":0,\"simulated\":" << (dry ? "true" : "false") << ",\"adapter_luid\":" << adapter << "}" << std::endl;
    for (std::string line; !holder.is_ended() && std::getline(std::cin, line);) {
        last = GetTickCount64();
        std::cout << holder.handle(line) << std::endl;
        last = GetTickCount64();
    }
    return 0;
}
