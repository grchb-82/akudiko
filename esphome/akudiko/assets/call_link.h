#pragma once
#include <lwip/sockets.h>
#include <psa/crypto.h>
#include <string>
#include "call_log.h"
#include "call_packet.h"

// Encrypted UDP connection to the other AKUDIKO. The socket exists only during a
// call, packets of other addresses are ignored and the key is destroyed afterwards.
namespace akudiko_call {

constexpr uint16_t port = 6060;

class AesGcm {
 public:
  bool load(const uint8_t *key) {
    drop();
    if (psa_crypto_init() != PSA_SUCCESS) return false;
    psa_key_attributes_t attributes = PSA_KEY_ATTRIBUTES_INIT;
    psa_set_key_usage_flags(&attributes, PSA_KEY_USAGE_ENCRYPT | PSA_KEY_USAGE_DECRYPT);
    psa_set_key_algorithm(&attributes, PSA_ALG_GCM);
    psa_set_key_type(&attributes, PSA_KEY_TYPE_AES);
    psa_set_key_bits(&attributes, 128);
    loaded_ = psa_import_key(&attributes, key, 16, &key_) == PSA_SUCCESS;
    return loaded_;
  }
  void drop() {
    if (loaded_) psa_destroy_key(key_);
    loaded_ = false;
  }
  bool seal(const uint8_t *nonce, const uint8_t *header, const uint8_t *plain, size_t size, uint8_t *out) {
    size_t written = 0;
    return loaded_ && psa_aead_encrypt(key_, PSA_ALG_GCM, nonce, nonce_size, header, header_size, plain, size,
                                       out, size + tag_size, &written) == PSA_SUCCESS && written == size + tag_size;
  }
  bool open(const uint8_t *nonce, const uint8_t *header, const uint8_t *sealed, size_t size, uint8_t *out) {
    size_t written = 0;
    return loaded_ && psa_aead_decrypt(key_, PSA_ALG_GCM, nonce, nonce_size, header, header_size, sealed, size,
                                       out, size - tag_size, &written) == PSA_SUCCESS;
  }

 protected:
  psa_key_id_t key_{};
  bool loaded_{false};
};

class Link {
 public:
  Counters counters;  // packets of the current or last call

  bool is_open() const { return socket_ >= 0; }

  bool open(const std::string &peer, const std::string &key, bool caller) {
    close();
    uint8_t bytes[16];
    peer_ = {};
    peer_.sin_family = AF_INET;
    peer_.sin_port = htons(port);
    if (!parse_key(key, bytes) || inet_pton(AF_INET, peer.c_str(), &peer_.sin_addr) != 1) return false;
    const bool loaded = cipher_.load(bytes);
    volatile uint8_t *wipe = bytes;
    for (size_t i = 0; i < sizeof(bytes); ++i) wipe[i] = 0;
    if (!loaded) return false;
    codec_.reset(caller);
    counters = {};
    socket_ = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    sockaddr_in local{};
    local.sin_family = AF_INET;
    local.sin_port = htons(port);
    local.sin_addr.s_addr = htonl(INADDR_ANY);
    if (socket_ < 0 || ::bind(socket_, reinterpret_cast<sockaddr *>(&local), sizeof(local)) != 0 ||
        ::fcntl(socket_, F_SETFL, O_NONBLOCK) != 0) {
      close();
      return false;
    }
    return true;
  }

  void send(Type type, const uint8_t *payload, size_t size) {
    if (!is_open()) return;
    const size_t length = codec_.encode(type, payload, size, out_);
    const bool sent = length && ::sendto(socket_, out_, length, 0, reinterpret_cast<const sockaddr *>(&peer_),
                                         sizeof(peer_)) == static_cast<int>(length);
    ++(sent ? counters.sent : counters.unsent);
  }

  // Sends the reason of the end several times, as packets can get lost.
  void send_end(Reason reason) {
    const uint8_t value = static_cast<uint8_t>(reason);
    for (int i = 0; i < 3; ++i) send(Type::end, &value, 1);
  }

  // One genuine packet of the peer; false if none is waiting.
  bool receive(Type &type, uint8_t *payload, size_t &size) {
    for (int attempts = 0; is_open() && attempts < 8; ++attempts) {
      sockaddr_in from{};
      socklen_t length = sizeof(from);
      const int got = ::recvfrom(socket_, in_, sizeof(in_), 0, reinterpret_cast<sockaddr *>(&from), &length);
      if (got <= 0) return false;
      if (from.sin_addr.s_addr == peer_.sin_addr.s_addr && codec_.decode(in_, got, type, payload, size)) {
        ++counters.received;
        return true;
      }
      ++counters.rejected;
    }
    return false;
  }

  void close() {
    if (socket_ >= 0) ::close(socket_);
    socket_ = -1;
    cipher_.drop();
  }

 private:
  AesGcm cipher_;
  Codec<AesGcm> codec_{cipher_};
  sockaddr_in peer_{};
  int socket_{-1};
  uint8_t in_[packet_size]{}, out_[packet_size]{};
};

inline Link connection;

}  // namespace akudiko_call
