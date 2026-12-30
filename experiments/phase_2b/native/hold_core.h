// Decision logic of the memory holder. The GPU is behind HoldBackend, so the self-test and
// --dry-run use the same rules without a GPU.
#pragma once
#include <algorithm>
#include <cstdint>
#include <optional>
#include <sstream>
#include <string>

constexpr uint64_t MIB = 1ull << 20, GIB = 1ull << 30;
// Project hard limits. Arguments can only make them stricter.
constexpr uint64_t HARD_TOTAL = 6656 * MIB, HARD_HOLD = 4 * GIB, HARD_STEP = 256 * MIB, HARD_MIN_RAM = 2 * GIB;
constexpr unsigned HARD_LIFETIME_S = 600, HEARTBEAT_S = 15;

struct HoldLimits {
    uint64_t total = 6 * GIB, hold = HARD_HOLD, min_ram = HARD_MIN_RAM;
    unsigned lifetime_s = 300;
    bool valid() const {
        return total && total <= HARD_TOTAL && hold && hold <= HARD_HOLD && min_ram >= HARD_MIN_RAM && lifetime_s && lifetime_s <= HARD_LIFETIME_S;
    }
};

struct HoldBackend {
    virtual ~HoldBackend() = default;
    virtual std::optional<uint64_t> free_ram() = 0;
    // Room left in this process's own OS budget, or nothing if it cannot be read.
    virtual std::optional<uint64_t> budget_room() = 0;
    virtual std::string allocate(uint64_t bytes) = 0;  // empty on success
    virtual uint64_t release_last() = 0;               // bytes of the newest block, 0 if none
};

class Holder {
public:
    Holder(HoldBackend& b, HoldLimits l) : backend(b), limits(l) {}
    ~Holder() { release_all(); }

    // Commands: "grow <bytes> <adapter bytes in use>", "shrink <bytes>", "ping", "quit".
    // Any problem releases everything and ends the session. There is no retry.
    std::string handle(const std::string& line) {
        std::istringstream in(line);
        std::string op, extra;
        in >> op;
        if (ended) return reply("ended", "session already ended");
        if (op == "ping") return reply("ok", "");
        if (op == "quit") { release_all(); ended = true; return reply("released", ""); }
        int64_t bytes = 0, used = 0;
        if (op == "shrink") {
            if (!(in >> bytes) || in >> extra || bytes <= 0) return stop("malformed command");
            for (uint64_t freed = 0; freed < uint64_t(bytes) && held;) { uint64_t n = backend.release_last(); if (!n) break; freed += n; held -= n; }
            return reply("ok", "");
        }
        if (op != "grow" || !(in >> bytes) || bytes <= 0) return stop("malformed command");
        if (!(in >> used) || in >> extra || used <= 0) return stop("no adapter telemetry");
        return grow(uint64_t(bytes), uint64_t(used));
    }

    uint64_t held_bytes() const { return held; }
    bool is_ended() const { return ended; }

private:
    std::string grow(uint64_t bytes, uint64_t used) {
        if (!baseline) baseline = used;
        if (bytes > HARD_STEP || bytes % (64 * 1024)) return stop("step too large or not aligned");
        if (held + bytes > limits.hold) return stop("hold limit");
        // The second term protects against a counter that has not caught up with our own blocks.
        if (std::max(used, *baseline + held) + bytes > limits.total) return stop("total dedicated memory limit");
        auto ram = backend.free_ram();
        if (!ram) return stop("no RAM telemetry");
        if (*ram < limits.min_ram + bytes) return stop("free RAM limit");  // a spill would land in RAM
        auto room = backend.budget_room();
        if (!room) return stop("no OS budget telemetry");
        if (*room < bytes) return stop("own OS budget reached");
        if (auto error = backend.allocate(bytes); !error.empty()) return stop("allocation failed: " + error);
        held += bytes;
        return reply("ok", "");
    }
    std::string stop(const std::string& reason) { release_all(); ended = true; return reply("stopped", reason); }
    void release_all() { while (backend.release_last()) {} held = 0; }
    std::string reply(const std::string& status, const std::string& reason) const {
        std::ostringstream s;  // "requested" is what we asked for, not proof of residency
        s << "{\"status\":\"" << status << "\",\"reason\":\"" << reason << "\",\"requested_bytes_held\":" << held << "}";
        return s.str();
    }
    HoldBackend& backend;
    HoldLimits limits;
    std::optional<uint64_t> baseline;
    uint64_t held = 0;
    bool ended = false;
};
