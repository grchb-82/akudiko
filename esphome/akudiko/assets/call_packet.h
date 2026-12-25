#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include "call.h"

// Layout of a call packet: 8 bytes header, encrypted payload, authentication tag.
// The header is authenticated; role and counter form the nonce, so that no nonce
// repeats within one call key. Old or repeated packets are rejected.
namespace akudiko_call {

constexpr size_t header_size = 8, tag_size = 16, nonce_size = 12;
constexpr size_t frame_size = 640;  // 20 ms of 16 kHz mono speech
constexpr size_t packet_size = header_size + frame_size + tag_size;

// Cipher: seal(nonce, header, plain, size, out) and open(nonce, header, sealed, size, out);
// both return false on failure and work with a tag of tag_size bytes.
template<class Cipher> class Codec {
 public:
  explicit Codec(Cipher &cipher) : cipher_(cipher) {}

  void reset(bool caller) {
    role_ = caller ? 1 : 2;
    sent_ = received_ = 0;
  }

  // Returns the size of the packet written to out (packet_size bytes), 0 on failure.
  size_t encode(Type type, const uint8_t *payload, size_t size, uint8_t *out) {
    if (size > frame_size || sent_ == UINT32_MAX) return 0;
    const uint32_t count = ++sent_;
    const uint8_t header[header_size] = {'A', 'K', static_cast<uint8_t>(type), role_,
                                         uint8_t(count >> 24), uint8_t(count >> 16), uint8_t(count >> 8), uint8_t(count)};
    std::memcpy(out, header, header_size);
    uint8_t nonce[nonce_size];
    make_nonce(header, nonce);
    if (!cipher_.seal(nonce, header, payload, size, out + header_size)) return 0;
    return header_size + size + tag_size;
  }

  // Writes the payload to out (frame_size bytes). False for anything not genuine.
  bool decode(const uint8_t *packet, size_t length, Type &type, uint8_t *out, size_t &size) {
    if (length < header_size + tag_size || length > packet_size) return false;
    if (packet[0] != 'A' || packet[1] != 'K' || packet[3] != (role_ == 1 ? 2 : 1)) return false;
    if (packet[2] < uint8_t(Type::waiting) || packet[2] > uint8_t(Type::end)) return false;
    const uint32_t count = uint32_t(packet[4]) << 24 | uint32_t(packet[5]) << 16 |
                           uint32_t(packet[6]) << 8 | uint32_t(packet[7]);
    if (count <= received_) return false;
    uint8_t nonce[nonce_size];
    make_nonce(packet, nonce);
    size = length - header_size - tag_size;
    if (!cipher_.open(nonce, packet, packet + header_size, length - header_size, out)) return false;
    received_ = count;
    type = static_cast<Type>(packet[2]);
    return true;
  }

 private:
  static void make_nonce(const uint8_t *header, uint8_t *nonce) {
    std::memset(nonce, 0, nonce_size);
    nonce[0] = header[3];
    std::memcpy(nonce + 8, header + 4, 4);
  }

  Cipher &cipher_;
  uint8_t role_{1};
  uint32_t sent_{0}, received_{0};
};

// 32 hexadecimal digits to the 16 bytes of a key.
inline bool parse_key(const std::string &text, uint8_t *key) {
  if (text.size() != 32) return false;
  for (size_t i = 0; i < 32; ++i) {
    const char c = text[i];
    const int value = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
    if (value < 0) return false;
    key[i / 2] = i % 2 ? uint8_t(key[i / 2] | value) : uint8_t(value << 4);
  }
  return true;
}

}  // namespace akudiko_call
