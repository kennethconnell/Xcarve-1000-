# easel_panel.py
import os
import json
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui, QtCore

PRESETS_PATH = os.path.join(os.path.dirname(__file__), "presets.json")

class EaselTaskPanel:
    def __init__(self):
        self.form = QtGui.QWidget()
        self.form.setWindowTitle("Easel 2.5D Cut & Material Mapper")
        self.presets = self.load_presets()
        self.setup_ui()

    def load_presets(self):
        with open(PRESETS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)["materials"]

    def setup_ui(self):
        layout = QtGui.QVBoxLayout(self.form)

        # 1. Material & Bit Selection
        mat_group = QtGui.QGroupBox("1. Material & Bit Preset")
        mat_layout = QtGui.QFormLayout(mat_group)

        self.mat_combo = QtGui.QComboBox()
        self.mat_combo.addItems(list(self.presets.keys()))
        self.mat_combo.currentTextChanged.connect(self.on_material_changed)

        self.bit_combo = QtGui.QComboBox()
        self.bit_combo.currentTextChanged.connect(self.update_preset_summary)

        self.thick_spin = QtGui.QDoubleSpinBox()
        self.thick_spin.setRange(0.5, 100.0)
        self.thick_spin.setSuffix(" mm")
        self.thick_spin.valueChanged.connect(self.on_thickness_changed)

        self.preset_info = QtGui.QLabel("")
        self.preset_info.setWordWrap(True)

        mat_layout.addRow("Material:", self.mat_combo)
        mat_layout.addRow("Stock Thickness:", self.thick_spin)
        mat_layout.addRow("Bit:", self.bit_combo)
        mat_layout.addRow("Feeds/Speeds:", self.preset_info)
        layout.addWidget(mat_group)

        # 2. 2.5D Cut Depth Mapper
        cut_group = QtGui.QGroupBox("2. Cut Depth & Path Type (Select 2D Shape)")
        cut_layout = QtGui.QFormLayout(cut_group)

        self.cut_type_combo = QtGui.QComboBox()
        self.cut_type_combo.addItems([
            "Pocket (Clear Inside)",
            "Outline - Outside",
            "Outline - Inside",
            "Outline - On Path"
        ])

        self.depth_slider = QtGui.QSlider(QtCore.Qt.Horizontal)
        self.depth_slider.setMinimum(0)
        self.depth_slider.setMaximum(127) # Scaled by 10x (0.1mm steps)
        self.depth_slider.setValue(30)
        self.depth_slider.valueChanged.connect(self.on_slider_changed)

        self.depth_spin = QtGui.QDoubleSpinBox()
        self.depth_spin.setRange(0.0, 100.0)
        self.depth_spin.setSingleStep(0.1)
        self.depth_spin.setSuffix(" mm")
        self.depth_spin.setValue(3.0)
        self.depth_spin.valueChanged.connect(self.on_spin_changed)

        depth_row = QtGui.QHBoxLayout()
        depth_row.addWidget(self.depth_slider)
        depth_row.addWidget(self.depth_spin)

        btn_cut_through = QtGui.QPushButton("Set Full Cut-Through Depth")
        btn_cut_through.clicked.connect(lambda: self.depth_spin.setValue(self.thick_spin.value()))

        cut_layout.addRow("Cut Type:", self.cut_type_combo)
        cut_layout.addRow("Cut Depth:", depth_row)
        cut_layout.addRow("", btn_cut_through)
        # Holding Tabs (Bridges) UI
        self.tabs_check = QtGui.QCheckBox("Add Holding Tabs (Auto-enables on full cut-through)")
        self.tabs_check.setChecked(True)

        tab_params_layout = QtGui.QHBoxLayout()
        self.tab_count_spin = QtGui.QSpinBox()
        self.tab_count_spin.setRange(2, 20)
        self.tab_count_spin.setValue(4)
        self.tab_count_spin.setPrefix("Count: ")

        self.tab_width_spin = QtGui.QDoubleSpinBox()
        self.tab_width_spin.setRange(1.0, 25.0)
        self.tab_width_spin.setValue(6.0)
        self.tab_width_spin.setSuffix(" mm W")

        self.tab_height_spin = QtGui.QDoubleSpinBox()
        self.tab_height_spin.setRange(0.5, 10.0)
        self.tab_height_spin.setValue(2.0)
        self.tab_height_spin.setSuffix(" mm H")

        tab_params_layout.addWidget(self.tab_count_spin)
        tab_params_layout.addWidget(self.tab_width_spin)
        tab_params_layout.addWidget(self.tab_height_spin)

        cut_layout.addRow("", self.tabs_check)
        cut_layout.addRow("Tab Size:", tab_params_layout)      
        layout.addWidget(cut_group)

        # 3. Generate Toolpath Action
        self.btn_apply = QtGui.QPushButton("Apply Depth & Generate X-Carve Toolpath")
        self.btn_apply.setStyleSheet("font-weight: bold; padding: 8px; background-color: #2e7d32; color: white;")
        self.btn_apply.clicked.connect(self.generate_toolpath)
        layout.addWidget(self.btn_apply)

        # Initialize defaults
        self.on_material_changed(self.mat_combo.currentText())

    def on_material_changed(self, mat_name):
        mat_data = self.presets[mat_name]
        self.thick_spin.setValue(mat_data["thickness_mm"])
        self.bit_combo.clear()
        self.bit_combo.addItems(list(mat_data["bits"].keys()))
        self.update_preset_summary()

    def on_thickness_changed(self, val):
        self.depth_slider.setMaximum(int(val * 10))
        self.depth_spin.setMaximum(val)

    def update_preset_summary(self):
        mat = self.mat_combo.currentText()
        bit = self.bit_combo.currentText()
        if not mat or not bit:
            return
        b = self.presets[mat]["bits"][bit]
        self.preset_info.setText(
            f"Feed: {b['feed_mm_min']} mm/min | Plunge: {b['plunge_mm_min']} mm/min | "
            f"Stepdown: {b['stepdown_mm']} mm | {b['spindle_rpm']} RPM"
        )

    def on_slider_changed(self, val):
        self.depth_spin.blockSignals(True)
        self.depth_spin.setValue(val / 10.0)
        self.depth_spin.blockSignals(False)
        self.preview_depth_shading()

    def on_spin_changed(self, val):
        self.depth_slider.blockSignals(True)
        self.depth_slider.setValue(int(val * 10))
        self.depth_slider.blockSignals(False)
        self.preview_depth_shading()

    def preview_depth_shading(self):
        """Mimics Easel's grayscale shading: deeper cuts appear darker."""
        sel = Gui.Selection.getSelection()
        if not sel:
            return
        ratio = min(1.0, self.depth_spin.value() / max(0.1, self.thick_spin.value()))
        shade = max(0.1, 0.9 - (ratio * 0.8)) # 0.9 (light gray) down to 0.1 (near black)
        for obj in sel:
            if hasattr(obj, "ViewObject"):
                obj.ViewObject.ShapeColor = (shade, shade, shade)

    def get_or_create_job(self, doc, base_shapes):
        import Path.Main.Job as PathJob
        job = doc.getObject("XCarve_Job")
        if not job:
            job = PathJob.Create("XCarve_Job", base_shapes, None)
            job.PostProcessor = "grbl"
            job.PostProcessorOutputFile = "xcarve_output.nc"
            
            # Ensure non-zero stock height even for flat 2D sketches/wires
            stock_thickness = max(1.0, float(self.thick_spin.value()))
            job.Stock.ExtXneg = 0.0
            job.Stock.ExtXpos = 0.0
            job.Stock.ExtYneg = 0.0
            job.Stock.ExtYpos = 0.0
            job.Stock.ExtZpos = 0.0
            job.Stock.ExtZneg = stock_thickness
        return job

    def configure_tool_controller(self, job, bit_name, bit_specs):
        tc_name = f"TC_{bit_specs['diameter_mm']}mm"

        # 1. Return existing matching controller if already configured
        for existing_tc in job.Tools.Group:
            if existing_tc.Label == tc_name:
                return existing_tc

        # 2. Reuse the default controller created automatically by PathJob.Create()
        if job.Tools.Group:
            tc = job.Tools.Group[0]
            # If the first controller was already renamed to another bit, duplicate it
            if tc.Label.startswith("TC_") and tc.Label != tc_name:
                tc = App.ActiveDocument.copyObject(tc, True)
                job.Proxy.addToolController(tc)

            tc.Label = tc_name
            tc.HorizFeed = f"{bit_specs['feed_mm_min']} mm/min"
            tc.VertFeed = f"{bit_specs['plunge_mm_min']} mm/min"
            tc.SpindleSpeed = bit_specs["spindle_rpm"]

            # Update diameter on the attached ToolBit object
            if getattr(tc, "Tool", None):
                tc.Tool.Label = f"Bit_{bit_specs['diameter_mm']}mm"
                if hasattr(tc.Tool, "Diameter"):
                    tc.Tool.Diameter = float(bit_specs["diameter_mm"])
                elif hasattr(tc.Tool, "diameter"):
                    tc.Tool.diameter = float(bit_specs["diameter_mm"])
            return tc

        raise RuntimeError("PathJob did not initialize a default ToolController.")
    def apply_holding_tabs(self, doc, profile_op):
        """Wraps an Outside Profile operation with FreeCAD's Tag Dressup (Holding Tabs)."""
        try:
            # FreeCAD 1.0 / 1.1 Tag Dressup module path
            try:
                import Path.Dressup.Tag as PathTag
            except ImportError:
                from PathScripts import PathDressupTag as PathTag

            doc.recompute()  # Base profile toolpath must exist before tagging
            tag_op = PathTag.Create(profile_op)
            tag_op.Label = f"Tabs_{profile_op.Label}"

            # Set tab geometry (width, height, and trapezoidal ramp angle)
            if hasattr(tag_op, "Width"):
                tag_op.Width = float(self.tab_width_spin.value())
            if hasattr(tag_op, "Height"):
                tag_op.Height = float(self.tab_height_spin.value())
            if hasattr(tag_op, "Angle"):
                tag_op.Angle = 45.0

            # Generate evenly spaced tab positions around the perimeter
            if hasattr(tag_op, "Proxy") and hasattr(tag_op.Proxy, "generateTags"):
                tag_op.Proxy.generateTags(tag_op, count=int(self.tab_count_spin.value()))

            doc.recompute()
            App.Console.PrintMessage(
                f"Added {self.tab_count_spin.value()} holding tabs "
                f"({self.tab_width_spin.value()}mm x {self.tab_height_spin.value()}mm).\n"
            )
            return tag_op
        except Exception as e:
            App.Console.PrintWarning(f"Could not auto-generate holding tabs: {str(e)}\n")
            return profile_op

    def generate_toolpath(self):
        sel = Gui.Selection.getSelection()
        if not sel:
            QtGui.QMessageBox.warning(None, "No Shape Selected", "Select at least one 2D Sketch, Wire, or Face.")
            return

        doc = App.ActiveDocument
        mat = self.mat_combo.currentText()
        bit_name = self.bit_combo.currentText()
        bit_specs = self.presets[mat]["bits"][bit_name]
        cut_depth = self.depth_spin.value()
        cut_type = self.cut_type_combo.currentText()

        try:
            job = self.get_or_create_job(doc, sel)
            tc = self.configure_tool_controller(job, bit_name, bit_specs)

            if "Pocket" in cut_type:
                import Path.Op.Pocket as PathPocket
                op = PathPocket.Create(f"Pocket_{cut_depth}mm", obj=None, parentJob=job)
                op.CutMode = "Climb"
                op.StepOver = 40
            else:
                import Path.Op.Profile as PathProfile
                op = PathProfile.Create(f"Profile_{cut_depth}mm", obj=None, parentJob=job)
                if "Outside" in cut_type:
                    op.Side = "Outside"
                    op.UseComp = True
                elif "Inside" in cut_type:
                    op.Side = "Inside"
                    op.UseComp = True
                else:
                    op.Side = "Outside"
                    op.UseComp = False # Cuts directly on vector line

            op.Base = [(obj, "") for obj in sel]
            op.ToolController = tc
            op.StartDepth = 0.0
            op.FinalDepth = -abs(cut_depth)
            op.StepDown = bit_specs["stepdown_mm"]

            doc.recompute()

            # Auto-apply holding tabs on full-depth Outline cuts when checked
            is_outline = "Outline" in cut_type
            is_full_depth = cut_depth >= (self.thick_spin.value() - 0.1)
            if is_outline and is_full_depth and self.tabs_check.isChecked():
                self.apply_holding_tabs(doc, op)

            App.Console.PrintMessage(f"Created {cut_type} at {cut_depth}mm depth using {bit_name}.\n")
            
        except Exception as e:
            App.Console.PrintError(f"Toolpath Generation Error: {str(e)}\n")

    def getStandardButtons(self):
        return QtGui.QDialogButtonBox.Close
