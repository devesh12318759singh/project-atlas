"""
PROJECT ATLAS — Level 3: Vision Runner

CLI entry point for the Level 3 vision pipeline. Supports both --video
and --live input modes, with prompt-driven grounding and mask tracking."""

import argparse
import json
import os
import cv2
import sys
import numpy as np

from candidate.vision.segmenter_tracker import MaskTracker
from candidate.vision.grounder import VisionGrounder


class VisionRunner:
    """CLI entry point for Level 3 vision pipeline."""

    def __init__(self, grounder, tracker, output_dir="./out"):
        self.grounder = grounder
        self.tracker = tracker
        self.output_dir = output_dir
        self.prompt = None
        self.video_path = None
        self.live_mode = False
        self.cap = None
        self.frame_dir = None
        self.frame_idx = 0
        self.results = []
        self.out_video = None
        self.start_time = 0.0

    def set_prompt(self, prompt):
        self.prompt = prompt
        if self.grounder.mock_mode:
            self.grounded_class = self.grounder._mock_ground(prompt)
        else:
            self.grounded_class = self.grounder.ground(prompt)

    def set_video(self, video_path):
        self.video_path = video_path
        self.live_mode = False
        self.cap = cv2.VideoCapture(video_path)
        self.frame_idx = 0

    def set_live(self, camera_index=0, frame_dir=None):
        self.live_mode = True
        self.cap = cv2.VideoCapture(camera_index)
        self.frame_dir = frame_dir
        self.frame_idx = 0

    def _read_frame(self):
        if self.live_mode:
            ret, frame = self.cap.read()
            if not ret:
                return None
            timestamp = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            return frame, timestamp
        else:
            ret, frame = self.cap.read()
            if not ret:
                return None
            timestamp = self.frame_idx * (1.0 / 30.0)
            return frame, timestamp

    def _create_initial_mask(self, frame, class_name):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = np.zeros(frame.shape[:2], dtype=np.uint8)
        if class_name == "red_ball":
            lower1 = np.array([0, 100, 100])
            upper1 = np.array([10, 255, 255])
            lower2 = np.array([170, 100, 100])
            upper2 = np.array([180, 255, 255])
            mask1 = cv2.inRange(hsv, lower1, upper1)
            mask2 = cv2.inRange(hsv, lower2, upper2)
            mask = mask1 + mask2
        elif class_name == "person":
            lower = np.array([0, 20, 70])
            upper = np.array([20, 255, 255])
            mask = cv2.inRange(hsv, lower, upper)
        elif class_name == "car":
            lower = np.array([0, 0, 0])
            upper = np.array([180, 255, 30])
            mask = cv2.inRange(hsv, lower, upper)
        elif class_name == "wrench":
            lower = np.array([0, 0, 0])
            upper = np.array([180, 50, 255])
            mask = cv2.inRange(hsv, lower, upper)
        elif class_name == "mug":
            lower = np.array([10, 50, 50])
            upper = np.array([20, 255, 255])
            mask = cv2.inRange(hsv, lower, upper)
        else:
            cx, cy = frame.shape[:2][::-1]
            radius = min(frame.shape[:2]) // 4
            mask = np.zeros((frame.shape[0], frame.shape[1]), dtype=np.uint8)
            cv2.circle(mask, (cx, cy), radius, 255, -1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, (5, 5))
        return mask

    def _draw_overlay(self, frame, result):
        overlay = frame.copy()
        if result["status"] == "LOST":
            cv2.putText(overlay, "LOST", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        else:
            if self.tracker.prev_mask is not None:
                colored_mask = cv2.applyColorMap(self.tracker.prev_mask, cv2.COLORMAP_JET)
                alpha = 0.4
                overlay = cv2.addWeighted(frame, 1 - alpha, colored_mask, alpha, 0)
            if result.get("centroid_px"):
                cx, cy = result["centroid_px"]
                cv2.circle(overlay, (int(cx), int(cy)), 5, (0, 255, 0), -1)
            if result.get("orientation_deg") is not None:
                cx, cy = result.get("centroid_px", (0, 0))
                angle_deg = result["orientation_deg"]
                length = min(frame.shape[:2]) // 4
                angle_rad = np.radians(angle_deg)
                dx = int(length * np.cos(angle_rad))
                dy = int(length * np.sin(angle_rad))
                cv2.arrowedLine(overlay, (cx, cy), (cx + dx, cy + dy), (255, 0, 0), 2)
            status_text = result.get("status", "UNKNOWN")
            cv2.putText(overlay, f"Status: {status_text}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        return overlay

    def _finish(self):
        if self.cap is not None:
            self.cap.release()
        elapsed = time.time() - self.start_time
        print(f"\\n=== Vision Pipeline Summary ===")
        print(f"Frames processed: {self.frame_idx}")
        print(f"Elapsed time: {elapsed:.2f}s")
        if elapsed > 0:
            avg_fps = self.frame_idx / elapsed
            print(f"Average FPS: {avg_fps:.2f}")
        print(f"Final status: {self.tracker.status}")

    def run(self):
        self.start_time = time.time()
        while True:
            data = self._read_frame()
            if data is None:
                break
            frame, timestamp = data
            h, w = frame.shape[:2]
            if self.prompt and self.grounded_class:
                mask = self._create_initial_mask(frame, self.grounded_class)
            else:
                mask = np.zeros((h, w), dtype=np.uint8)
            result = self.tracker.process_frame(frame, mask, timestamp)
            self.results.append(result)
        self._finish()

    def save_results(self, filepath="tracks.jsonl"):
        import os
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        import json
        with open(filepath, "w") as f:
            for result in self.results:
                clean = {k: v for k, v in result.items() if v is not None}
                f.write(json.dumps(clean) + "\\n")

    def main(args=None):
        import argparse
        import sys
        parser = argparse.ArgumentParser(description="PROJECT ATLAS Level 3 Vision")
        parser.add_argument("--prompt", required=True, help="Plain English description")
        parser.add_argument("--video", help="Path to video file")
        parser.add_argument("--live", type=int, default=0, help="Camera index")
        parser.add_argument("--frame-dir", help="Path to frame directory")
        parser.add_argument("--output", default="./out", help="Output directory")
        parser.add_argument("--mock", action="store_true", help="Use mock mode")
        args = parser.parse_args(sys.argv[1:]) if args else parser.parse_args()
        grounder = VisionGrounder(mock_mode=args.mock)
        tracker = MaskTracker()
        runner = VisionRunner(grounder, tracker, output_dir=args.output)
        runner.set_prompt(args.prompt)
        if args.video:
            runner.set_video(args.video)
        elif args.live > 0 or args.frame_dir:
            runner.set_live(camera_index=args.live, frame_dir=args.frame_dir)
        else:
            runner.set_live()
        runner.run()
        runner.save_results()

if __name__ == "__main__":
    main()
