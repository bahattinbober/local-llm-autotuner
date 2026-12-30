// The small part of the Vulkan ABI that the probe needs, because no Vulkan SDK is installed.
// Names, order and values follow the Khronos registry (KhronosGroup/Vulkan-Docs, xml/vk.xml,
// read 2026-12-30). The size checks below catch layout mistakes at compile time; they do not
// replace a run on real hardware. With an SDK, include <vulkan/vulkan.h> instead.
#pragma once
#include <cstddef>
#include <cstdint>

using VkInstance = struct VkInstance_T*;
using VkPhysicalDevice = struct VkPhysicalDevice_T*;
using VkResult = int32_t;
constexpr VkResult VK_SUCCESS = 0;
constexpr uint32_t VK_API_1_1 = 1u << 22 | 1u << 12, VK_API_1_2 = 1u << 22 | 2u << 12;
constexpr uint32_t HEAP_DEVICE_LOCAL = 1, HEAP_MULTI_INSTANCE = 2;

enum : int32_t {
    ST_APPLICATION_INFO = 0,
    ST_INSTANCE_CREATE_INFO = 1,
    ST_PROPERTIES_2 = 1000059001,
    ST_MEMORY_PROPERTIES_2 = 1000059006,
    ST_ID_PROPERTIES = 1000071004,
    ST_DRIVER_PROPERTIES = 1000196000,
    ST_MEMORY_BUDGET_EXT = 1000237000,
};

struct VkApplicationInfo {
    int32_t sType; const void* pNext; const char* pApplicationName; uint32_t applicationVersion;
    const char* pEngineName; uint32_t engineVersion; uint32_t apiVersion;
};
struct VkInstanceCreateInfo {
    int32_t sType; const void* pNext; uint32_t flags; const VkApplicationInfo* pApplicationInfo;
    uint32_t enabledLayerCount; const char* const* ppEnabledLayerNames;
    uint32_t enabledExtensionCount; const char* const* ppEnabledExtensionNames;
};
struct VkExtensionProperties { char extensionName[256]; uint32_t specVersion; };
struct VkPhysicalDeviceProperties {
    uint32_t apiVersion, driverVersion, vendorID, deviceID; int32_t deviceType;
    char deviceName[256]; uint8_t pipelineCacheUUID[16];
    uint64_t limits[63];  // VkPhysicalDeviceLimits: 504 bytes, 8-byte aligned, not read by the probe
    uint32_t sparseProperties[5];
};
struct VkPhysicalDeviceProperties2 { int32_t sType; void* pNext; VkPhysicalDeviceProperties properties; };
struct VkPhysicalDeviceIDProperties {
    int32_t sType; void* pNext; uint8_t deviceUUID[16], driverUUID[16], deviceLUID[8];
    uint32_t deviceNodeMask, deviceLUIDValid;
};
struct VkPhysicalDeviceDriverProperties {
    int32_t sType; void* pNext; int32_t driverID; char driverName[256], driverInfo[256]; uint8_t conformanceVersion[4];
};
struct VkMemoryType { uint32_t propertyFlags, heapIndex; };
struct VkMemoryHeap { uint64_t size; uint32_t flags; };
struct VkPhysicalDeviceMemoryProperties {
    uint32_t memoryTypeCount; VkMemoryType memoryTypes[32]; uint32_t memoryHeapCount; VkMemoryHeap memoryHeaps[16];
};
struct VkPhysicalDeviceMemoryProperties2 { int32_t sType; void* pNext; VkPhysicalDeviceMemoryProperties memoryProperties; };
struct VkPhysicalDeviceMemoryBudgetPropertiesEXT { int32_t sType; void* pNext; uint64_t heapBudget[16], heapUsage[16]; };

static_assert(sizeof(void*) == 8, "64-bit only");
static_assert(sizeof(VkApplicationInfo) == 48 && sizeof(VkInstanceCreateInfo) == 64);
static_assert(sizeof(VkExtensionProperties) == 260);
static_assert(offsetof(VkPhysicalDeviceProperties, limits) == 296 && sizeof(VkPhysicalDeviceProperties) == 824);
static_assert(sizeof(VkPhysicalDeviceIDProperties) == 64 && sizeof(VkPhysicalDeviceDriverProperties) == 536);
static_assert(offsetof(VkPhysicalDeviceMemoryProperties, memoryHeaps) == 264 && sizeof(VkPhysicalDeviceMemoryProperties) == 520);
static_assert(sizeof(VkPhysicalDeviceMemoryBudgetPropertiesEXT) == 272);

using PFN_void = void (*)();
struct VkApi {  // filled from vulkan-1.dll, or with fakes in the self-test
    PFN_void (*GetInstanceProcAddr)(VkInstance, const char*) = nullptr;
    VkResult (*EnumerateInstanceVersion)(uint32_t*) = nullptr;
    VkResult (*CreateInstance)(const VkInstanceCreateInfo*, const void*, VkInstance*) = nullptr;
    void (*DestroyInstance)(VkInstance, const void*) = nullptr;
    VkResult (*EnumeratePhysicalDevices)(VkInstance, uint32_t*, VkPhysicalDevice*) = nullptr;
    VkResult (*EnumerateDeviceExtensionProperties)(VkPhysicalDevice, const char*, uint32_t*, VkExtensionProperties*) = nullptr;
    void (*GetPhysicalDeviceProperties)(VkPhysicalDevice, VkPhysicalDeviceProperties*) = nullptr;
    void (*GetPhysicalDeviceProperties2)(VkPhysicalDevice, VkPhysicalDeviceProperties2*) = nullptr;
    void (*GetPhysicalDeviceMemoryProperties2)(VkPhysicalDevice, VkPhysicalDeviceMemoryProperties2*) = nullptr;
};
