# Arduino Robotic Arm

I built and simulated a four-axis robotic arm controlled by an Arduino Nano. The project includes potentiometer control, a desktop interface, hand tracking through a camera, saved poses, and a Proteus simulation.

## Project layout

- `firmware/RobotArm_Nano.ino` — Arduino control code.
- `desktop/main.py` — desktop interface with sliders and a 3D view.
- `desktop/camera_control.py` — camera hand tracking control.
- `desktop/requirements.txt` — Python packages for the desktop tools.
- `proteus/robot_arm.pdsprj` — Proteus project.
- `reports/` — Arabic and English reports.

## Run

1. Install the Arduino Servo library and upload the firmware to an Arduino Nano.
2. Install the packages with `python -m pip install -r desktop/requirements.txt`.
3. Run `python desktop/main.py` for slider control, or `python desktop/camera_control.py` for camera control.
4. If needed, change the serial port in the Python file to match your setup. The camera controller also downloads the MediaPipe hand model the first time it runs.

The firmware uses servo pins 3, 5, 6, and 9; potentiometers A0–A3; save and play buttons on pins 2 and 4; an emergency-stop button on pin 7; and the status LED on pin 13.

The reports in this public copy have student numbers and other personal identifiers removed.
