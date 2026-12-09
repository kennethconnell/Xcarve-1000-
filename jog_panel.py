# jog_panel.py
import time
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtCore


class XCarveJogDock(QtGui.QDockWidget):
    def __init__(self, parent=None):
        super().__init__("X-Carve 1000 Live Control & Z-Probe", parent)
        self.setObjectName("XCarveJogDock")
        self.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea)

        self.ser = None
        self.poll_timer = QtCore.QTimer(self)
        self.poll_timer.timeout.connect(self.poll_status)

        self.setup_ui()
        self.refresh_ports()

    def setup_ui(self):
        container = QtGui.QWidget()
        layout = QtGui.QVBoxLayout(container)

        # 1. Serial Connection Bar
        conn_group = QtGui.QGroupBox("1. X-Controller Connection")
        conn_layout = QtGui.QHBoxLayout(conn_group)

        self.port_combo = QtGui.QComboBox()
        self.port_combo.setEditable(True)

        btn_refresh = QtGui.QPushButton("↻")
        btn_refresh.setFixedWidth(28)
        btn_refresh.setToolTip("Refresh serial ports")
        btn_refresh.clicked.connect(self.refresh_ports)

        self.btn_connect = QtGui.QPushButton("Connect")
        self.btn_connect.clicked.connect(self.toggle_connection)

        conn_layout.addWidget(self.port_combo, 1)
        conn_layout.addWidget(btn_refresh)
        conn_layout.addWidget(self.btn_connect)
        layout.addWidget(conn_group)

        # 2. Live DRO (Digital Readout)
        dro_group = QtGui.QGroupBox("2. Machine Status & Work Position")
        dro_layout = QtGui.QVBoxLayout(dro_group)

        self.state_label = QtGui.QLabel("State: Disconnected")
        self.state_label.setStyleSheet("font-weight: bold;")
        self.pos_label = QtGui.QLabel("X: 0.000   Y: 0.000   Z: 0.000")
        self.pos_label.setStyleSheet("font-family: monospace; font-size: 13px;")

        action_row = QtGui.QHBoxLayout()
        btn_home = QtGui.QPushButton("Home ($H)")
        btn_unlock = QtGui.QPushButton("Unlock ($X)")
        btn_stop = QtGui.QPushButton("STOP")
        btn_stop.setStyleSheet("background-color: #c62828; color: white; font-weight: bold;")

        btn_home.clicked.connect(lambda: self.send_cmd("$H"))
        btn_unlock.clicked.connect(lambda: self.send_cmd("$X"))
        btn_stop.clicked.connect(self.emergency_cancel_jog)

        action_row.addWidget(btn_home)
        action_row.addWidget(btn_unlock)
        action_row.addWidget(btn_stop)

        dro_layout.addWidget(self.state_label)
        dro_layout.addWidget(self.pos_label)
        dro_layout.addLayout(action_row)
        layout.addWidget(dro_group)

        # 3. X/Y/Z Jog Pad
        jog_group = QtGui.QGroupBox("3. Jog Controls")
        jog_vbox = QtGui.QVBoxLayout(jog_group)

        # Step Size & Feed Rate
        step_row = QtGui.QHBoxLayout()
        step_row.addWidget(QtGui.QLabel("Step (mm):"))
        self.step_combo = QtGui.QComboBox()
        self.step_combo.addItems(["0.1", "1.0", "10.0", "50.0"])
        self.step_combo.setCurrentText("10.0")

        step_row.addWidget(self.step_combo)
        step_row.addWidget(QtGui.QLabel("Speed:"))
        self.jog_feed_spin = QtGui.QSpinBox()
        self.jog_feed_spin.setRange(100, 5000)
        self.jog_feed_spin.setValue(2000)
        self.jog_feed_spin.setSuffix(" mm/m")
        step_row.addWidget(self.jog_feed_spin)
        jog_vbox.addLayout(step_row)

        # Directional Grid (X/Y on left, Z on right)
        grid = QtGui.QGridLayout()
        btn_yp = QtGui.QPushButton("Y+")
        btn_ym = QtGui.QPushButton("Y-")
        btn_xm = QtGui.QPushButton("X-")
        btn_xp = QtGui.QPushButton("X+")
        btn_zp = QtGui.QPushButton("Z+")
        btn_zm = QtGui.QPushButton("Z-")

        btn_yp.clicked.connect(lambda: self.jog("Y", 1))
        btn_ym.clicked.connect(lambda: self.jog("Y", -1))
        btn_xm.clicked.connect(lambda: self.jog("X", -1))
        btn_xp.clicked.connect(lambda: self.jog("X", 1))
        btn_zp.clicked.connect(lambda: self.jog("Z", 1))
        btn_zm.clicked.connect(lambda: self.jog("Z", -1))

        grid.addWidget(btn_yp, 0, 1)
        grid.addWidget(btn_xm, 1, 0)
        grid.addWidget(btn_xp, 1, 2)
        grid.addWidget(btn_ym, 2, 1)
        grid.addWidget(btn_zp, 0, 4)
        grid.addWidget(btn_zm, 2, 4)
        jog_vbox.addLayout(grid)

        # Work Zero Buttons (GRBL G10 L20 P1 sets active G54 work coordinate zero)
        zero_row = QtGui.QHBoxLayout()
        btn_zero_xy = QtGui.QPushButton("Zero XY")
        btn_zero_z = QtGui.QPushButton("Zero Z")
        btn_zero_all = QtGui.QPushButton("Zero All")

        btn_zero_xy.clicked.connect(lambda: self.send_cmd("G10 L20 P1 X0 Y0"))
        btn_zero_z.clicked.connect(lambda: self.send_cmd("G10 L20 P1 Z0"))
        btn_zero_all.clicked.connect(lambda: self.send_cmd("G10 L20 P1 X0 Y0 Z0"))

        zero_row.addWidget(btn_zero_xy)
        zero_row.addWidget(btn_zero_z)
        zero_row.addWidget(btn_zero_all)
        jog_vbox.addLayout(zero_row)
        layout.addWidget(jog_group)

        # 4. Inventables Z-Probe Touch Plate (G38.2)
        probe_group = QtGui.QGroupBox("4. Z-Probe Touch Plate (G38.2)")
        probe_layout = QtGui.QFormLayout(probe_group)

        self.plate_thick_spin = QtGui.QDoubleSpinBox()
        self.plate_thick_spin.setRange(0.1, 50.0)
        self.plate_thick_spin.setDecimals(2)
        self.plate_thick_spin.setValue(14.99)  # Standard Inventables brass touch plate height
        self.plate_thick_spin.setSuffix(" mm")

        btn_probe = QtGui.QPushButton("Run Z-Probe Sequence")
        btn_probe.setStyleSheet("background-color: #1565c0; color: white; font-weight: bold; padding: 6px;")
        btn_probe.clicked.connect(self.run_z_probe)

        probe_layout.addRow("Touch Plate Thickness:", self.plate_thick_spin)
        probe_layout.addRow("", btn_probe)
        layout.addWidget(probe_group)

        layout.addStretch()
        self.setWidget(container)
    def refresh_ports(self):
        self.port_combo.clear()
        try:
            import serial.tools.list_ports
            ports = [p.device for p in serial.tools.list_ports.comports()]
            self.port_combo.addItems(ports if ports else ["/dev/ttyUSB0", "/dev/ttyACM0", "COM3"])
        except ImportError:
            self.port_combo.addItems(["/dev/ttyUSB0", "/dev/ttyACM0", "COM3"])

    def toggle_connection(self):
        if self.ser and self.ser.is_open:
            self.poll_timer.stop()
            self.ser.close()
            self.ser = None
            self.btn_connect.setText("Connect")
            self.state_label.setText("State: Disconnected")
            return

        port = self.port_combo.currentText().strip()
        try:
            import serial
            self.ser = serial.Serial(port, 115200, timeout=0.2)
            time.sleep(2.0)  # Allow X-Controller / Arduino bootloader reset
            self.ser.reset_input_buffer()
            self.btn_connect.setText("Disconnect")
            self.state_label.setText("State: Connected (Idle)")
            self.poll_timer.start(250)  # Poll DRO every 250ms
            App.Console.PrintMessage(f"Connected to X-Carve on {port}\n")
        except ImportError:
            QtGui.QMessageBox.critical(self, "Missing pyserial", "Install pyserial into FreeCAD's Python environment.")
        except Exception as e:
            QtGui.QMessageBox.critical(self, "Connection Failed", str(e))

    def send_cmd(self, cmd):
        if not (self.ser and self.ser.is_open):
            App.Console.PrintWarning("X-Carve is not connected.\n")
            return False
        try:
            self.ser.write((cmd.strip() + "\n").encode("utf-8"))
            return True
        except Exception as e:
            App.Console.PrintError(f"Serial Write Error: {str(e)}\n")
            return False

    def jog(self, axis, direction):
        step = float(self.step_combo.currentText()) * direction
        feed = int(self.jog_feed_spin.value())
        # GRBL 1.1 real-time incremental jog command
        self.send_cmd(f"$J=G91 G21 {axis}{step:.3f} F{feed}")

    def emergency_cancel_jog(self):
        if self.ser and self.ser.is_open:
            # 0x85 is GRBL's real-time Jog Cancel byte; '!' is Feed Hold
            self.ser.write(b"\x85!")
            self.state_label.setText("State: HOLD / JOG CANCELED")

    def run_z_probe(self):
        if not (self.ser and self.ser.is_open):
            QtGui.QMessageBox.warning(self, "Not Connected", "Connect to your X-Controller first.")
            return

        buttons = QtGui.QMessageBox.StandardButton.Yes | QtGui.QMessageBox.StandardButton.No
        reply = QtGui.QMessageBox.question(
            self,
            "Confirm Z-Probe Setup",
            "1. Place the touch plate directly under the bit.\n"
            "2. Attach the banana plug / magnet clip to the collet.\n\n"
            "Start Z-Probe?",
            buttons
        )
        if reply != QtGui.QMessageBox.StandardButton.Yes:
            return

        plate_h = float(self.plate_thick_spin.value())
        retract_z = plate_h + 5.0

        # Pause background polling briefly while executing probe sequence
        self.poll_timer.stop()
        try:
            self.ser.reset_input_buffer()
            # 1. Probe downward max 25mm at 75 mm/min
            self.ser.write(b"G91 G21 G38.2 Z-25.0 F75\n")

            # Wait up to 20 seconds for probe contact ('ok' or 'ALARM')
            deadline = time.time() + 20.0
            probe_ok = False
            while time.time() < deadline:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if line.startswith("[PRB:") and ":1]" in line:
                    probe_ok = True
                elif line == "ok" and probe_ok:
                    break
                elif "ALARM" in line or "error" in line:
                    raise RuntimeError(f"Probe aborted by GRBL: {line}")

            if not probe_ok:
                raise RuntimeError("Z-Probe timed out before touching the plate.")

            # 2. Set current Z work coordinate to touch-plate thickness
            self.ser.write(f"G90 G10 L20 P1 Z{plate_h:.3f}\n".encode("utf-8"))
            time.sleep(0.1)

            # 3. Retract bit 5mm above the touch plate
            self.ser.write(f"G90 G0 Z{retract_z:.3f}\n".encode("utf-8"))
            App.Console.PrintMessage(f"Z-Probe complete! Z0 set using {plate_h}mm plate.\n")
        except Exception as e:
            QtGui.QMessageBox.critical(self, "Z-Probe Error", str(e))
        finally:
            self.poll_timer.start(250)

    def poll_status(self):
        if not (self.ser and self.ser.is_open):
            return
        try:
            self.ser.write(b"?")
            while self.ser.in_waiting:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if line.startswith("<") and line.endswith(">"):
                    parts = line[1:-1].split("|")
                    self.state_label.setText(f"State: {parts[0]}")
                    for part in parts[1:]:
                        if part.startswith(("WPos:", "MPos:")):
                            coords = part.split(":")[1].split(",")
                            if len(coords) >= 3:
                                self.pos_label.setText(
                                    f"X: {float(coords[0]):.3f}   Y: {float(coords[1]):.3f}   Z: {float(coords[2]):.3f}"
                                )
        except Exception:
            pass

    def closeEvent(self, event):
        self.poll_timer.stop()
        if self.ser and self.ser.is_open:
            self.ser.close()
        super().closeEvent(event)

