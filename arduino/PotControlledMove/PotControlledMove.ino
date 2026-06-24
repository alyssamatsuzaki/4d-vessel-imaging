// Controls a stepper motor using two knobs: one for distance (1-30 revs), one for constant speed (+/-300 RPM).
// Movement is split into jerky segments with pauses; live values shown via Serial Monitor.

#include <Stepper.h>

const int STEPS_PER_REVOLUTION = 200;
const int MIN_REVS = 1;                      // Minimum revolutions to move
const int MAX_REVS = 30;                     // Maximum revolutions to move
const int POT_PIN_REVS = A3;                 // Potentiometer pin for revolutions
const int POT_PIN_SPEED = A4;                // Potentiometer pin for speed
const float DISTANCE_PER_REVOLUTION = 1.0;   // Distance in mm per revolution for T6*1 screw
const int MAX_SPEED_RPM = 300;               // Maximum speed in RPM
const int MAX_POT_VAL = 1024;                // Maximum potentiometer value
const int MIN_POT_VAL = 0;                   // Minimum potentiometer value
const int NUM_JERKS = 1;                     // Number of pauses during motion
const int PAUSE_TIME = 500;                  // Pause duration in milliseconds

int potValRevs = 0;   // Variable to store potentiometer value for revolutions
int potValSpeed = 0;  // Variable to store potentiometer value for speed

Stepper myStepper(STEPS_PER_REVOLUTION, 8, 9, 10, 11);

void setup() {
  Serial.begin(9600);

  // Initial read of potentiometers
  potValRevs = analogRead(POT_PIN_REVS);
  potValSpeed = analogRead(POT_PIN_SPEED);

  // Map potentiometer values to revolutions and speed
  int revsToMove = map(potValRevs, MIN_POT_VAL, MAX_POT_VAL, MIN_REVS, MAX_REVS + 1);
  int revSpeed = map(potValSpeed, MIN_POT_VAL, MAX_POT_VAL, -MAX_SPEED_RPM, MAX_SPEED_RPM);

  // Convert speed from RPM to mm/s
  float speedMMPerSec = (revSpeed * DISTANCE_PER_REVOLUTION) / 60.0;

  // Calculate total steps to move
  int totalSteps = revsToMove * STEPS_PER_REVOLUTION;

  // Display current settings
  Serial.print("Speed (mm/s): ");
  Serial.println(speedMMPerSec);
  Serial.print("Distance (steps): ");
  Serial.println(totalSteps);

  // Perform motion with pauses
  moveWithPauses(totalSteps, revSpeed);
  setStepperIdle();  // Set motor to idle after movement
}

void moveWithPauses(int totalSteps, int speedRPM) {
  int stepsPerPause = totalSteps / NUM_JERKS;  // Steps to move before each pause
  myStepper.setSpeed(abs(speedRPM));           // Set motor speed

  for (int i = 0; i < NUM_JERKS; i++) {
    if (speedRPM < 0) {
      myStepper.step(-stepsPerPause);
    } else {
      myStepper.step(stepsPerPause);
    }
    delay(PAUSE_TIME);  // Pause after moving a segment
  }

  // Move any remaining steps (in case totalSteps % NUM_JERKS != 0)
  int remainingSteps = totalSteps % NUM_JERKS;
  if (speedRPM < 0) {
    myStepper.step(-remainingSteps);
  } else {
    myStepper.step(remainingSteps);
  }
}

void setStepperIdle() {
  digitalWrite(8, LOW);
  digitalWrite(9, LOW);
  digitalWrite(10, LOW);
  digitalWrite(11, LOW);
}

void loop() {
  // Continuously read potentiometer values
  potValRevs = analogRead(POT_PIN_REVS);
  potValSpeed = analogRead(POT_PIN_SPEED);

  // Map potentiometer values to revolutions and speed
  int revsToMove = map(potValRevs, MIN_POT_VAL, MAX_POT_VAL, MIN_REVS, MAX_REVS);
  int speedRPM = map(potValSpeed, MIN_POT_VAL, MAX_POT_VAL, -MAX_SPEED_RPM, MAX_SPEED_RPM);

  // Convert speed from RPM to mm/s
  float speedMMPerSec = (speedRPM * DISTANCE_PER_REVOLUTION) / 60.0;

  // Calculate distance in mm
  float distanceToMoveMM = revsToMove * DISTANCE_PER_REVOLUTION;

  // Display current speed in mm/s and distance in mm
  Serial.print("Speed (mm/s): ");
  Serial.println(speedMMPerSec);
  Serial.print("Distance (mm): ");
  Serial.println(distanceToMoveMM);

  delay(500);  // Short delay to stabilize serial output
}
