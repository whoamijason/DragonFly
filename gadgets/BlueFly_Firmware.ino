#include "RF24.h"
#include <SPI.h>
#include <ezButton.h>
#include "esp_bt.h"
#include "esp_wifi.h"
#include "esp_task_wdt.h"
// ── OLED ─────────────────────────────────────────────────
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#define SCREEN_WIDTH  128
#define SCREEN_HEIGHT  64
#define OLED_ADDR      0x3C
#define SDA_PIN        4
#define SCL_PIN        5
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);
// ─────────────────────────────────────────────────────────

SPIClass *sp = nullptr;   // VSPI → Core 0
SPIClass *hp = nullptr;   // HSPI → Core 1

RF24 radio (22, 21, 16000000);   // VSPI  — Core 0
RF24 radio1(16, 15, 16000000);   // HSPI  — Core 1

// ── Sweep state — VSPI (Core 0) ──────────────────────────
static volatile byte ch0   = 45;
static volatile byte flag0 = 0;

// ── Sweep state — HSPI (Core 1) ──────────────────────────
static byte ch1   = 60;
static byte flag1 = 0;

// ── Control ───────────────────────────────────────────────
ezButton toggleSwitch(33);

volatile bool jamming_enabled = false; // read by both cores
unsigned long stop_time       = 0;
bool          has_duration    = false;
String        serial_buffer   = "";

TaskHandle_t jammingTaskHandle = NULL;

// ── OLED ──────────────────────────────────────────────────
static bool          oled_blink       = false;
static unsigned long oled_last_blink  = 0;
static unsigned long oled_last_update = 0;


// ═════════════════════════════════════════════════════════
//  OLED
// ═════════════════════════════════════════════════════════
void drawBTIcon(int cx, int cy, int h, int w) {
  int h3 = h / 3;
  display.drawLine(cx,     cy - h,  cx,     cy + h,   WHITE);
  display.drawLine(cx + 1, cy - h,  cx + 1, cy + h,   WHITE);
  display.drawLine(cx,     cy - h,  cx + w, cy - h3,  WHITE);
  display.drawLine(cx + w, cy - h3, cx,     cy,        WHITE);
  display.drawLine(cx,     cy,      cx + w, cy + h3,  WHITE);
  display.drawLine(cx + w, cy + h3, cx,     cy + h,   WHITE);
}

void updateOLED() {
  if (millis() - oled_last_blink > 500) {
    oled_blink = !oled_blink;
    oled_last_blink = millis();
  }
  display.clearDisplay();
  display.drawRoundRect(0, 0, 128, 64, 4, WHITE);
  display.drawCircle(24, 32, 21, WHITE);
  drawBTIcon(24, 32, 15, 10);
  display.drawLine(49, 4, 49, 59, WHITE);
  display.setTextSize(2); display.setTextColor(WHITE);
  display.setCursor(55, 5);  display.print("Blue");
  display.setCursor(55, 22); display.print("-Fly");
  display.drawLine(52, 41, 124, 41, WHITE);
  display.setTextSize(1); display.setTextColor(WHITE);
  if (jamming_enabled) {
    if (oled_blink) display.fillCircle(57, 53, 3, WHITE);
    else            display.drawCircle(57, 53, 3, WHITE);
    display.setCursor(64, 49); display.print("Started");
  } else {
    display.drawCircle(57, 53, 3, WHITE);
    display.setCursor(64, 49); display.print("Stopped");
  }
  display.display();
}


// ═════════════════════════════════════════════════════════
//  RADIO CONFIGURATION
// ═════════════════════════════════════════════════════════
void configureRadio(RF24 &r) {
  r.setAutoAck(false);
  r.stopListening();
  r.setRetries(0, 0);
  r.setPayloadSize(5);
  r.setAddressWidth(3);
  r.setPALevel(RF24_PA_MAX, true);
  r.setDataRate(RF24_2MBPS);
  r.setCRCLength(RF24_CRC_DISABLED);
}

bool reinitRadios() {
  if (!radio.begin(sp)) {
    Serial.println("ERROR: VSPI failed to start");
    return false;
  }
  if (!radio1.begin(hp)) {
    Serial.println("ERROR: HSPI failed to start");
    return false;
  }
  configureRadio(radio);
  configureRadio(radio1);
  return true;
}


// ═════════════════════════════════════════════════════════
//  JAMMING FUNCTIONS — VSPI  (running on Core 0)
// ═════════════════════════════════════════════════════════
inline void vspi_sweep() {
  if (flag0 == 0) { ch0 += 2; } else { ch0 -= 2; }
  if ((ch0 > 79) && (flag0 == 0)) flag0 = 1;
  else if ((ch0 < 2) && (flag0 == 1)) flag0 = 0;
  radio.setChannel(ch0);
}

inline void vspi_random() {
  for (byte j = 0; j < 15; j++) radio.setChannel(j);
}

// ═════════════════════════════════════════════════════════
//  JAMMING FUNCTIONS — HSPI  (running on Core 1)
//  Complementary sweep with +3 step to cover the high
//  band while VSPI covers the low band.
// ═════════════════════════════════════════════════════════
inline void hspi_sweep() {
  if (flag1 == 0) { ch1 += 3; } else { ch1 -= 3; }
  if ((ch1 > 79) && (flag1 == 0)) flag1 = 1;
  else if ((ch1 < 2) && (flag1 == 1)) flag1 = 0;
  radio1.setChannel(ch1);
}

inline void hspi_random() {
  for (byte j = 0; j < 15; j++) radio1.setChannel(j + 40);
}


// ═════════════════════════════════════════════════════════
//  CORE 0 — DEDICATED JAMMING TASK
// ═════════════════════════════════════════════════════════
void jammingCore0(void *param) {
  uint32_t yieldCtr = 0;
  while (true) {
    if (jamming_enabled) {
      if (toggleSwitch.getState() == HIGH) vspi_sweep();
      else                                 vspi_random();

      if (++yieldCtr >= 5000) {
        yieldCtr = 0;
        vTaskDelay(1);  // 1 tick ≈ 1ms → Idle Task runs and feeds the WDT
      }
    } else {
      vTaskDelay(pdMS_TO_TICKS(5));
    }
  }
}


// ═════════════════════════════════════════════════════════
//  START / STOP
// ═════════════════════════════════════════════════════════
void start_jamming() {
  if (jamming_enabled) return;

  // Full reinit before every start
  if (!reinitRadios()) return;

  // Reset channels
  ch0 = 45; flag0 = 0;
  ch1 = 60; flag1 = 0;

  // Call startConstCarrier() ONCE per radio.
  radio.startConstCarrier(RF24_PA_MAX, ch0);
  radio1.startConstCarrier(RF24_PA_MAX, ch1);

  jamming_enabled = true;   // Core 0 starts on its next iteration
  Serial.println("JAMMING_STARTED");
}

void stop_jamming() {
  if (!jamming_enabled) return;

  jamming_enabled = false;
  // Give Core 0 time to finish its current iteration.
  // The longest iteration (vspi_random) takes ~150 µs.
  // 20 ms is more than enough.
  delay(20);

  radio.stopConstCarrier();   // CE=LOW + powerDown + clears CONT_WAVE/PLL_LOCK
  radio1.stopConstCarrier();
  has_duration = false;
  Serial.println("STOPPED");
}

// ═════════════════════════════════════════════════════════
//  SERIAL COMMAND PROCESSING
// ═════════════════════════════════════════════════════════
void process_serial_command(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd.startsWith("SWEEP_JAM")) {
    int sp1 = cmd.indexOf(' ');
    int sp2 = cmd.indexOf(' ', sp1 + 1);
    if (sp2 != -1) {
      unsigned long secs = cmd.substring(sp2 + 1).toInt();
      if (jamming_enabled) stop_jamming();
      if (secs > 0) {
        stop_time    = millis() + secs * 1000UL;
        has_duration = true;
      } else {
        has_duration = false;
      }
      start_jamming();
    } else {
      Serial.println("ERROR: usage -> SWEEP_JAM <mode> <seconds>");
    }
  }
  else if (cmd.startsWith("STOP")) {
    stop_jamming();
  }
  else if (cmd == "STATUS") {
    if (jamming_enabled) {
      Serial.print("JAMMING_ACTIVE MODE=");
      Serial.print(toggleSwitch.getState() == HIGH ? "SWEEP" : "RANDOM");
      if (has_duration) {
        unsigned long rem = (stop_time > millis())
                            ? (stop_time - millis()) / 1000UL : 0;
        Serial.print(" REMAINING="); Serial.print(rem);
      }
      Serial.println();
    } else {
      Serial.println("JAMMING_INACTIVE");
    }
  }
  else {
    Serial.println("ERROR: Unknown command");
  }
}


// ═════════════════════════════════════════════════════════
//  SPI INIT
// ═════════════════════════════════════════════════════════
void initVSPI() {
  sp = new SPIClass(VSPI);
  sp->begin();
  if (radio.begin(sp)) {
    delay(100);
    Serial.println("VSPI Started !!!");
    configureRadio(radio);
    radio.printPrettyDetails();
  } else {
    Serial.println("VSPI couldn't start !!!");
  }
}

void initHSPI() {
  hp = new SPIClass(HSPI);
  hp->begin();
  if (radio1.begin(hp)) {
    delay(100);
    Serial.println("HSPI Started !!!");
    configureRadio(radio1);
    radio1.printPrettyDetails();
  } else {
    Serial.println("HSPI couldn't start !!!");
  }
}


// ═════════════════════════════════════════════════════════
//  SETUP
// ═════════════════════════════════════════════════════════
void setup() {
  Serial.begin(115200);
  pinMode(33, INPUT_PULLUP);
  esp_bt_controller_deinit();
  esp_wifi_stop();
  esp_wifi_deinit();
  esp_wifi_disconnect();

  toggleSwitch.setDebounceTime(50);

  Wire.begin(SDA_PIN, SCL_PIN);
  if (!display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    Serial.println("ERROR: Failed to initialize OLED");
  } else {
    display.clearDisplay();
    display.display();
    updateOLED();
  }

  initVSPI();
  initHSPI();

  // Create high-priority jamming task on Core 0
  xTaskCreatePinnedToCore(
    jammingCore0,         // task function
    "jam_core0",          // task name
    2048,                 // stack size
    NULL,                 // parameter
    configMAX_PRIORITIES - 1,  // max priority
    &jammingTaskHandle,   // handle
    0                     // Core 0
  );
  Serial.println("Gadget ready. Waiting for SWEEP_JAM command...");
}


// ═════════════════════════════════════════════════════════
//  LOOP — Core 1
//  Serial + HSPI jamming + OLED
//  Does not interfere with Core 0 jamming at all.
// ═════════════════════════════════════════════════════════
void loop() {
  // 1. Toggle switch (only Core 1 calls loop())
  toggleSwitch.loop();

  // 2. Serial commands
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      process_serial_command(serial_buffer);
      serial_buffer = "";
    } else {
      serial_buffer += c;
    }
  }

  // 3. Duration-based auto-stop
  if (jamming_enabled && has_duration && millis() >= stop_time) {
    stop_jamming();
  }

  // 4. HSPI — complementary coverage (Core 1)
  if (jamming_enabled) {
    if (toggleSwitch.getState() == HIGH) hspi_sweep();
    else                                 hspi_random();
  }

  // 5. OLED refresh every 200 ms
  if (millis() - oled_last_update > 200) {
    oled_last_update = millis();
    updateOLED();
  }
}
