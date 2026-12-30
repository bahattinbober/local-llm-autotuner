"""Read-only GPU temperature, clock and power through the AMD driver's own library.

Sensor numbers come from ADL_PMLOG_SENSORS in AMD's public ADL SDK header
(GPUOpen-LibrariesAndSDKs/display-library, adl_defines.h). Nothing here can change a
GPU setting. A sensor that is missing or unsupported is None, never zero.
"""

import ctypes

SENSORS = {"gpu_clock_mhz": 1, "mem_clock_mhz": 2, "gpu_temp_c": 8, "mem_temp_c": 9,
           "hotspot_temp_c": 27, "asic_power_w": 23, "board_power_w": 73}


class _Sensor(ctypes.Structure):
    _fields_ = [("supported", ctypes.c_int), ("value", ctypes.c_int)]


class _Output(ctypes.Structure):
    _fields_ = [("size", ctypes.c_int), ("sensors", _Sensor * 256)]


class GpuSensors:
    def __init__(self):
        self.error, self._adapter = None, None
        self._buffers = []
        allocate_type = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int)

        def allocate(size):
            self._buffers.append(ctypes.create_string_buffer(size))
            return ctypes.addressof(self._buffers[-1])

        self._allocate, self._context = allocate_type(allocate), ctypes.c_void_p()
        try:
            self._adl = ctypes.WinDLL("atiadlxx.dll")
            self._query = self._adl.ADL2_New_QueryPMLogData_Get
            self._query.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(_Output)]
            create = self._adl.ADL2_Main_Control_Create
            create.argtypes = [allocate_type, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
            code = create(self._allocate, 1, ctypes.byref(self._context))
        except (OSError, AttributeError) as error:
            self.error = f"AMD driver library unavailable: {error}"
            return
        if code != 0:
            self.error = f"ADL2_Main_Control_Create returned {code}"
            return
        # A display adapter index without a working GPU sensor block fails the query.
        self._adapter = next((i for i in range(16) if (self._raw(i) or {}).get("gpu_clock_mhz") is not None), None)
        if self._adapter is None:
            self.error = "no adapter reported a GPU clock"

    def _raw(self, adapter):
        output = _Output(size=ctypes.sizeof(_Output))
        if self._query(self._context, adapter, ctypes.byref(output)) != 0:
            return None
        return {name: output.sensors[i].value if output.sensors[i].supported else None for name, i in SENSORS.items()}

    def read(self):
        values = self._raw(self._adapter) if self._adapter is not None else None
        return values or dict.fromkeys(SENSORS)


if __name__ == "__main__":
    sensors = GpuSensors()
    print(sensors.error or "ok", sensors.read())
