import tkinter as tk
from tkinter import messagebox
import threading
import queue
import math

import serial
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


class ArmApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Arduino Robotic Arm")
        self.root.geometry("950x650")

        self.ser = None
        self.messages = queue.Queue()
        self.reading = False
        self.angles = [90, 90, 90, 90]

        top = tk.Frame(root)
        top.pack(pady=8)

        tk.Label(top, text="Serial Port:").pack(side="left")
        self.port_entry = tk.Entry(top, width=10)
        self.port_entry.insert(0, "COM3")
        self.port_entry.pack(side="left", padx=5)

        self.connect_button = tk.Button(
            top, text="Connect", command=self.connect
        )
        self.connect_button.pack(side="left")

        self.status = tk.Label(root, text="Not connected", fg="red")
        self.status.pack()

        content = tk.Frame(root)
        content.pack(fill="both", expand=True)

        controls = tk.Frame(content)
        controls.pack(side="left", padx=15, pady=10)

        self.sliders = []
        names = ["BASE", "SHOULDER", "ELBOW", "GRIPPER"]

        for i, name in enumerate(names):
            tk.Label(controls, text=name).pack(anchor="w")
            slider = tk.Scale(
                controls, from_=0, to=180, orient="horizontal",
                length=280, command=lambda value: self.send_gesture()
            )
            slider.set(90)
            slider.pack()
            self.sliders.append(slider)

        buttons = tk.Frame(controls)
        buttons.pack(pady=12)

        for label, command in [
            ("Manual", "M"),
            ("Hold", "H"),
            ("Save Pose", "S"),
            ("Play Poses", "P"),
        ]:
            tk.Button(
                buttons, text=label, width=12,
                command=lambda cmd=command: self.send_command(cmd)
            ).pack(pady=3)

        self.angle_label = tk.Label(controls, text="Angles: 90, 90, 90, 90")
        self.angle_label.pack(pady=8)

        self.figure = plt.figure(figsize=(6, 5))
        self.ax = self.figure.add_subplot(111, projection="3d")
        self.canvas = FigureCanvasTkAgg(self.figure, master=content)
        self.canvas.get_tk_widget().pack(side="right", fill="both", expand=True)

        self.draw_arm()
        self.root.after(100, self.check_messages)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def connect(self):
        port = self.port_entry.get().strip()
        try:
            self.ser = serial.Serial(port, 9600, timeout=0.2)
            self.reading = True
            threading.Thread(target=self.read_serial, daemon=True).start()
            self.status.config(text=f"Connected to {port}", fg="green")
            self.connect_button.config(state="disabled")
        except Exception as error:
            messagebox.showerror("Connection error", str(error))

    def read_serial(self):
        while self.reading and self.ser:
            try:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    self.messages.put(line)
            except Exception:
                break

    def send_command(self, command):
        if self.ser and self.ser.is_open:
            try:
                self.ser.write((command + "\n").encode())
            except Exception as error:
                messagebox.showerror("Send error", str(error))
        else:
            messagebox.showinfo("Notice", "Connect to Arduino first.")

    def send_gesture(self):
        values = [slider.get() for slider in self.sliders]
        self.angles = values
        self.angle_label.config(text="Angles: " + ", ".join(map(str, values)))

        if self.ser and self.ser.is_open:
            command = "G," + ",".join(map(str, values)) + "\n"
            try:
                self.ser.write(command.encode())
            except Exception:
                pass

        self.draw_arm()

    def check_messages(self):
        while not self.messages.empty():
            line = self.messages.get()

            # Arduino telemetry format: angle1,angle2,angle3,angle4
            parts = line.split(",")
            if len(parts) == 4:
                try:
                    self.angles = [int(float(value)) for value in parts]
                    for slider, angle in zip(self.sliders, self.angles):
                        slider.set(angle)
                    self.angle_label.config(
                        text="Angles: " + ", ".join(map(str, self.angles))
                    )
                    self.draw_arm()
                except ValueError:
                    pass
            elif line.startswith("#"):
                self.status.config(text=line, fg="blue")

        self.root.after(100, self.check_messages)

    def draw_arm(self):
        base, shoulder, elbow, gripper = self.angles

        base = math.radians(base)
        shoulder = math.radians(shoulder - 90)
        elbow = math.radians(elbow - 90)

        length1, length2 = 3.5, 2.8
        z0 = 1.0

        r1 = length1 * math.cos(shoulder)
        z1 = z0 + length1 * math.sin(shoulder)
        r2 = r1 + length2 * math.cos(shoulder + elbow)
        z2 = z1 + length2 * math.sin(shoulder + elbow)

        points = [
            (0, 0, 0),
            (0, 0, z0),
            (r1 * math.cos(base), r1 * math.sin(base), z1),
            (r2 * math.cos(base), r2 * math.sin(base), z2),
        ]

        self.ax.clear()
        self.ax.plot(
            [p[0] for p in points],
            [p[1] for p in points],
            [p[2] for p in points],
            "-o", linewidth=6, markersize=9, color="darkorange"
        )

        spread = 0.3 + gripper / 180
        self.ax.plot(
            [points[3][0], points[3][0] + spread * math.cos(base + 0.5)],
            [points[3][1], points[3][1] + spread * math.sin(base + 0.5)],
            [points[3][2], points[3][2] + 0.3],
            color="black", linewidth=3
        )
        self.ax.plot(
            [points[3][0], points[3][0] + spread * math.cos(base - 0.5)],
            [points[3][1], points[3][1] + spread * math.sin(base - 0.5)],
            [points[3][2], points[3][2] - 0.3],
            color="black", linewidth=3
        )

        self.ax.set_xlim(-7, 7)
        self.ax.set_ylim(-7, 7)
        self.ax.set_zlim(0, 8)
        self.ax.set_xlabel("X")
        self.ax.set_ylabel("Y")
        self.ax.set_zlabel("Z")
        self.ax.set_title("Robotic Arm 3D View")
        self.canvas.draw_idle()

    def close(self):
        self.reading = False
        if self.ser and self.ser.is_open:
            self.ser.close()
        self.root.destroy()


root = tk.Tk()
app = ArmApp(root)
root.mainloop()