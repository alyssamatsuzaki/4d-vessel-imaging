// Single smooth continuous move, scaled for up to 100mm of travel (10cm rail).
// Knob A3 sets distance (1-100 mm at 1mm/rev), knob A4 sets speed (+/-300 RPM).
// Unlike PotControlledMove.ino, this performs ONE continuous motion (no jerky pauses).

#include <Stepper.h>

const int STEPS_PER_REVOLUTION = 200;
const int MIN_REVS = 1;
const int MAX_REVS = 100;                    // 100 mm if 1 mm/rev
const int POT_PIN_REVS = A3;
const int POT_PIN_SPEED = A4;
const float DISTANCE_PER_REVOLUTION = 1.0;   // mm per rev (set to your screw lead)
const int MAX_SPEED_RPM = 300;
const int MAX_POT_VAL = 1023;                // Arduino ADC max
const int MIN_POT_VAL = 0;

int potValRevs = 0;
int potValSpeed = 0;

Stepper myStepper(STEPS_PER_REVOLUTION, 8, 9, 10, 11);

void setup() {
  Serial.begin(9600);

  potValRevs = analogRead(POT_PIN_REVS);
  potValSpeed = analogRead(POT_PIN_SPEED);

  // Map knobs
  int revsToMove = map(potValRevs, MIN_POT_VAL, MAX_POT_VAL, MIN_REVS, MAX_REVS);
  int revSpeed = map(potValSpeed, MIN_POT_VAL, MAX_POT_VAL, -MAX_SPEED_RPM, MAX_SPEED_RPM);

  // Compute and display
  float speedMMPerSec = (revSpeed * DISTANCE_PER_REVOLUTION) / 60.0;
  int totalSteps = revsToMove * STEPS_PER_REVOLUTION;

  Serial.print("Speed (mm/s): ");
  Serial.println(speedMMPerSec);
  Serial.print("Distance (steps): ");
  Serial.println(totalSteps);

  // ==== ONE SMOOTH MOTION ====
  myStepper.setSpeed(abs(revSpeed));  // RPM
  int direction = (revSpeed < 0) ? -1 : 1;
  myStepper.step(direction * totalSteps);  // single continuous move

  setStepperIdle();  // optional: de-energize coils after the move
}

void setStepperIdle() {
  // De-energize coils for Arduino Stepper + 4-wire driver
  digitalWrite(8, LOW);
  digitalWrite(9, LOW);
  digitalWrite(10, LOW);
  digitalWrite(11, LOW);
}

void loop() {
  // Live telemetry only (no motion here)
  potValRevs = analogRead(POT_PIN_REVS);
  potValSpeed = analogRead(POT_PIN_SPEED);

  int revsToMove = map(potValRevs, MIN_POT_VAL, MAX_POT_VAL, MIN_REVS, MAX_REVS);
  int speedRPM = map(potValSpeed, MIN_POT_VAL, MAX_POT_VAL, -MAX_SPEED_RPM, MAX_SPEED_RPM);

  float speedMMPerSec = (speedRPM * DISTANCE_PER_REVOLUTION) / 60.0;
  float distanceToMoveMM = revsToMove * DISTANCE_PER_REVOLUTION;

  Serial.print("Speed (mm/s): ");
  Serial.println(speedMMPerSec);
  Serial.print("Distance (mm): ");
  Serial.println(distanceToMoveMM);

  delay(300);
}
