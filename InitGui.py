# InitGui.py
import FreeCADGui as Gui

class XCarveWorkbench(Gui.Workbench):
    MenuText = "X-Carve 1000"
    ToolTip = "Easel-style 2.5D CAM and GRBL sender for X-Carve 1000"

    def Initialize(self):
        import xcarve_commands
        self.command_list = [
            "XCarve_SetupBed",
            "XCarve_EaselMapper",
            "XCarve_QuickJob",
            "XCarve_SendGRBL"
        ]
        self.appendToolbar("X-Carve Tools", self.command_list)
        self.appendMenu("X-Carve 1000", self.command_list)

    def Activated(self):
        pass

    def Deactivated(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"

Gui.addWorkbench(XCarveWorkbench())

