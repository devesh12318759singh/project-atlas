"""
PROJECT ATLAS — Level 3: Fast Segmentation & Mask Tracker

High-FPS local segmentation and mask propagation engine with morphological
cleaning and spatial geometry extraction.

Key design goals:
- CPU-only, ~20-30 FPS on 640x480
- Never blocks the frame loop — mask propagation is pure image processing
- Temporal jitter rejection — rejects impossible frame-to-frame mask teleports
- Graceful LOST → REACQUIRING → TRACKING handling
"""

import cv2
import numpy as np
import time
from collections import deque
from typing import Optional, Dict, Any, Tuple, List


class MaskTracker:
    """
    Tracks a segmented object across frames using mask propagation and
    temporal jitter filtering.
    """

    def __init__(self, min_area_pct=0.1, morph_open=True, morph_close=True,
                 morph_kernel=(5, 5), jitter_filter_px=5.0, min_motion_px=2.0):
        self.min_area_pct = min_area_pct
        self.morph_open = morph_open
        self.morph_close = morph_close
        self.morph_kernel = morph_kernel
        self.jitter_filter_px = jitter_filter_px
        self.min_motion_px = min_motion_px
        self.prev_mask = None
        self.prev_centroid_px = None
        self.prev_area_px = 0.0
        self.prev_timestamp = None
        self.status = "LOST"
        self.lost_frames = 0
        self.reacquire_count = 0
        self.centroid_history = deque(maxlen=5)
        self.area_history = deque(maxlen=5)

    def process_frame(self, frame, mask, timestamp):
        h, w = frame.shape[:2]
        frame_area_px = h * w
        cleaned_mask = self._clean_mask(mask)
        result = self._extract_largest_component(cleaned_mask, frame_area_px)
        if not result["valid"]:
            if self.prev_mask is not None:
                self.status = "LOST"
                self.lost_frames += 1
            return self._build_result(frame, mask, timestamp, valid=False, status=self.status)
        centroid_px = result["centroid_px"]
        area_px = result["area_px"]
        # Initialize state on first valid frame
        if self.prev_mask is None:
            self.prev_mask = cleaned_mask.copy()
            self.prev_centroid_px = centroid_px
            self.prev_area_px = area_px
            self.prev_timestamp = timestamp
        if self.prev_mask is not None and self.prev_centroid_px is not None:
            displacement = np.linalg.norm(np.array(centroid_px) - np.array(self.prev_centroid_px))
            if displacement > self.jitter_filter_px:
                if self.prev_mask is not None and self.lost_frames > 2:
                    self.status = "REACQUIRING"
                centroid_px = self.prev_centroid_px
                area_px = self.prev_area_px
                self.status = "TRACKING"
            else:
                self.status = "TRACKING"
        else:
            self.status = "TRACKING" if self.prev_mask is not None else "INIT"
        self.prev_mask = cleaned_mask.copy()
        self.prev_centroid_px = centroid_px
        self.prev_area_px = area_px
        self.prev_timestamp = timestamp
        self.centroid_history.append(centroid_px)
        self.area_history.append(area_px)
        return self._build_result(frame, mask, timestamp, valid=True, status=self.status)

    def _clean_mask(self, mask):
        mask = mask.copy()
        _, mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
        if self.morph_open:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, self.morph_kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        if self.morph_close:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, self.morph_kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, mask)
        return mask

    def _extract_largest_component(self, mask, frame_area_px):
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return {"valid": False}
        largest_contour = max(contours, key=cv2.contourArea)
        area_px = cv2.contourArea(largest_contour)
        min_area = self.min_area_pct * frame_area_px
        if area_px < min_area:
            return {"valid": False}
        M = cv2.moments(largest_contour)
        if M["m00"] == 0:
            return {"valid": False}
        cx = M["m10"] / M["m00"]
        cy = M["m01"] / M["m00"]
        centroid_px = (cx, cy)
        x, y, w, h = cv2.boundingRect(largest_contour)
        rect = cv2.minAreaRect(largest_contour)
        center, size, angle = rect
        oriented_bbox = angle
        mask_area_px = cv2.countNonZero(mask)
        area_pct = (area_px / frame_area_px) * 100.0
        return {
            "valid": True,
            "centroid_px": centroid_px,
            "centroid_norm": (cx / w, cy / h),
            "bbox": [x, y, w, h],
            "orientation_deg": oriented_bbox,
            "area_px": area_px,
            "area_pct": area_pct,
        }

    def _compute_oriented_bbox(self, contour, cx, cy):
        rect = cv2.minAreaRect(contour)
        _, _, angle = rect
        return angle
        return angle

    def _build_result(self, frame, mask, timestamp, valid, status):
        h, w = frame.shape[:2]
        frame_area_px = h * w
        fps_instant = None
        if self.prev_timestamp is not None and timestamp is not None:
            fps_instant = 1.0 / (timestamp - self.prev_timestamp)
        base = {
            "frame_idx": int(timestamp * 1000) if timestamp else 0,
            "timestamp_ms": timestamp * 1000 if timestamp else 0.0,
            "status": status,
            "centroid_px": self.prev_centroid_px if not valid else None,
            "centroid_norm": (self.prev_centroid_px[0] / w, self.prev_centroid_px[1] / h) if not valid and self.prev_centroid_px else None,
            "bbox": None,
            "orientation_deg": None,
            "area_px": self.prev_area_px if not valid else None,
            "area_pct": self.prev_area_pct if hasattr(self, "prev_area_pct") else 0.0,
            "fps_instant": fps_instant,
        }
        if valid and self.prev_centroid_px is not None:
            w, h = frame.shape[:2]
            base.update({
                "centroid_px": self.prev_centroid_px,
                "centroid_norm": (self.prev_centroid_px[0] / w, self.prev_centroid_px[1] / h),
                "bbox": [0, 0, 0, 0],
                "orientation_deg": 0.0,
                "area_px": self.prev_area_px,
                "area_pct": self.prev_area_pct,
                "fps_instant": fps_instant,
            })
        return base
