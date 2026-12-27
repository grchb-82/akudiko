#pragma once

// Beacons registered centrally in Home Assistant. The integration sends the
// complete list as "id=AABBCCDDEEFF;id=I0123456789ABCDEF;...": a MAC address, or
// "I" and the key of an iBeacon (see ibeacon_key), or only "P" for an iPhone, which is
// recognised with the help of phone_keys.h. Every other device is ignored:
// it is neither stored, logged nor reported. Main loop only.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace akudiko_beacon {
constexpr size_t max_beacons = 10;
constexpr size_t id_length = 4;
constexpr size_t mac_length = 12;
constexpr size_t ibeacon_key_length = 16;
constexpr size_t ibeacon_payload_length = 20;  // UUID, major and minor
constexpr uint32_t fresh_ms = 40000;

enum class Kind { mac, ibeacon, phone };

struct Beacon {
  std::string id;
  Kind kind{Kind::mac};
  uint64_t key{0};          // MAC address or iBeacon key; 0 for a phone
  int32_t scan_sum{0};      // running scan
  uint32_t scan_count{0};
  float rssi{NAN};          // mean of the last scan that received this beacon
  uint32_t received_ms{0};
};

inline int hex_digit(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// FNV-1a over UUID, major and minor as transmitted. Must match beacons.py.
inline uint64_t ibeacon_key(const uint8_t *payload) {
  uint64_t hash = 0xCBF29CE484222325ULL;
  for (size_t i = 0; i < ibeacon_payload_length; ++i) hash = (hash ^ payload[i]) * 0x100000001B3ULL;
  return hash;
}

class Registry {
 public:
  // Replaces the list atomically. A malformed list clears the registry, so a
  // revoked beacon can never remain active because of a transmission error.
  bool configure(const std::string &list) {
    clear();
    size_t position = 0;
    while (position < list.size()) {
      const size_t end = std::min(list.find(';', position), list.size());
      if (!add(list.substr(position, end - position))) {
        clear();
        return false;
      }
      position = end + 1;
    }
    return true;
  }
  void clear() {
    count_ = 0;
    beacons_ = {};
  }
  bool empty() const { return count_ == 0; }
  size_t size() const { return count_; }
  std::vector<std::string> phones() const {
    std::vector<std::string> ids;
    for (size_t i = 0; i < count_; ++i)
      if (beacons_[i].kind == Kind::phone) ids.push_back(beacons_[i].id);
    return ids;
  }

  void begin_scan() {
    for (auto &beacon : beacons_) {
      beacon.scan_sum = 0;
      beacon.scan_count = 0;
    }
  }
  void sample(uint64_t address, int rssi) {
    record([&](const Beacon &beacon) { return beacon.kind == Kind::mac && beacon.key == address; }, rssi);
  }
  void sample_phone(const std::string &id, int rssi) {
    record([&](const Beacon &beacon) { return beacon.kind == Kind::phone && beacon.id == id; }, rssi);
  }
  // Apple manufacturer data without the company ID: 02 15, UUID, major, minor, power.
  void sample_manufacturer_data(const uint8_t *data, size_t size, int rssi) {
    if (data == nullptr || size < 2 + ibeacon_payload_length || data[0] != 0x02 || data[1] != 0x15) return;
    const uint64_t key = ibeacon_key(data + 2);
    record([&](const Beacon &beacon) { return beacon.kind == Kind::ibeacon && beacon.key == key; }, rssi);
  }
  // Returns "sequence|id=-67.3;id=-71.0", or an empty string if no registered
  // beacon was received. The sequence makes equal measurements distinguishable.
  std::string finish_scan(uint32_t now) {
    std::string values;
    for (size_t i = 0; i < count_; ++i) {
      auto &beacon = beacons_[i];
      if (beacon.scan_count == 0) continue;
      beacon.rssi = float(beacon.scan_sum) / float(beacon.scan_count);
      beacon.received_ms = now;
      char entry[24];
      std::snprintf(entry, sizeof(entry), "%s%s=%.1f", values.empty() ? "" : ";",
                    beacon.id.c_str(), beacon.rssi);
      values += entry;
    }
    begin_scan();
    if (values.empty()) return {};
    sequence_ = (sequence_ + 1) % 1000;
    return std::to_string(sequence_) + "|" + values;
  }
  // Strongest recently received beacon for the local display.
  const Beacon *nearest(uint32_t now) const {
    const Beacon *best = nullptr;
    for (size_t i = 0; i < count_; ++i) {
      const auto &beacon = beacons_[i];
      if (!std::isfinite(beacon.rssi) || now - beacon.received_ms > fresh_ms) continue;
      if (best == nullptr || beacon.rssi > best->rssi) best = &beacon;
    }
    return best;
  }

 private:
  template<class Match> void record(const Match &match, int rssi) {
    if (rssi < -127 || rssi > 0) return;
    for (size_t i = 0; i < count_; ++i) {
      if (!match(beacons_[i])) continue;
      beacons_[i].scan_sum += rssi;
      ++beacons_[i].scan_count;
      return;
    }
  }
  bool add(const std::string &entry) {
    if (count_ == max_beacons || entry.size() < id_length + 2 || entry[id_length] != '=') return false;
    const char mark = entry[id_length + 1];
    const Kind kind = mark == 'I' ? Kind::ibeacon : mark == 'P' ? Kind::phone : Kind::mac;
    const size_t start = id_length + (kind == Kind::mac ? 1 : 2);
    const size_t length = kind == Kind::mac ? mac_length : kind == Kind::ibeacon ? ibeacon_key_length : 0;
    if (entry.size() - start != length) return false;
    uint64_t key = 0;
    for (size_t i = start; i < entry.size(); ++i) {
      const int digit = hex_digit(entry[i]);
      if (digit < 0) return false;
      key = (key << 4) | uint64_t(digit);
    }
    if (key == 0 && kind != Kind::phone) return false;
    beacons_[count_].id = entry.substr(0, id_length);
    beacons_[count_].kind = kind;
    beacons_[count_].key = key;
    ++count_;
    return true;
  }

  std::array<Beacon, max_beacons> beacons_{};
  size_t count_{0};
  uint32_t sequence_{0};
};

inline Registry registry;
}  // namespace akudiko_beacon
