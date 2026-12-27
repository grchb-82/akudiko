#pragma once
#include <psa/crypto.h>
#include "phone_keys.h"

// AES-128 for single blocks, see phone_keys.h. The key is kept by the crypto library.
namespace akudiko_phone {
#ifndef PSA_WANT_ALG_ECB_NO_PADDING
#error "The crypto library was built without AES-ECB"
#endif

class BlockCipher {
 public:
  bool load(const uint8_t *key) {
    drop();
    if (psa_crypto_init() != PSA_SUCCESS) return false;
    psa_key_attributes_t attributes = PSA_KEY_ATTRIBUTES_INIT;
    psa_set_key_usage_flags(&attributes, PSA_KEY_USAGE_ENCRYPT);
    psa_set_key_algorithm(&attributes, PSA_ALG_ECB_NO_PADDING);
    psa_set_key_type(&attributes, PSA_KEY_TYPE_AES);
    psa_set_key_bits(&attributes, 128);
    loaded_ = psa_import_key(&attributes, key, key_size, &key_) == PSA_SUCCESS;
    return loaded_;
  }
  bool encrypt(const uint8_t *in, uint8_t *out) {
    size_t written = 0;
    return loaded_ && psa_cipher_encrypt(key_, PSA_ALG_ECB_NO_PADDING, in, key_size, out, key_size, &written) == PSA_SUCCESS &&
           written == key_size;
  }
  void drop() {
    if (loaded_) psa_destroy_key(key_);
    loaded_ = false;
  }

 private:
  psa_key_id_t key_{};
  bool loaded_{false};
};

inline Keys<BlockCipher> keys;
}  // namespace akudiko_phone
