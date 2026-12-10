#include <Servo.h>
#include <stdlib.h>
#include <string.h>

// Potentiometers control four axes in manual mode.
const byte POT_PINS[4] = {A0, A1, A2, A3};
const byte SERVO_PINS[4] = {3, 5, 6, 9};
const byte SAVE_BUTTON_PIN = 2;
const byte PLAY_BUTTON_PIN = 4;
const byte ESTOP_BUTTON_PIN = 7;
const byte STATUS_LED_PIN = 13;
const byte MAX_POSES = 10;
const unsigned long GESTURE_TIMEOUT_MS = 1000;
const unsigned long PLAY_STEP_MS = 700;
const unsigned long REPORT_INTERVAL_MS = 50;

enum ControlMode { MODE_POT, MODE_GESTURE, MODE_HOLD };
ControlMode controlMode = MODE_POT;

Servo servos[4];
int angles[4] = {90, 90, 90, 90};
byte savedPoses[MAX_POSES][4];
byte poseCount = 0;

bool lastSaveState = HIGH;
bool lastPlayState = HIGH;
bool estopLatched = false;
bool playbackActive = false;
byte playbackIndex = 0;
unsigned long lastGestureCommandMs = 0;
unsigned long lastPlaybackStepMs = 0;
unsigned long lastReportMs = 0;

char commandBuffer[32];
byte commandLength = 0;
byte blinkTransitions = 0;
bool blinkLedOn = false;
unsigned long nextBlinkMs = 0;

void applyAngles() {
  for (byte i = 0; i < 4; i++) {
    angles[i] = constrain(angles[i], 0, 180);
    servos[i].write(angles[i]);
  }
}

void sendAngles() {
  // Four-number CSV telemetry remains compatible with the 3D viewer.
  Serial.print(angles[0]); Serial.print(',');
  Serial.print(angles[1]); Serial.print(',');
  Serial.print(angles[2]); Serial.print(',');
  Serial.println(angles[3]);
}

void startBlink(byte times) {
  blinkTransitions = times * 2;
  blinkLedOn = false;
  nextBlinkMs = millis();
}

void updateStatusLed() {
  if (playbackActive) {
    digitalWrite(STATUS_LED_PIN, HIGH);
    return;
  }
  if (blinkTransitions > 0 && (long)(millis() - nextBlinkMs) >= 0) {
    blinkLedOn = !blinkLedOn;
    digitalWrite(STATUS_LED_PIN, blinkLedOn ? HIGH : LOW);
    blinkTransitions--;
    nextBlinkMs = millis() + 120;
  }
  if (blinkTransitions == 0) {
    digitalWrite(STATUS_LED_PIN, LOW);
  }
}

void saveCurrentPose() {
  if (poseCount >= MAX_POSES) {
    startBlink(3);
    Serial.println("#MEMORY_FULL");
    return;
  }
  for (byte i = 0; i < 4; i++) {
    savedPoses[poseCount][i] = (byte)angles[i];
  }
  poseCount++;
  startBlink(1);
  Serial.print("#POSE_SAVED,");
  Serial.println(poseCount);
}

void setPose(byte index) {
  for (byte axis = 0; axis < 4; axis++) {
    angles[axis] = savedPoses[index][axis];
  }
  applyAngles();
  sendAngles();
}

void startPlayback() {
  if (estopLatched) return;
  if (playbackActive) return;
  if (poseCount == 0) {
    startBlink(2);
    Serial.println("#PLAY_EMPTY");
    return;
  }
  playbackActive = true;
  controlMode = MODE_HOLD;
  playbackIndex = 0;
  lastPlaybackStepMs = millis();
  setPose(playbackIndex);
  Serial.println("#PLAY_START");
}

void updatePlayback() {
  if (!playbackActive || millis() - lastPlaybackStepMs < PLAY_STEP_MS) return;
  lastPlaybackStepMs = millis();
  playbackIndex++;
  if (playbackIndex >= poseCount) {
    playbackActive = false;
    controlMode = MODE_HOLD;
    Serial.println("#PLAY_DONE");
    return;
  }
  setPose(playbackIndex);
}

void setGesturePose(char *data) {
  if (estopLatched || playbackActive) return;
  int values[4];
  char *part = strtok(data, ",");
  for (byte i = 0; i < 4; i++) {
    if (part == NULL) return;
    values[i] = atoi(part);
    if (values[i] < 0 || values[i] > 180) return;
    part = strtok(NULL, ",");
  }
  if (part != NULL) return;

  for (byte i = 0; i < 4; i++) angles[i] = values[i];
  controlMode = MODE_GESTURE;
  lastGestureCommandMs = millis();
  applyAngles();
}

void processCommand(char *command) {
  if (command[0] == '\0') return;

  if (strcmp(command, "H") == 0) {
    playbackActive = false;
    if (!estopLatched) controlMode = MODE_HOLD;
    digitalWrite(STATUS_LED_PIN, LOW);
    Serial.println("#HOLD");
    return;
  }
  if (strcmp(command, "M") == 0) {
    if (digitalRead(ESTOP_BUTTON_PIN) == LOW) return;
    estopLatched = false;
    playbackActive = false;
    controlMode = MODE_POT;
    Serial.println("#MANUAL");
    return;
  }
  if (strcmp(command, "S") == 0) {
    if (!estopLatched && !playbackActive) saveCurrentPose();
    return;
  }
  if (strcmp(command, "P") == 0) {
    startPlayback();
    return;
  }
  if (command[0] == 'G' && command[1] == ',') {
    setGesturePose(command + 2);
  }
}

void readSerialCommands() {
  while (Serial.available() > 0) {
    char value = (char)Serial.read();
    if (value == '\r') continue;
    if (value == '\n') {
      commandBuffer[commandLength] = '\0';
      processCommand(commandBuffer);
      commandLength = 0;
    } else if (commandLength < sizeof(commandBuffer) - 1) {
      commandBuffer[commandLength++] = value;
    } else {
      commandLength = 0;  // Discard an overlong line safely.
    }
  }
}

void setup() {
  Serial.begin(9600);
  pinMode(SAVE_BUTTON_PIN, INPUT_PULLUP);
  pinMode(PLAY_BUTTON_PIN, INPUT_PULLUP);
  pinMode(ESTOP_BUTTON_PIN, INPUT_PULLUP);
  pinMode(STATUS_LED_PIN, OUTPUT);

  for (byte i = 0; i < 4; i++) {
    servos[i].attach(SERVO_PINS[i]);
    servos[i].write(angles[i]);
  }
  Serial.println("#READY");
}

void loop() {
  readSerialCommands();

  // Physical emergency stop is latched until the user sends M after release.
  if (digitalRead(ESTOP_BUTTON_PIN) == LOW && !estopLatched) {
    estopLatched = true;
    playbackActive = false;
    controlMode = MODE_HOLD;
    Serial.println("#ESTOP");
  }

  bool saveState = digitalRead(SAVE_BUTTON_PIN);
  if (lastSaveState == HIGH && saveState == LOW && !estopLatched && !playbackActive) {
    delay(25);
    if (digitalRead(SAVE_BUTTON_PIN) == LOW) saveCurrentPose();
  }
  lastSaveState = saveState;

  bool playState = digitalRead(PLAY_BUTTON_PIN);
  if (lastPlayState == HIGH && playState == LOW && !estopLatched) {
    delay(25);
    if (digitalRead(PLAY_BUTTON_PIN) == LOW) startPlayback();
  }
  lastPlayState = playState;

  if (playbackActive) {
    updatePlayback();
  } else if (controlMode == MODE_POT && !estopLatched) {
    for (byte i = 0; i < 4; i++) {
      angles[i] = map(analogRead(POT_PINS[i]), 0, 1023, 0, 180);
    }
    applyAngles();
  } else if (controlMode == MODE_GESTURE &&
             millis() - lastGestureCommandMs > GESTURE_TIMEOUT_MS) {
    controlMode = MODE_HOLD;
    Serial.println("#WATCHDOG_HOLD");
  }

  updateStatusLed();
  if (millis() - lastReportMs >= REPORT_INTERVAL_MS) {
    lastReportMs = millis();
    sendAngles();
  }
}
