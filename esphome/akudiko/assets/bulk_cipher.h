#pragma once
#include <algorithm>
#include "call_link.h"

// AES-GCM for recordings and models. The library copies input and output of every step
// into the small internal memory, so they are handed over in pieces. The result is the
// same as that of AesGcm, which encrypts the short packets of a call in one step.
namespace akudiko_transfer {
using akudiko_call::header_size, akudiko_call::nonce_size, akudiko_call::tag_size;

class BulkAesGcm : public akudiko_call::AesGcm {
 public:
  bool seal(const uint8_t *nonce, const uint8_t *header, const uint8_t *plain, size_t size, uint8_t *out) {
    Operation operation;
    size_t written = 0, tag = 0;
    return loaded_ && psa_aead_encrypt_setup(&operation.handle, key_, PSA_ALG_GCM) == PSA_SUCCESS &&
           operation.run(nonce, header, plain, size, out) &&
           psa_aead_finish(&operation.handle, nullptr, 0, &written, out + size, tag_size, &tag) == PSA_SUCCESS &&
           written == 0 && tag == tag_size;
  }
  // The content of "out" counts only if the result is true.
  bool open(const uint8_t *nonce, const uint8_t *header, const uint8_t *sealed, size_t size, uint8_t *out) {
    if (size < tag_size) return false;
    size -= tag_size;
    Operation operation;
    size_t written = 0;
    return loaded_ && psa_aead_decrypt_setup(&operation.handle, key_, PSA_ALG_GCM) == PSA_SUCCESS &&
           operation.run(nonce, header, sealed, size, out) &&
           psa_aead_verify(&operation.handle, nullptr, 0, &written, sealed + size, tag_size) == PSA_SUCCESS &&
           written == 0;
  }

 private:
  static constexpr size_t piece = 2048;

  struct Operation {
    psa_aead_operation_t handle = PSA_AEAD_OPERATION_INIT;
    ~Operation() { psa_aead_abort(&handle); }

    bool run(const uint8_t *nonce, const uint8_t *header, const uint8_t *in, size_t size, uint8_t *out) {
      if (psa_aead_set_lengths(&handle, header_size, size) != PSA_SUCCESS ||
          psa_aead_set_nonce(&handle, nonce, nonce_size) != PSA_SUCCESS ||
          psa_aead_update_ad(&handle, header, header_size) != PSA_SUCCESS) return false;
      for (size_t done = 0; done < size;) {
        const size_t count = std::min(piece, size - done);
        size_t written = 0;
        // All pieces but the last are whole blocks, so each comes back completely.
        if (psa_aead_update(&handle, in + done, count, out + done, count, &written) != PSA_SUCCESS || written != count)
          return false;
        done += count;
      }
      return true;
    }
  };
};
}  // namespace akudiko_transfer
