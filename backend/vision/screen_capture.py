import io
import base64
from typing import Tuple, Optional, List, Dict, Any
from PIL import Image, ImageGrab
import mss
from backend.config import config

class ScreenCapturer:
    """Multi-Monitor Aware Screen Capturer with MSS and GDI fallbacks."""

    def __init__(self):
        self._sct = None
        self.active_monitor_index = 1  # 1 = Primary monitor, 0 = All spanning monitors
        self.width = 1920
        self.height = 1080
        self._init_mss()

    def _init_mss(self):
        try:
            if self._sct is None:
                self._sct = mss.mss()
            monitors = self._sct.monitors
            if len(monitors) > 1:
                target = monitors[self.active_monitor_index] if self.active_monitor_index < len(monitors) else monitors[1]
                self.width = target["width"]
                self.height = target["height"]
            elif len(monitors) == 1:
                self.width = monitors[0]["width"]
                self.height = monitors[0]["height"]
        except Exception:
            self._sct = None
            self.width = 1920
            self.height = 1080

    def list_monitors(self) -> List[Dict[str, Any]]:
        """Lists all connected monitors with dimensions, position, and primary status."""
        self._init_mss()
        result = []
        if self._sct and self._sct.monitors:
            for idx, m in enumerate(self._sct.monitors):
                is_all = (idx == 0)
                name = "All Displays (Combined Canvas)" if is_all else f"Display {idx}{' (Primary)' if idx == 1 else ''}"
                result.append({
                    "index": idx,
                    "name": name,
                    "left": m.get("left", 0),
                    "top": m.get("top", 0),
                    "width": m.get("width", 1920),
                    "height": m.get("height", 1080),
                    "is_primary": (idx == 1),
                    "is_active": (idx == self.active_monitor_index)
                })
        else:
            # Fallback single monitor
            result.append({
                "index": 1,
                "name": "Display 1 (Primary)",
                "left": 0,
                "top": 0,
                "width": self.width,
                "height": self.height,
                "is_primary": True,
                "is_active": True
            })
        return result

    def select_monitor(self, index: int) -> bool:
        """Selects the active monitor for screen perception (0 = all, 1 = primary, 2+ = secondary)."""
        self._init_mss()
        monitors = self._sct.monitors if self._sct else []
        if 0 <= index < len(monitors):
            self.active_monitor_index = index
            target = monitors[index]
            self.width = target["width"]
            self.height = target["height"]
            return True
        return False

    def get_active_monitor_info(self) -> Dict[str, Any]:
        """Returns the bounding box and info for the currently active monitor."""
        self._init_mss()
        monitors = self.list_monitors()
        for m in monitors:
            if m["index"] == self.active_monitor_index:
                return m
        return monitors[0] if monitors else {"index": 1, "name": "Primary", "left": 0, "top": 0, "width": self.width, "height": self.height, "is_primary": True, "is_active": True}

    def get_screen_size(self) -> Tuple[int, int]:
        """Returns resolution (width, height) of the active monitor."""
        info = self.get_active_monitor_info()
        return info["width"], info["height"]

    def capture_pil(self, monitor_index: Optional[int] = None) -> Image.Image:
        """Captures specified monitor (or active monitor) as a PIL Image (RGB)."""
        target_idx = self.active_monitor_index if monitor_index is None else monitor_index
        self._init_mss()

        # 1. Try MSS for multi-monitor / specific monitor capture
        if self._sct:
            try:
                if target_idx < len(self._sct.monitors):
                    mon = self._sct.monitors[target_idx]
                    sct_img = self._sct.grab(mon)
                    return Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            except Exception:
                pass

        # 2. Try ImageGrab fallback
        try:
            all_screens = (target_idx == 0)
            img = ImageGrab.grab(all_screens=all_screens)
            if img:
                return img.convert("RGB")
        except Exception:
            pass

        # 3. Fallback dummy placeholder image if running headless
        return Image.new("RGB", (self.width, self.height), color=(15, 20, 30))

    def capture_scaled(self, max_dim: Optional[int] = None, monitor_index: Optional[int] = None) -> Tuple[Image.Image, float, float]:
        if max_dim is None:
            max_dim = config.SCREENSHOT_MAX_DIMENSION

        img = self.capture_pil(monitor_index=monitor_index)
        orig_w, orig_h = img.size

        if max(orig_w, orig_h) <= max_dim:
            return img, 1.0, 1.0

        if orig_w >= orig_h:
            new_w = max_dim
            new_h = int(orig_h * (max_dim / orig_w))
        else:
            new_h = max_dim
            new_w = int(orig_w * (max_dim / orig_h))

        scaled_img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        scale_x = orig_w / new_w
        scale_y = orig_h / new_h
        return scaled_img, scale_x, scale_y

    def capture_base64_jpeg(self, max_dim: Optional[int] = None, quality: int = 80, monitor_index: Optional[int] = None) -> Tuple[str, int, int]:
        img, _, _ = self.capture_scaled(max_dim, monitor_index=monitor_index)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return b64_str, img.width, img.height

    def capture_bytes_jpeg(self, max_dim: Optional[int] = None, quality: int = 80, monitor_index: Optional[int] = None) -> bytes:
        img, _, _ = self.capture_scaled(max_dim, monitor_index=monitor_index)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()

screen_capturer = ScreenCapturer()

