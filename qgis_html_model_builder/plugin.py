"""QGIS plugin entry point."""
from pathlib import Path
from qgis.PyQt.QtGui import QAction, QIcon


class ModelBuilderPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None

    def initGui(self):
        icon = QIcon(str(Path(__file__).resolve().parent / 'icon.png'))
        self.action = QAction(icon, 'HTML model builder', self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu('HTML model builder', self.action)
        self.iface.addToolBarIcon(self.action)

    def unload(self):
        if self.action:
            self.iface.removePluginMenu('HTML model builder', self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
        self.dialog = None

    def run(self):
        from .gui.main_dialog import ModelBuilderDialog
        if self.dialog is None:
            self.dialog = ModelBuilderDialog(self.iface)
        elif not self.dialog.isVisible():
            # The project may have changed while the dialog was closed.
            self.dialog.reset_defaults()
        else:
            self.dialog.refresh_layers()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
