# xcarve_commands.py
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtCore

class SetupBedCommand:
    def GetResources(self):
        return {
            "MenuText": "1. Setup X-Carve 1000 Bed",
            "ToolTip": "Creates a 750x750mm virtual wasteboard boundary"
        }

    def Activated(self):
        doc = App.ActiveDocument or App.newDocument("XCarve_Project")
        if doc.getObject("XCarve_Wasteboard"):
            App.Console.PrintWarning("Wasteboard already exists.\n")
            return
        
        # X-Carve 1000mm machine has a ~750mm x 750mm cutting area
        board = doc.addObject("Part::Box", "XCarve_Wasteboard")
        board.Length = 750.0
        board.Width = 750.0
        board.Height = 18.0
        board.Placement.Base = App.Vector(0, 0, -18.0)
        
        if App.GuiUp:
            board.ViewObject.Transparency = 75
            board.ViewObject.ShapeColor = (0.6, 0.4, 0.2)
            Gui.SendMsgToActiveView("ViewFit")
        doc.recompute()

    def IsActive(self):
        return True


class QuickJobCommand:
    def GetResources(self):
        return {
            "MenuText": "2. Create GRBL Job",
            "ToolTip": "Creates a CAM Job pre-configured for X-Carve GRBL"
        }

    def Activated(self):
        sel = Gui.Selection.getSelection()
        if not sel:
            QtGui.QMessageBox.warning(None, "Selection Error", "Select a 3D body or extruded shape first.")
            return
        
        try:
            import Path.Main.Job as PathJob
            import Path.Main.Gui.Job as PathJobGui
            
            # Create job from selected model
            job = PathJob.Create("XCarve_Job", sel, None)
            if App.GuiUp and job.ViewObject:
                job.ViewObject.Proxy = PathJobGui.ViewProvider(job.ViewObject)

            job.PostProcessor = "grbl"
            job.PostProcessorOutputFile = "xcarve_output.nc"
            
            # Set X/Y extensions to 0, ensure Z height > 0 for 2D shapes
            job.Stock.ExtXneg = 0.0
            job.Stock.ExtXpos = 0.0
            job.Stock.ExtYneg = 0.0
            job.Stock.ExtYpos = 0.0
            job.Stock.ExtZpos = 0.0
            if job.Stock.Shape.BoundBox.ZLength <= 0.01:
                job.Stock.ExtZneg = 12.7
            else:
                job.Stock.ExtZneg = 0.0
            
            App.ActiveDocument.recompute()
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(job)
            Gui.ActiveDocument.setEdit(job.Name)
        except Exception as e:
            App.Console.PrintError(f"Failed to create CAM Job: {str(e)}\n")

    def IsActive(self):
        return App.ActiveDocument is not None


class SendGRBLCommand:
    def GetResources(self):
        return {
            "MenuText": "3. Carve (Send G-Code)",
            "ToolTip": "Connect to X-Controller via USB Serial and stream G-Code"
        }

    def Activated(self):
        dialog = GRBLSenderDialog()
        dialog.exec_()

    def IsActive(self):
        return True


class GRBLSenderDialog(QtGui.QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("X-Carve 1000 GRBL Sender")
        self.resize(350, 220)
        layout = QtGui.QVBoxLayout(self)

        # Port input
        port_layout = QtGui.QHBoxLayout()
        port_layout.addWidget(QtGui.QLabel("Serial Port (e.g. COM3 or /dev/ttyUSB0):"))
        self.port_input = QtGui.QLineEdit("COM3")
        port_layout.addWidget(self.port_input)
        layout.addLayout(port_layout)

        # Jog / Homing Controls
        jog_layout = QtGui.QHBoxLayout()
        btn_home = QtGui.QPushButton("Home ($H)")
        btn_zero = QtGui.QPushButton("Set XY Zero (G92 X0 Y0)")
        btn_home.clicked.connect(lambda: self.send_single_cmd("$H"))
        btn_zero.clicked.connect(lambda: self.send_single_cmd("G92 X0 Y0 Z0"))
        jog_layout.addWidget(btn_home)
        jog_layout.addWidget(btn_zero)
        layout.addLayout(jog_layout)

        # File Stream Button
        btn_stream = QtGui.QPushButton("Load .nc File & Start Carve")
        btn_stream.clicked.connect(self.stream_file)
        layout.addWidget(btn_stream)

        self.status_label = QtGui.QLabel("Status: Ready")
        layout.addWidget(self.status_label)

    def send_single_cmd(self, cmd):
        try:
            import serial
            import time
            with serial.Serial(self.port_input.text(), 115200, timeout=2) as ser:
                time.sleep(2) # Wait for GRBL wake-up
                ser.write((cmd + "\n").encode("utf-8"))
                resp = ser.readline().decode("utf-8").strip()
                self.status_label.setText(f"Sent {cmd} -> {resp}")
        except ImportError:
            self.status_label.setText("Error: pyserial not installed in FreeCAD Python.")
        except Exception as e:
            self.status_label.setText(f"Connection Error: {str(e)}")

    def stream_file(self):
        file_path, _ = QtGui.QFileDialog.getOpenFileName(self, "Select G-Code", "", "G-Code (*.nc *.gcode)")
        if not file_path:
            return
        try:
            import serial
            import time
            with serial.Serial(self.port_input.text(), 115200, timeout=2) as ser:
                time.sleep(2)
                ser.flushInput()
                with open(file_path, "r") as f:
                    for line in f:
                        clean = line.strip()
                        if clean and not clean.startswith("("):
                            ser.write((clean + "\n").encode("utf-8"))
                            ser.readline() # Wait for 'ok'
            self.status_label.setText("Carve Complete!")
        except Exception as e:
            self.status_label.setText(f"Stream Error: {str(e)}")

class EaselMapperCommand:
    def GetResources(self):
        return {
            "MenuText": "2. Easel 2.5D Cut Mapper",
            "ToolTip": "Open Easel-style Cut Depth & Material Preset panel"
        }

    def Activated(self):
        import easel_panel
        panel = easel_panel.EaselTaskPanel()
        Gui.Control.showDialog(panel)

    def IsActive(self):
        return App.ActiveDocument is not None

class JogPanelCommand:
    def GetResources(self):
        return {
            "MenuText": "3. Live Jog & Z-Probe",
            "ToolTip": "Toggle dockable X-Controller jog and Z-probe panel"
        }

    def Activated(self):
        import jog_panel
        mw = Gui.getMainWindow()
        existing = mw.findChild(jog_panel.QtGui.QDockWidget, "XCarveJogDock")
        if existing:
            existing.setVisible(not existing.isVisible())
        else:
            dock = jog_panel.XCarveJogDock(mw)
            mw.addDockWidget(jog_panel.QtCore.Qt.RightDockWidgetArea, dock)

    def IsActive(self):
        return True

Gui.addCommand("XCarve_JogPanel", JogPanelCommand())
Gui.addCommand("XCarve_EaselMapper", EaselMapperCommand())
Gui.addCommand("XCarve_SetupBed", SetupBedCommand())
Gui.addCommand("XCarve_QuickJob", QuickJobCommand())
Gui.addCommand("XCarve_SendGRBL", SendGRBLCommand())

