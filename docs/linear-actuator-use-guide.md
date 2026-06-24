# Linear Actuator Use Guide

## Diagram

![Linear actuator hardware setup](images/linear-actuator-hardware.png)

## Parts

- 10 cm linear actuator
- Arduino UNO
- Bread board with two knobs controlling speed and distance
- Power source (the metal box with circular grating)
- L298N Motor controller (red plate)
- Brown force sensor holder plate (not pictured)
  - This 3D-printed part should be screwed into the moving platform and has 4 holes that may allow it to secure the Imada force sensor to it

## How to Use

### Hardware Check

1. Make sure the pins are all connected as in the diagram picture (it's mostly just the Arduino pins that may fall out sometimes, so check that).
2. For the linear actuator, make sure the black moving platform is centered in the rail by turning the lead screw.
   - This should ensure that when you turn on the device, the platform won't potentially run against the edges of the rail/outside its working range of motion and destroy itself.
3. Plug in the power source to an outlet, being ready to unplug if the moving platform is nearing the edge.
4. Make sure the linear actuator itself is secured, which may be done by simply holding it down or weighing it down significantly.

### How to Run the Software

1. Download the [Arduino IDE](https://www.arduino.cc/en/software).
2. Plug in the Arduino to your computer using the blue cable (you will need a USB-A port).
3. In the Arduino IDE, make a new file/sketch and paste in the code from [`arduino/PotControlledMove/PotControlledMove.ino`](../arduino/PotControlledMove/PotControlledMove.ino).

   This sketch reads two potentiometers — one for distance (1–30 revolutions), one for constant speed (±300 RPM) — and moves the stepper in jerky segments with pauses, printing live values to the Serial Monitor.

4. Reset the linear actuator moving platform to the center.
5. Upload the code to the Arduino.
6. Upon first uploading the code, the moving platform should move as much as is read out by the two analog knobs on the breadboard.
7. You should see in the Arduino IDE Serial Monitor a constant feed of what it's reading from the analog knobs, which indicate how fast (it may be in the negative direction as well) and how far it will move the linear actuator.
8. You may start moving the linear actuator by pressing the red reset button on the Arduino UNO board.
9. Always be ready to unplug the power source in case the moving platform is about to reach the edge of the rail.

## How to Move It

- Having a **positive speed** (turning the speed knob clockwise) moves the slider **toward** the motor.
- Having a **negative speed** (turning the speed knob counter-clockwise) moves the slider **away from** the motor.

### Moving a Fixed 10 cm Range

To move within a fixed 10 cm (100 mm) range each time — as a single smooth motion rather than jerky segments — upload [`arduino/FixedDistanceMove/FixedDistanceMove.ino`](../arduino/FixedDistanceMove/FixedDistanceMove.ino) instead. This version scales the distance knob to 1–100 mm (at 1 mm/rev) and performs one continuous move rather than pausing partway through.

> 💡 If your lead screw has a different pitch than 1 mm/rev, update `DISTANCE_PER_REVOLUTION` in the sketch to match.

---

**Used by:** [Part 1.4, Step 3 — Run the Experiment](01-camera-setup-and-recording.md#step-3-run-the-experiment)
