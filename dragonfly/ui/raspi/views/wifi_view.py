"""
dragonfly/ui/raspi/views/wifi_view.py - Backward-compatible facade re-export.

The monolithic 2,658-line WiFiView was modularized into dragonfly/ui/raspi/views/wifi/.
"""

from dragonfly.ui.raspi.views.wifi import WiFiView

__all__ = ["WiFiView"]
