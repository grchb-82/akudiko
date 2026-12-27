#pragma once
#include <atomic>
#include <cstring>
#include <string>
#include <esp_bt_defs.h>
#include <esp_gap_ble_api.h>
#include <esp_gatts_api.h>
#include <esp_heap_caps.h>
#include "esphome/components/esp32_ble/ble.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "phone_cipher.h"
#include "phone_enrolling.h"
#include "transfer.h"

// Pairing with a phone. For this time only, the device presents itself as a heart rate sensor,
// because iOS shows such devices in its Bluetooth settings. A value that may only be read over an
// encrypted connection and the request for encryption make the phone ask for the pairing. It then
// hands over its identity key. Afterwards the pairing is deleted on this side: otherwise the
// Bluetooth stack would replace the changing addresses of the phone before the search for beacons
// sees them.
//
// The callbacks run in the task of the Bluetooth stack; begin(), end() and tick() in the main loop.
namespace akudiko_phone {

class PhonePairing {
 public:
  Pairing state() const { return state_.load(); }
  bool running() const { return state() != Pairing::off || closing_; }

  bool begin(const std::string &name) {
    if (running()) return false;
    // Voice, display and Wi-Fi need the rest.
    if (heap_caps_get_free_size(MALLOC_CAP_INTERNAL) < least_memory ||
        heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) < least_block) {
      ESP_LOGW(tag, "Not enough memory for the pairing: %u bytes", unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)));
      return false;
    }
    remove_bonds();
    have_key_ = false;
    connected_ = false;
    gatts_if_ = ESP_GATT_IF_NONE;
    previous_ = esp_ble_gap_get_callback();
    state_ = Pairing::preparing;
    fill_advertisement(name);
    // The phone shall not take this device for one that it already knows.
    esp_bd_addr_t address;
    esphome::random_bytes(address, sizeof(address));
    address[0] |= 0xC0;
    esp_ble_auth_req_t bond = ESP_LE_AUTH_REQ_SC_BOND;
    esp_ble_io_cap_t no_input = ESP_IO_CAP_NONE;
    uint8_t wanted = ESP_BLE_ENC_KEY_MASK | ESP_BLE_ID_KEY_MASK;  // from the phone
    uint8_t given = ESP_BLE_ENC_KEY_MASK;                         // own identity stays unknown
    const bool ready = esp_ble_gap_register_callback(on_gap) == ESP_OK &&
                       esp_ble_gatts_register_callback(on_gatts) == ESP_OK &&
                       esp_ble_gap_set_device_name(name.c_str()) == ESP_OK &&
                       esp_ble_gap_set_rand_addr(address) == ESP_OK &&
                       esp_ble_gap_set_security_param(ESP_BLE_SM_AUTHEN_REQ_MODE, &bond, sizeof(bond)) == ESP_OK &&
                       esp_ble_gap_set_security_param(ESP_BLE_SM_IOCAP_MODE, &no_input, sizeof(no_input)) == ESP_OK &&
                       esp_ble_gap_set_security_param(ESP_BLE_SM_SET_INIT_KEY, &wanted, sizeof(wanted)) == ESP_OK &&
                       esp_ble_gap_set_security_param(ESP_BLE_SM_SET_RSP_KEY, &given, sizeof(given)) == ESP_OK &&
                       esp_ble_gatts_app_register(application) == ESP_OK;
    if (!ready) state_ = Pairing::failed;
    return true;
  }

  // Key of the phone, most significant byte first.
  bool key(Key &key) {
    if (state() != Pairing::paired || !have_key_) return false;
    // The stack hands it over in the order of transmission. The address of the connection
    // shows whether that is still so.
    Key turned;
    std::reverse_copy(key_.begin(), key_.end(), turned.begin());
    key = !resolves(turned) && resolves(key_) ? key_ : turned;
    wipe(turned.data(), turned.size());
    return std::any_of(key.begin(), key.end(), [](uint8_t byte) { return byte != 0; });
  }

  void end(uint32_t now) {
    if (state() == Pairing::off || closing_) return;
    closing_ = true;
    closing_since_ = now;
    disconnecting_ = false;
  }

  // Closes the connection, deletes the pairing and gives the antenna back.
  void tick(uint32_t now) {
    // A pairing can be left over if the power failed.
    if (!checked_ && esphome::esp32_ble::global_ble->is_active()) {
      checked_ = true;
      remove_bonds();
    }
    if (!closing_) return;
    const uint32_t passed = now - closing_since_;
    // The phone completes the pairing on its side first.
    if (passed < (state() == Pairing::paired ? 1500U : 0U)) return;
    if (!disconnecting_) {
      disconnecting_ = true;
      wipe(key_.data(), key_.size());
      esp_ble_gap_stop_advertising();
      if (connected_) esp_ble_gap_disconnect(peer_);
    }
    if (connected_ && passed < 5000) return;
    if (gatts_if_ != ESP_GATT_IF_NONE) esp_ble_gatts_app_unregister(gatts_if_);
    remove_bonds();
    esp_ble_gatts_register_callback(nullptr);
    if (previous_ != nullptr) esp_ble_gap_register_callback(previous_);
    char name[esphome::esp32_ble::ESP32BLE::DEVICE_NAME_BUFFER_SIZE];
    esp_ble_gap_set_device_name(esphome::esp32_ble::global_ble->device_name(name));
    ESP_LOGI(tag, "Pairing ended, least free memory since the start: %u bytes",
             unsigned(heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL)));
    connected_ = false;
    closing_ = false;
    state_ = Pairing::off;
  }

 private:
  static constexpr const char *tag = "akudiko_phone";
  static constexpr uint16_t application = 0x55, heart_rate = 0x180D, appearance = 0x0340;
  static constexpr size_t least_memory = 30000, least_block = 12000;

  static void on_gap(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t *param);
  static void on_gatts(esp_gatts_cb_event_t event, esp_gatt_if_t gatts_if, esp_ble_gatts_cb_param_t *param);

  // Flags, service, appearance and name; a name of 12 characters fits.
  void fill_advertisement(const std::string &name) {
    const uint8_t head[] = {2,    ESP_BLE_AD_TYPE_FLAG,       ESP_BLE_ADV_FLAG_GEN_DISC | ESP_BLE_ADV_FLAG_BREDR_NOT_SPT,
                            3,    ESP_BLE_AD_TYPE_16SRV_CMPL, uint8_t(heart_rate & 0xFF), uint8_t(heart_rate >> 8),
                            3,    ESP_BLE_AD_TYPE_APPEARANCE, uint8_t(appearance & 0xFF), uint8_t(appearance >> 8)};
    const size_t length = std::min(name.size(), sizeof(advertisement_) - sizeof(head) - 2);
    std::memcpy(advertisement_, head, sizeof(head));
    advertisement_[sizeof(head)] = uint8_t(length + 1);
    advertisement_[sizeof(head) + 1] = ESP_BLE_AD_TYPE_NAME_CMPL;
    std::memcpy(advertisement_ + sizeof(head) + 2, name.data(), length);
    advertisement_size_ = sizeof(head) + 2 + length;
  }

  bool resolves(const Key &key) {
    BlockCipher cipher;
    uint64_t address = 0;
    for (const uint8_t byte : peer_) address = address << 8 | byte;
    const bool result = cipher.load(key.data()) && belongs(cipher, address);
    cipher.drop();
    return result;
  }

  // AKUDIKO keeps no pairings, so every stored one is a leftover.
  static void remove_bonds() {
    int count = esp_ble_get_bond_device_num();
    if (count <= 0) return;
    std::vector<esp_ble_bond_dev_t> bonds(count);
    if (esp_ble_get_bond_device_list(&count, bonds.data()) == ESP_OK)
      for (int i = 0; i < count; ++i) esp_ble_remove_bond_device(bonds[i].bd_addr);
    wipe(bonds.data(), bonds.size() * sizeof(esp_ble_bond_dev_t));
  }

  void advertise() {
    esp_ble_adv_params_t params{};
    params.adv_int_min = 0xA0;  // 100 ms
    params.adv_int_max = 0xF0;
    params.adv_type = ADV_TYPE_IND;
    params.own_addr_type = BLE_ADDR_TYPE_RANDOM;
    params.channel_map = ADV_CHNL_ALL;
    params.adv_filter_policy = ADV_FILTER_ALLOW_SCAN_ANY_CON_ANY;
    if (esp_ble_gap_start_advertising(&params) != ESP_OK) state_ = Pairing::failed;
  }
  void require(bool success) {
    if (!success && state() == Pairing::preparing) state_ = Pairing::failed;
  }

  void gap(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t *param);
  void gatts(esp_gatts_cb_event_t event, esp_gatt_if_t gatts_if, esp_ble_gatts_cb_param_t *param);

  std::atomic<Pairing> state_{Pairing::off};
  std::atomic<bool> connected_{false}, have_key_{false};
  std::atomic<esp_gatt_if_t> gatts_if_{ESP_GATT_IF_NONE};
  Key key_{};                      // written before have_key_ is set
  esp_bd_addr_t peer_{};           // written before connected_ is set
  esp_gap_ble_cb_t previous_{nullptr};
  uint8_t advertisement_[31]{};
  size_t advertisement_size_{0};
  std::atomic<bool> closing_{false};
  bool disconnecting_{false}, checked_{false};
  uint32_t closing_since_{0};
};
inline PhonePairing pairing;

// Where the integration receives the key of a paired phone.
inline akudiko_transfer::Target target;
// Version of the keys that are being fetched.
inline std::string expected_version;

// ---- Service "heart rate" with a measurement and a protected value ----------------
namespace service {
inline uint16_t primary = ESP_GATT_UUID_PRI_SERVICE, declaration = ESP_GATT_UUID_CHAR_DECLARE,
                configuration = ESP_GATT_UUID_CHAR_CLIENT_CONFIG, uuid = 0x180D, measurement = ESP_GATT_HEART_RATE_MEAS,
                location = ESP_GATT_BODY_SENSOR_LOCATION;
inline uint8_t notify = ESP_GATT_CHAR_PROP_BIT_NOTIFY, read = ESP_GATT_CHAR_PROP_BIT_READ, off[2] = {0, 0}, none[2] = {0, 0},
               chest = 1;
constexpr uint16_t open = ESP_GATT_PERM_READ;

inline esp_gatts_attr_db_t row(uint16_t &type, uint16_t permission, uint16_t size, void *value) {
  return {{ESP_GATT_AUTO_RSP}, {ESP_UUID_LEN_16, reinterpret_cast<uint8_t *>(&type), permission, size, size,
                                static_cast<uint8_t *>(value)}};
}
inline const esp_gatts_attr_db_t table[] = {
    row(primary, open, sizeof(uuid), &uuid),
    row(declaration, open, 1, &notify),
    row(measurement, open, sizeof(none), none),
    row(configuration, open | ESP_GATT_PERM_WRITE, sizeof(off), off),
    row(declaration, open, 1, &read),
    row(location, ESP_GATT_PERM_READ_ENCRYPTED, 1, &chest),
};
constexpr uint8_t rows = sizeof(table) / sizeof(table[0]);
}  // namespace service

inline void PhonePairing::gatts(esp_gatts_cb_event_t event, esp_gatt_if_t gatts_if, esp_ble_gatts_cb_param_t *param) {
  switch (event) {
    case ESP_GATTS_REG_EVT:
      if (param->reg.status == ESP_GATT_OK) gatts_if_ = gatts_if;
      require(param->reg.status == ESP_GATT_OK &&
              esp_ble_gatts_create_attr_tab(service::table, gatts_if, service::rows, 0) == ESP_OK);
      break;
    case ESP_GATTS_CREAT_ATTR_TAB_EVT:
      require(param->add_attr_tab.status == ESP_GATT_OK && param->add_attr_tab.num_handle == service::rows &&
              esp_ble_gatts_start_service(param->add_attr_tab.handles[0]) == ESP_OK);
      break;
    case ESP_GATTS_START_EVT:
      require(param->start.status == ESP_GATT_OK &&
              esp_ble_gap_config_adv_data_raw(advertisement_, advertisement_size_) == ESP_OK);
      break;
    case ESP_GATTS_CONNECT_EVT:
      if (closing_ || param->connect.link_role != 1) break;
      std::memcpy(peer_, param->connect.remote_bda, sizeof(peer_));
      connected_ = true;
      state_ = Pairing::connected;
      esp_ble_set_encryption(peer_, ESP_BLE_SEC_ENCRYPT_NO_MITM);
      break;
    case ESP_GATTS_DISCONNECT_EVT:
      connected_ = false;
      // The phone may try again as long as there is time.
      if (!closing_ && state() == Pairing::connected) advertise();
      break;
    default: break;
  }
}

inline void PhonePairing::gap(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t *param) {
  switch (event) {
    case ESP_GAP_BLE_ADV_DATA_RAW_SET_COMPLETE_EVT:
      if (param->adv_data_raw_cmpl.status == ESP_BT_STATUS_SUCCESS) advertise();
      else require(false);
      break;
    case ESP_GAP_BLE_ADV_START_COMPLETE_EVT:
      if (closing_) break;
      state_ = param->adv_start_cmpl.status == ESP_BT_STATUS_SUCCESS ? Pairing::visible : Pairing::failed;
      break;
    case ESP_GAP_BLE_SEC_REQ_EVT:
      esp_ble_gap_security_rsp(param->ble_security.ble_req.bd_addr, true);
      break;
    case ESP_GAP_BLE_NC_REQ_EVT:
      esp_ble_confirm_reply(param->ble_security.key_notif.bd_addr, true);
      break;
    case ESP_GAP_BLE_KEY_EVT:
      if (param->ble_security.ble_key.key_type != ESP_LE_KEY_PID) break;
      std::memcpy(key_.data(), param->ble_security.ble_key.p_key_value.pid_key.irk, key_size);
      have_key_ = true;
      break;
    case ESP_GAP_BLE_AUTH_CMPL_EVT:
      if (closing_) break;
      if (!param->ble_security.auth_cmpl.success)
        ESP_LOGW(tag, "The phone was not paired, reason 0x%02x", param->ble_security.auth_cmpl.fail_reason);
      state_ = param->ble_security.auth_cmpl.success ? Pairing::paired : Pairing::refused;
      break;
    case ESP_GAP_BLE_ADV_STOP_COMPLETE_EVT:
    case ESP_GAP_BLE_SET_STATIC_RAND_ADDR_EVT:
    case ESP_GAP_BLE_REMOVE_BOND_DEV_COMPLETE_EVT:
      break;
    default:
      // Everything else belongs to ESPHome.
      if (previous_ != nullptr) previous_(event, param);
  }
}

inline void PhonePairing::on_gap(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t *param) { pairing.gap(event, param); }
inline void PhonePairing::on_gatts(esp_gatts_cb_event_t event, esp_gatt_if_t gatts_if, esp_ble_gatts_cb_param_t *param) {
  pairing.gatts(event, gatts_if, param);
}
}  // namespace akudiko_phone
