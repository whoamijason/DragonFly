#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <RadioLib.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ==========================================
// 1. PIN DEFINITIONS
// ==========================================
// OLED (I2C)
#define OLED_SDA 4
#define OLED_SCL 5
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64

// Module 1: TX / Jammer (HSPI)
#define TX_CS    15
#define TX_GDO0  16
#define TX_SCK   14
#define TX_MISO  12
#define TX_MOSI  13

// Module 2: RX / Sniffer (VSPI)
#define RX_CS    21
#define RX_GDO0  22
#define RX_SCK   18
#define RX_MISO  19
#define RX_MOSI  23

// ==========================================
// 2. GLOBAL OBJECTS
// ==========================================
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

// SPI bus instances
SPIClass spiTX(HSPI);
SPIClass spiRX(VSPI);

// RadioLib instances for each module
CC1101 radioTX = new Module(TX_CS, TX_GDO0, RADIOLIB_NC, RADIOLIB_NC, spiTX);
CC1101 radioRX = new Module(RX_CS, RX_GDO0, RADIOLIB_NC, RADIOLIB_NC, spiRX);

// Mutex to prevent both cores from writing to Serial simultaneously
SemaphoreHandle_t serialMutex;

// ==========================================
// 3. STATE MACHINE AND VARIABLES
// ==========================================
enum SystemState { IDLE, SNIFFING_433, JAMMING_433, SENDING_PACKET, ROLLJAM_ACTIVE };
volatile SystemState currentState = IDLE;

// Timing control variables
volatile unsigned long jammerStartTime = 0;
volatile unsigned long jammerDuration = 0;

// Variable for the SEND command
String txDataHex = "";
volatile bool sendRequested = false;

// Receive interrupt flags (both modules)
volatile bool packetReceivedRX = false;
volatile bool packetReceivedTX = false;

// ==========================================
// 4. INTERRUPT SERVICE ROUTINES (ISR)
// ==========================================
void IRAM_ATTR setFlagRX() {
  packetReceivedRX = true;
}

void IRAM_ATTR setFlagTX() {
  packetReceivedTX = true;
}

// ==========================================
// 5. HELPER FUNCTIONS
// ==========================================
void updateOLED(String status, String details = "") {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.println("DragonFly RF Coproc");
  display.drawLine(0, 10, 128, 10, SSD1306_WHITE);

  display.setTextSize(2);
  display.setCursor(0, 18);
  display.println(status);

  if (details != "") {
    display.setTextSize(1);
    display.setCursor(0, 45);
    display.println(details);
  }

  display.display();
}

void safeSerialPrint(String msg) {
  if (xSemaphoreTake(serialMutex, portMAX_DELAY)) {
    Serial.println(msg);
    xSemaphoreGive(serialMutex);
  }
}

// ==========================================
// 6. CORE 0 TASK: COMMUNICATIONS AND UI
// ==========================================
void TaskComms(void *pvParameters) {
  String inputBuffer = "";

  for (;;) {
    // 1. Read commands from the Pi Zero
    if (Serial.available() > 0) {
      char c = Serial.read();
      if (c == '\n') {
        inputBuffer.trim();

        // Protocol parsing
        if (inputBuffer.startsWith("CMD:SNIFF:")) {
          currentState = SNIFFING_433;
          updateOLED("SNIFFING", "Dual RX 433 MHz");
          safeSerialPrint("ACK:SNIFF_STARTED");

        } else if (inputBuffer.startsWith("CMD:JAM:")) {
          // Extract duration (e.g., CMD:JAM:433:10)
          int lastColon = inputBuffer.lastIndexOf(':');
          String durStr = inputBuffer.substring(lastColon + 1);
          jammerDuration = durStr.toInt() * 1000;
          jammerStartTime = millis();

          currentState = JAMMING_433;
          updateOLED("JAMMING!", "Time: " + durStr + "s");
          safeSerialPrint("ACK:JAM_STARTED");

        } else if (inputBuffer.startsWith("CMD:SEND:")) {
          // Expected format: CMD:SEND:433:HEXDATA
          int thirdColon = inputBuffer.lastIndexOf(':');
          int secondColon = inputBuffer.lastIndexOf(':', thirdColon - 1);
          if (secondColon != -1 && thirdColon != -1) {
            String hexPart = inputBuffer.substring(thirdColon + 1);
            hexPart.trim();
            if (hexPart.length() > 0) {
              txDataHex = hexPart;
              sendRequested = true;
              safeSerialPrint("ACK:SEND_QUEUED");
            } else {
              safeSerialPrint("ERR:SEND_EMPTY");
            }
          } else {
            safeSerialPrint("ERR:SEND_FORMAT");
          }

        } else if (inputBuffer.startsWith("CMD:ROLLJAM:START")) {
          currentState = ROLLJAM_ACTIVE;
          updateOLED("ROLLJAM", "RX & TX Active");
          safeSerialPrint("ACK:ROLLJAM_STARTED");

        } else if (inputBuffer.startsWith("CMD:STOP")) {
          currentState = IDLE;
          updateOLED("IDLE", "Ready.");
          safeSerialPrint("ACK:STOPPED");
        }

        inputBuffer = "";
      } else {
        inputBuffer += c;
      }
    }

    vTaskDelay(10 / portTICK_PERIOD_MS);
  }
}

// ==========================================
// 7. CORE 1 TASK: RADIO FREQUENCY (RF)
// ==========================================
void TaskRF(void *pvParameters) {
  SystemState lastState = IDLE;

  for (;;) {
    // Detect state transitions to reconfigure modules
    if (currentState != lastState) {
      // Clear previous configurations
      radioTX.standby();
      radioRX.standby();
      packetReceivedRX = false;
      packetReceivedTX = false;

      switch (currentState) {
        case SNIFFING_433:
          // Configure both modules as receivers (dual sniffing)
          radioRX.setFrequency(433.92);
          radioTX.setFrequency(433.92);
          radioRX.startReceive();
          radioTX.startReceive();
          break;

        case JAMMING_433:
          // Only module 1 (TX) emits jamming
          radioTX.setFrequency(433.92);
          radioTX.transmitDirect();
          // Module 2 (RX) stays in standby
          break;

        case SENDING_PACKET: {
          // Transmit using module 1 (TX)
          radioTX.setFrequency(433.92);
          // Convert hex string to byte array
          int len = txDataHex.length() / 2;
          if (len > 0 && txDataHex.length() % 2 == 0) {
            uint8_t* bytes = new uint8_t[len];
            for (int i = 0; i < len; i++) {
              bytes[i] = (uint8_t) strtol(txDataHex.substring(i*2, i*2+2).c_str(), NULL, 16);
            }
            int state = radioTX.transmit(bytes, len);
            delete[] bytes;
            if (state == RADIOLIB_ERR_NONE) {
              safeSerialPrint("ACK:SEND_DONE");
            } else {
              safeSerialPrint("ERR:SEND_FAILED");
            }
          } else {
            safeSerialPrint("ERR:SEND_INVALID_HEX");
          }
          txDataHex = "";
          currentState = IDLE;
          updateOLED("IDLE", "TX Done.");
          break;
        }

        case ROLLJAM_ACTIVE:
          // Module 1 (TX) jams, module 2 (RX) listens
          radioTX.setFrequency(433.92);
          radioRX.setFrequency(433.92);
          radioTX.transmitDirect();
          radioRX.startReceive();
          break;

        case IDLE:
        default:
          break;
      }
      lastState = currentState;
    }

    // Continuous logic based on current state
    switch (currentState) {

      case SNIFFING_433:
        // Process captures from RX module
        if (packetReceivedRX) {
          packetReceivedRX = false;
          size_t len = radioRX.getPacketLength();
          if (len > 0 && len <= 256) {
            uint8_t data[256];
            int state = radioRX.readData(data, len);
            if (state == RADIOLIB_ERR_NONE) {
              String hexString = "";
              for (size_t i = 0; i < len; i++) {
                if (data[i] < 0x10) hexString += "0";
                hexString += String(data[i], HEX);
              }
              hexString.toUpperCase();
              safeSerialPrint("DATA:HEX:" + hexString);
            }
          }
          radioRX.startReceive(); // resume
        }

        // Process captures from TX module (also configured as RX)
        if (packetReceivedTX) {
          packetReceivedTX = false;
          size_t len = radioTX.getPacketLength();
          if (len > 0 && len <= 256) {
            uint8_t data[256];
            int state = radioTX.readData(data, len);
            if (state == RADIOLIB_ERR_NONE) {
              String hexString = "";
              for (size_t i = 0; i < len; i++) {
                if (data[i] < 0x10) hexString += "0";
                hexString += String(data[i], HEX);
              }
              hexString.toUpperCase();
              safeSerialPrint("DATA:HEX:" + hexString);
            }
          }
          radioTX.startReceive(); // resume
        }
        break;

      case ROLLJAM_ACTIVE:
        // Only the RX module is receiving
        if (packetReceivedRX) {
          packetReceivedRX = false;
          size_t len = radioRX.getPacketLength();
          if (len > 0 && len <= 256) {
            uint8_t data[256];
            int state = radioRX.readData(data, len);
            if (state == RADIOLIB_ERR_NONE) {
              String hexString = "";
              for (size_t i = 0; i < len; i++) {
                if (data[i] < 0x10) hexString += "0";
                hexString += String(data[i], HEX);
              }
              hexString.toUpperCase();
              safeSerialPrint("DATA:HEX:" + hexString);
            }
          }
          radioRX.startReceive();
        }
        break;

      case JAMMING_433:
        // Manage jammer timer
        if (millis() - jammerStartTime >= jammerDuration) {
          currentState = IDLE;
          updateOLED("IDLE", "Jamming Done.");
          safeSerialPrint("ACK:JAM_STOPPED");
        }
        break;

      case IDLE:
        // Check whether a packet transmission was requested
        if (sendRequested) {
          sendRequested = false;
          currentState = SENDING_PACKET;
          lastState = IDLE;  // force module reconfiguration
        }
        break;

      default:
        break;
    }

    // Short delay for fast response
    vTaskDelay(2 / portTICK_PERIOD_MS);
  }
}

// ==========================================
// 8. MAIN SETUP
// ==========================================
void setup() {
  Serial.begin(115200);
  serialMutex = xSemaphoreCreateMutex();

  // 1. Initialize OLED
  Wire.begin(OLED_SDA, OLED_SCL);
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    safeSerialPrint("ERR:OLED_NOT_FOUND");
    while (true);
  }
  updateOLED("BOOTING...", "Init Hardware");

  // 2. Initialize SPI buses
  spiTX.begin(TX_SCK, TX_MISO, TX_MOSI, TX_CS);
  spiRX.begin(RX_SCK, RX_MISO, RX_MOSI, RX_CS);

  // 3. Initialize Module 1 (TX)
  int stateTX = radioTX.begin();
  if (stateTX != RADIOLIB_ERR_NONE) {
    safeSerialPrint("ERR:MODULE1_TX_FAILED");
    updateOLED("ERROR", "Mod 1 TX Fail");
    while (true);
  }

  // 4. Initialize Module 2 (RX)
  int stateRX = radioRX.begin();
  if (stateRX != RADIOLIB_ERR_NONE) {
    safeSerialPrint("ERR:MODULE2_RX_FAILED");
    updateOLED("ERROR", "Mod 2 RX Fail");
    while (true);
  }

  // Attach interrupts to both modules (GDO0)
  radioRX.setGdo0Action(setFlagRX, RISING);
  radioTX.setGdo0Action(setFlagTX, RISING);

  updateOLED("IDLE", "Ready.");
  safeSerialPrint("ACK:BOOT_COMPLETE");

  // 5. Create tasks on their assigned cores
  xTaskCreatePinnedToCore(
    TaskComms, "TaskComms", 4096, NULL, 1, NULL, 0
  );

  xTaskCreatePinnedToCore(
    TaskRF, "TaskRF", 8192, NULL, 2, NULL, 1
  );
}

void loop() {
  vTaskDelete(NULL);
}
