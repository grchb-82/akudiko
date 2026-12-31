#pragma once
#ifdef ESP_PLATFORM
#include <esp_heap_caps.h>
#include <lwip/sockets.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
#endif
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <string>
#include "call_packet.h"

// One encrypted exchange with the integration: a recording or the key of a phone is sent and
// answered with one byte, or the model of the wake word, a filtered recording, the keys of
// the registered phones, a picture of a camera or the sound of the doorbell are fetched. The pattern
// of the doorbell travels both ways. Home Assistant passes address and key through the encrypted
// ESPHome connection. The main loop never waits for the network.
//
// Request: 'A','K', kind, person, size (4 bytes) | nonce | encrypted content | tag
// Answer:  nonce | encrypted content | tag, bound to the nonce of the request
namespace akudiko_transfer {
using akudiko_call::header_size, akudiko_call::nonce_size, akudiko_call::tag_size;
constexpr uint8_t model = 'M', sample = 'S', comparison = 'C', playback = 'P', phone = 'I', phone_keys = 'K',
                  picture = 'B', camera = 'V', doorbell = 'D', pattern = 'H';
constexpr uint32_t patience_ms = 10000;

// Large buffers belong into the external memory.
class Buffer {
 public:
  ~Buffer() { release(); }
  Buffer() = default;
  Buffer(const Buffer &) = delete;
  Buffer &operator=(const Buffer &) = delete;
  bool reserve(size_t size) {
    release();
#ifdef ESP_PLATFORM
    data_ = static_cast<uint8_t *>(heap_caps_malloc(size, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
#else
    data_ = static_cast<uint8_t *>(std::malloc(size));
#endif
    size_ = data_ ? size : 0;
    return data_ != nullptr;
  }
  void release() {
    if (data_) std::memset(data_, 0, size_);
    // Without this the compiler would leave out the line above.
    asm volatile("" : : "r"(data_) : "memory");
    std::free(data_);
    data_ = nullptr;
    size_ = 0;
  }
  uint8_t *data() { return data_; }
  size_t size() const { return size_; }

 private:
  uint8_t *data_{nullptr};
  size_t size_{0};
};

struct Target {
  std::string host, key;
  uint16_t port{0};
};

enum class State { idle, busy, done, failed };

// "Cipher" is BulkAesGcm of bulk_cipher.h; "random" fills a buffer with random bytes.
template<class Cipher> class Exchange {
 public:
  State state() const { return state_; }
  bool busy() const { return state_ == State::busy; }
  // Content of the answer; valid until the next exchange.
  const uint8_t *answer() { return plain_.data(); }
  size_t answer_size() const { return expected_; }
  // Why the last exchange has failed, for the log.
  const char *problem() const { return problem_; }

  template<class Random>
  bool begin(const Target &target, uint8_t kind, uint8_t person, const uint8_t *content, size_t size,
             size_t expected, uint32_t now, Random random) {
    close();
    state_ = State::failed;
    problem_ = "encryption or memory";
    uint8_t key[16];
    if (!akudiko_call::parse_key(target.key, key)) return false;
    const bool loaded = cipher_.load(key);
    std::memset(key, 0, sizeof(key));
    if (!loaded || !out_.reserve(header_size + nonce_size + size + tag_size) ||
        !in_.reserve(nonce_size + expected + tag_size) || !plain_.reserve(expected)) return give_up();
    const uint8_t header[header_size] = {'A', 'K', kind, person, uint8_t(size >> 24), uint8_t(size >> 16),
                                         uint8_t(size >> 8), uint8_t(size)};
    uint8_t *out = out_.data();
    std::memcpy(out, header, header_size);
    random(out + header_size, nonce_size);
    std::memcpy(binding_, out + header_size, sizeof(binding_));
    if (!cipher_.seal(out + header_size, header, content, size, out + header_size + nonce_size)) return give_up();

    problem_ = "no connection to Home Assistant";
    sockaddr_in address{};
    address.sin_family = AF_INET;
    address.sin_port = htons(target.port);
    if (inet_pton(AF_INET, target.host.c_str(), &address.sin_addr) != 1) return give_up();
    socket_ = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (socket_ < 0 || ::fcntl(socket_, F_SETFL, O_NONBLOCK) != 0) return give_up();
    if (::connect(socket_, reinterpret_cast<sockaddr *>(&address), sizeof(address)) != 0 && errno != EINPROGRESS)
      return give_up();
    expected_ = expected;
    sent_ = received_ = 0;
    connected_ = false;
    started_ = now;
    state_ = State::busy;
    return true;
  }

  // Called regularly by the main loop.
  void tick(uint32_t now) {
    if (!busy()) return;
    if (now - started_ >= patience_ms) {
      if (connected_) problem_ = "no answer in time";
      give_up();
      return;
    }
    if (!connected_ && !(connected_ = writable())) return;
    problem_ = "refused by Home Assistant";
    if (sent_ < out_.size()) {
      const int count = ::send(socket_, out_.data() + sent_, std::min<size_t>(out_.size() - sent_, 4096), 0);
      if (count > 0) sent_ += count;
      else if (count < 0 && errno != EAGAIN && errno != EWOULDBLOCK) give_up();
      return;
    }
    // Take what has arrived; a picture needs many parts.
    for (int part = 0; part < 8 && received_ < in_.size(); ++part) {
      const int count = ::recv(socket_, in_.data() + received_, std::min<size_t>(in_.size() - received_, 4096), 0);
      if (count == 0 || (count < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) {
        give_up();
        return;
      }
      if (count < 0) break;
      received_ += count;
    }
    if (received_ < in_.size()) return;
    const bool genuine = cipher_.open(in_.data(), binding_, in_.data() + nonce_size, in_.size() - nonce_size, plain_.data());
    disconnect();
    if (!genuine) problem_ = "answer not genuine";
    state_ = genuine ? State::done : State::failed;
  }

  // Forget everything, also the content of the answer.
  void close() {
    disconnect();
    plain_.release();
    state_ = State::idle;
  }

 private:
  bool writable() {
    fd_set write, error;
    FD_ZERO(&write);
    FD_ZERO(&error);
    FD_SET(socket_, &write);
    FD_SET(socket_, &error);
    timeval none{};
    if (::select(socket_ + 1, nullptr, &write, &error, &none) <= 0) return false;
    int problem = 0;
    socklen_t length = sizeof(problem);
    if (::getsockopt(socket_, SOL_SOCKET, SO_ERROR, &problem, &length) == 0 && problem == 0) return true;
    give_up();
    return false;
  }
  bool give_up() {
    disconnect();
    plain_.release();
    state_ = State::failed;
    return false;
  }
  void disconnect() {
    if (socket_ >= 0) ::close(socket_);
    socket_ = -1;
    cipher_.drop();
    out_.release();
    in_.release();
  }

  Cipher cipher_;
  Buffer out_, in_, plain_;
  uint8_t binding_[header_size]{};
  int socket_{-1};
  size_t expected_{0}, sent_{0}, received_{0};
  uint32_t started_{0};
  bool connected_{false};
  const char *problem_{""};
  State state_{State::idle};
};
}  // namespace akudiko_transfer
