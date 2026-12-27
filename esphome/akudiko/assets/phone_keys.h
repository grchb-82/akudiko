#pragma once
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

// Recognising iPhones. They change their Bluetooth address every few minutes; only with the
// identity key (IRK) of a phone its addresses can be told from those of all others. The keys
// come from the integration, are kept in memory only and never appear in a log or on the display.
namespace akudiko_phone {
constexpr size_t key_size = 16, id_length = 4, entry_size = id_length + key_size;
using Key = std::array<uint8_t, key_size>;  // most significant byte first

inline void wipe(void *data, size_t size) {
  volatile uint8_t *bytes = static_cast<uint8_t *>(data);
  while (size--) *bytes++ = 0;
}
// Address that can be resolved with a key: its two highest bits are 01.
inline bool resolvable(uint64_t address) { return (address >> 46) == 1; }

// "Cipher" encrypts one block with AES-128: load(key), encrypt(in, out), drop().
// The lower half of the address is the encrypted upper half (function "ah" of Bluetooth).
template<class Cipher> bool belongs(Cipher &cipher, uint64_t address) {
  uint8_t plain[key_size]{}, sealed[key_size]{};
  for (int i = 0; i < 3; ++i) plain[13 + i] = uint8_t(address >> (40 - 8 * i));
  if (!resolvable(address) || !cipher.encrypt(plain, sealed)) return false;
  return (uint32_t(sealed[13]) << 16 | uint32_t(sealed[14]) << 8 | sealed[15]) == (address & 0xFFFFFF);
}

template<class Cipher> class Keys {
 public:
  // IDs of the registered phones; keys of all others are destroyed.
  void keep(const std::vector<std::string> &ids) {
    phones_.erase(std::remove_if(phones_.begin(), phones_.end(),
                                 [&](Phone &phone) {
                                   if (std::find(ids.begin(), ids.end(), phone.id) != ids.end()) return false;
                                   phone.cipher.drop();
                                   return true;
                                 }),
                  phones_.end());
    wanted_ = ids;
  }
  // Complete list of the integration: ID and key of every phone. Unregistered ones are ignored.
  bool load(const std::string &version, const uint8_t *data, size_t size) {
    for (auto &phone : phones_) phone.cipher.drop();
    phones_.clear();
    version_.clear();
    if (data == nullptr || size == 0 || size % entry_size != 0) return false;
    for (size_t at = 0; at < size; at += entry_size) {
      Phone phone{std::string(reinterpret_cast<const char *>(data + at), id_length), {}};
      if (std::find(wanted_.begin(), wanted_.end(), phone.id) == wanted_.end()) continue;
      Key key;
      std::memcpy(key.data(), data + at + id_length, key_size);
      if (phone.cipher.load(key.data())) phones_.push_back(phone);
      wipe(key.data(), key_size);
    }
    version_ = version;
    return complete();
  }
  bool complete() const { return phones_.size() == wanted_.size(); }
  // What the integration is told: it sends the keys again while they are missing.
  std::string state() const { return wanted_.empty() ? "keine" : complete() ? version_ : "fehlen"; }
  // ID of the registered phone that uses an address at the moment.
  const std::string *find(uint64_t address) {
    if (!resolvable(address)) return nullptr;
    for (auto &phone : phones_)
      if (belongs(phone.cipher, address)) return &phone.id;
    return nullptr;
  }

 private:
  struct Phone {
    std::string id;
    Cipher cipher;
  };
  std::vector<Phone> phones_;
  std::vector<std::string> wanted_;
  std::string version_;
};
}  // namespace akudiko_phone
