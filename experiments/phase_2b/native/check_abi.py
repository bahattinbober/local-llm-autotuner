"""Compare vk_min.h with the Khronos registry, field by field. Compiles only; runs nothing.

    python check_abi.py [path or URL of vk.xml]

The registry gives names, order and types; ctypes applies the platform's alignment rules.
The result becomes static_assert lines that the C++ compiler checks against vk_min.h.
"""

import ctypes
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ElementTree
from pathlib import Path

URL = "https://raw.githubusercontent.com/KhronosGroup/Vulkan-Docs/main/xml/vk.xml"
BASE = {"uint32_t": ctypes.c_uint32, "int32_t": ctypes.c_int32, "uint8_t": ctypes.c_uint8, "char": ctypes.c_char,
        "float": ctypes.c_float, "size_t": ctypes.c_size_t, "uint64_t": ctypes.c_uint64, "VkDeviceSize": ctypes.c_uint64, "VkBool32": ctypes.c_uint32}


class Registry:
    def __init__(self, text):
        self.root, self.made = ElementTree.fromstring(text), {}
        self.constants = {e.get("name"): int(e.get("value")) for e in self.root.iter("enum") if re.fullmatch(r"\d+", e.get("value") or "")}

    def type(self, name):
        if name in BASE:
            return BASE[name]
        node = self.root.find(f"./types/type[@name='{name}']")
        if node is not None and node.get("category") == "struct":
            return self.struct(name)
        kind = node.get("category") if node is not None else None
        if kind is None:
            kind = next((t.get("category") for t in self.root.iterfind("./types/type") if t.findtext("name") == name), None)
        return {"enum": ctypes.c_int32, "bitmask": ctypes.c_uint32, "handle": ctypes.c_void_p}[kind]

    def struct(self, name):
        if name not in self.made:
            fields = []
            for m in self.root.findall(f"./types/type[@name='{name}']/member"):
                if m.get("api") == "vulkansc":
                    continue
                for comment in m.findall("comment"):
                    m.remove(comment)
                text = "".join(m.itertext())
                kind = ctypes.c_void_p if "*" in text else self.type(m.findtext("type"))
                for size in re.findall(r"\[(\w+)\]", text):
                    kind = kind * (int(size) if size.isdigit() else self.constants[size])
                fields.append((m.findtext("name"), kind))
            self.made[name] = type(name, (ctypes.Structure,), {"_fields_": fields})
        return self.made[name]

    def value(self, name):
        for scope in (*self.root.iter("feature"), *self.root.iter("extension"), *self.root.iter("enums")):
            for e in scope.iter("enum"):
                if e.get("name") == name and not e.get("alias"):
                    if e.get("value"):
                        return int(e.get("value"))
                    if e.get("bitpos"):
                        return 1 << int(e.get("bitpos"))
                    return 1000000000 + (int(e.get("extnumber") or scope.get("number")) - 1) * 1000 + int(e.get("offset"))
        raise KeyError(name)

    def prototype(self, name):
        node = next(c for c in self.root.iter("command") if c.findtext("proto/name") == name)
        params = [" ".join("".join(p.itertext()).split()) for p in node.findall("param") if p.get("api") != "vulkansc"]
        return f"{node.findtext('proto/type')} {name}({', '.join(params)})"


CONSTANTS = {
    "VK_STRUCTURE_TYPE_APPLICATION_INFO": "ST_APPLICATION_INFO",
    "VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO": "ST_INSTANCE_CREATE_INFO",
    "VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2": "ST_PROPERTIES_2",
    "VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2": "ST_MEMORY_PROPERTIES_2",
    "VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES": "ST_ID_PROPERTIES",
    "VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES": "ST_DRIVER_PROPERTIES",
    "VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT": "ST_MEMORY_BUDGET_EXT",
    "VK_MEMORY_HEAP_DEVICE_LOCAL_BIT": "HEAP_DEVICE_LOCAL",
    "VK_MEMORY_HEAP_MULTI_INSTANCE_BIT": "HEAP_MULTI_INSTANCE",
}
STRUCTS = """VkApplicationInfo VkInstanceCreateInfo VkExtensionProperties VkPhysicalDeviceProperties VkPhysicalDeviceProperties2
VkPhysicalDeviceIDProperties VkPhysicalDeviceDriverProperties VkMemoryType VkMemoryHeap VkPhysicalDeviceMemoryProperties
VkPhysicalDeviceMemoryProperties2 VkPhysicalDeviceMemoryBudgetPropertiesEXT""".split()


def compile_only(source):
    vswhere = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    root = subprocess.run([vswhere, "-latest", "-products", "*", "-property", "installationPath"], capture_output=True, text=True, check=True).stdout.strip()
    here = Path(__file__).resolve().parent
    return subprocess.run(f'"{root}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul 2>nul && cl /nologo /std:c++17 /Zs /I"{here}" "{source}"',
                          shell=True, capture_output=True, text=True, errors="replace")


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else URL
    text = urllib.request.urlopen(source, timeout=60).read() if source.startswith("http") else Path(source).read_bytes()
    registry, checks = Registry(text), []
    for name in STRUCTS:
        expected = registry.struct(name)
        checks.append(f"sizeof({name}) == {ctypes.sizeof(expected)}")
        for field, _ in expected._fields_:
            place = getattr(expected, field)
            checks.append(f"offsetof({name}, {field}) == {place.offset} && sizeof({name}::{field}) == {place.size}")
    checks += [f"{ours} == {registry.value(name)}" for name, ours in CONSTANTS.items()]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "abi.cpp"
        body = '#include "vk_min.h"\n' + "".join(f"static_assert({c});\n" for c in checks)
        path.write_text(body, "utf-8")
        done = compile_only(path)
        path.write_text(body + "static_assert(sizeof(VkMemoryHeap) == 12);\n", "utf-8")
        control = compile_only(path)  # a wrong statement must fail, otherwise the check proves nothing
    ok = done.returncode == 0 and control.returncode != 0 and any(code in control.stdout for code in ("C2338", "C2607"))
    print(f"{len(checks)} layout and constant checks: {'passed' if ok else 'FAILED'}")
    if not ok:
        print(done.stdout, done.stderr, "control:", control.stdout, control.stderr)
    print("Prototypes in the registry, for comparison with VkApi:")
    for name in re.findall(r"\(\*(\w+)\)\(", Path(__file__).with_name("vk_min.h").read_text("utf-8").split("struct VkApi")[1]):
        print("  ", registry.prototype("vk" + name))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
