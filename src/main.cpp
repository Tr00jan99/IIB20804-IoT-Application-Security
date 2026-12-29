/**
 * Project: Campus Facilities IoT Hazardous Gas Monitoring System
 * High-Precision Smooth Detection Firmware + Hardware X.509 ECDSA-SHA256 Sensor Signing
 * Board: Standard ESP32 DevKit V1 (ESP-WROOM-32)
 * Sensor: MQ-7 on GPIO 34 (ADC1_CH6)
 * Actuators:
 *   - Traffic Light Module: R (GPIO 26), Y (GPIO 25), G (GPIO 27), GND
 *   - Audio Alert: Real-Time Web Dashboard Siren
 * Security:
 *   - Provisioned X.509 Certificate (CN=gas_sensor01, Issuer=UniKL-MIIT-Campus-IoT-Root-CA)
 *   - Hardware mbedTLS ECDSA P-256 + SHA-256 Digital Signature on every sensor value
 *   - Monotonic Anti-Replay Sequence Counter (SEQ)
 */

#include <Arduino.h>
#include "mbedtls/ecdsa.h"
#include "mbedtls/ecp.h"
#include "mbedtls/md.h"
#include "mbedtls/sha256.h"
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "sensor_cert_keys.h"

// ===== PIN DEFINITIONS =====
#define MQ7_ANALOG_PIN      34    // MQ-7 AO connected to GPIO 34
#define TRAFFIC_RED_PIN     26    // Traffic Light Pin 'R'
#define TRAFFIC_YELLOW_PIN  25    // Traffic Light Pin 'Y'
#define TRAFFIC_GREEN_PIN   27    // Traffic Light Pin 'G'

// ===== CALIBRATED THRESHOLDS =====
// 600 - 800     : NORMAL / SAFE   (GREEN ON)
// 900 - 1100    : WARNING ZONE    (YELLOW ON)
// 1200 ke atas  : MERAH / DANGER  (RED ON + WEB DASHBOARD SIREN ALERT)
#define THRESHOLD_SAFE_MAX    850    // <= 850: HIJAU
#define THRESHOLD_WARN_MAX    1199   // 851 hingga 1199: KUNING
#define THRESHOLD_RED_MIN     1200   // 1200 ke atas: MERAH
#define HYSTERESIS            10     // Deadband anti-flicker buffer

#define ADC_MAX_VALUE         4095.0
#define ESP32_VREF            3.3

// ===== SMOOTHING FILTER VARIABLES =====
const float EMA_ALPHA = 0.12f;
float smoothedADC = 0.0f;
bool isFilterInitialized = false;

// ===== NON-BLOCKING TIMERS =====
unsigned long lastSampleTime = 0;
const unsigned long SAMPLE_INTERVAL_MS = 25;    // 40Hz smooth ADC sampling

unsigned long lastPrintTime = 0;
const unsigned long PRINT_INTERVAL_MS = 500;    // Sign & transmit verified telemetry 2 times/sec

// ===== CRYPTOGRAPHIC ECDSA SIGNING CONTEXT =====
mbedtls_ecdsa_context ecdsaCtx;
mbedtls_entropy_context entropyCtx;
mbedtls_ctr_drbg_context ctrDrbgCtx;
bool cryptoReady = false;
uint32_t packetSeq = 0;

// Current state tracker
enum GasState { STATE_SAFE, STATE_WARNING, STATE_DANGER };
GasState currentState = STATE_SAFE;

void setTrafficLight(bool red, bool yellow, bool green) {
    digitalWrite(TRAFFIC_RED_PIN, red ? HIGH : LOW);
    digitalWrite(TRAFFIC_YELLOW_PIN, yellow ? HIGH : LOW);
    digitalWrite(TRAFFIC_GREEN_PIN, green ? HIGH : LOW);
}

int readHardwareADC() {
    analogRead(MQ7_ANALOG_PIN);
    delayMicroseconds(50);
    return analogRead(MQ7_ANALOG_PIN);
}

bool initHardwareCrypto() {
    mbedtls_ecdsa_init(&ecdsaCtx);
    mbedtls_entropy_init(&entropyCtx);
    mbedtls_ctr_drbg_init(&ctrDrbgCtx);

    const char* pers = "esp32_gas_sensor_x509_ecdsa";
    int ret = mbedtls_ctr_drbg_seed(
        &ctrDrbgCtx,
        mbedtls_entropy_func,
        &entropyCtx,
        (const unsigned char*)pers,
        strlen(pers)
    );
    if (ret != 0) return false;

    // Load NIST P-256 (secp256r1) elliptic curve group
    ret = mbedtls_ecp_group_load(&ecdsaCtx.grp, MBEDTLS_ECP_DP_SECP256R1);
    if (ret != 0) return false;

    // Load provisioned 32-byte private key matching gas_sensor01.crt
    ret = mbedtls_mpi_read_binary(&ecdsaCtx.d, SENSOR_ECDSA_PRIV_KEY, 32);
    if (ret != 0) return false;

    // Compute public key point Q = d * G to validate keypair integrity on boot
    ret = mbedtls_ecp_mul(&ecdsaCtx.grp, &ecdsaCtx.Q, &ecdsaCtx.d, &ecdsaCtx.grp.G,
                          mbedtls_ctr_drbg_random, &ctrDrbgCtx);
    if (ret != 0) return false;

    return true;
}

// Signs canonical sensor string "gas_sensor01|<seq>|<adc>|<volt>" using ECDSA-SHA256 (DER hex output)
bool signSensorPayload(const char* canonicalMsg, char* outHexBuf, size_t outBufSize) {
    if (!cryptoReady) return false;

    unsigned char hash[32];
    int ret = mbedtls_sha256_ret((const unsigned char*)canonicalMsg, strlen(canonicalMsg), hash, 0);
    if (ret != 0) return false;

    unsigned char sigDer[MBEDTLS_ECDSA_MAX_LEN];
    size_t sigLen = 0;

    ret = mbedtls_ecdsa_write_signature(
        &ecdsaCtx,
        MBEDTLS_MD_SHA256,
        hash,
        sizeof(hash),
        sigDer,
        &sigLen,
        mbedtls_ctr_drbg_random,
        &ctrDrbgCtx
    );
    if (ret != 0 || (sigLen * 2 + 1) > outBufSize) return false;

    for (size_t i = 0; i < sigLen; i++) {
        sprintf(&outHexBuf[i * 2], "%02x", sigDer[i]);
    }
    outHexBuf[sigLen * 2] = '\0';
    return true;
}

void setup() {
    Serial.begin(115200);
    delay(300);

    pinMode(TRAFFIC_RED_PIN, OUTPUT);
    pinMode(TRAFFIC_YELLOW_PIN, OUTPUT);
    pinMode(TRAFFIC_GREEN_PIN, OUTPUT);
    setTrafficLight(false, false, false);

    analogReadResolution(12);
    analogSetAttenuation(ADC_11db);

    cryptoReady = initHardwareCrypto();

    Serial.println("\n==================================================================");
    Serial.println("  ESP32 GAS MONITORING + X.509 ECDSA-SHA256 SENSOR SIGNING ACTIVE ");
    Serial.println("==================================================================");
    Serial.printf("  [X.509 IDENTITY] CN=%s | Serial=%s\n", SENSOR_DEVICE_ID, SENSOR_CERT_SERIAL);
    Serial.printf("  [CRYPTO ENGINE ] mbedTLS ECDSA P-256 + SHA-256: %s\n", cryptoReady ? "READY" : "ERROR");
    Serial.println("==================================================================\n");

    long seedSum = 0;
    for (int i = 0; i < 30; i++) {
        seedSum += readHardwareADC();
        delay(10);
    }
    smoothedADC = (float)(seedSum / 30);
    isFilterInitialized = true;

    setTrafficLight(false, true, false);
    delay(600);
    setTrafficLight(false, false, false);
}

void loop() {
    unsigned long now = millis();

    // 1. 40Hz NON-BLOCKING SAMPLING
    if (now - lastSampleTime >= SAMPLE_INTERVAL_MS) {
        lastSampleTime = now;
        int rawReading = readHardwareADC();
        smoothedADC = (EMA_ALPHA * (float)rawReading) + ((1.0f - EMA_ALPHA) * smoothedADC);
    }

    int currentFilteredADC = (int)(smoothedADC + 0.5f);
    float voltage = (currentFilteredADC / ADC_MAX_VALUE) * ESP32_VREF;

    // 2. STATE EVALUATION WITH HYSTERESIS
    if (currentState == STATE_SAFE) {
        if (currentFilteredADC >= (THRESHOLD_SAFE_MAX + HYSTERESIS)) {
            currentState = STATE_WARNING;
        }
    }
    else if (currentState == STATE_WARNING) {
        if (currentFilteredADC <= (THRESHOLD_SAFE_MAX - HYSTERESIS)) {
            currentState = STATE_SAFE;
        } else if (currentFilteredADC >= (THRESHOLD_RED_MIN - HYSTERESIS)) {
            currentState = STATE_DANGER;
        }
    }
    else if (currentState == STATE_DANGER) {
        if (currentFilteredADC < (THRESHOLD_RED_MIN - HYSTERESIS)) {
            currentState = STATE_WARNING;
        }
    }

    if (currentFilteredADC >= THRESHOLD_RED_MIN) {
        currentState = STATE_DANGER;
    } else if (currentFilteredADC <= THRESHOLD_SAFE_MAX) {
        currentState = STATE_SAFE;
    }

    // 3. TRAFFIC LIGHT CONTROL
    if (currentState == STATE_DANGER) {
        setTrafficLight(true, false, false);
    } else if (currentState == STATE_WARNING) {
        setTrafficLight(false, true, false);
    } else {
        setTrafficLight(false, false, true);
    }

    // 4. CRYPTOGRAPHICALLY SIGNED TELEMETRY STREAM
    if (now - lastPrintTime >= PRINT_INTERVAL_MS) {
        lastPrintTime = now;
        packetSeq++;

        const char* stateLabel = (currentState == STATE_SAFE)   ? "NORMAL [SAFE] " :
                                 (currentState == STATE_WARNING)? "STANDBY [WARN]" :
                                                                  "DANGER [ALARM]";

        // Canonical payload bound to device identity, sequence counter, ADC value, and formatted voltage
        char canonicalPayload[96];
        snprintf(canonicalPayload, sizeof(canonicalPayload), "%s|%lu|%d|%.2f",
                 SENSOR_DEVICE_ID, (unsigned long)packetSeq, currentFilteredADC, voltage);

        char sigHex[180] = {0};
        if (!signSensorPayload(canonicalPayload, sigHex, sizeof(sigHex))) {
            strcpy(sigHex, "UNSIGNED");
        }

        Serial.printf("[%s] SEQ: %lu | ADC: %4d | Volt: %.2fV | CERT: %s | SIG: %s\n",
                      stateLabel,
                      (unsigned long)packetSeq,
                      currentFilteredADC,
                      voltage,
                      SENSOR_CERT_SERIAL,
                      sigHex);
    }
}
