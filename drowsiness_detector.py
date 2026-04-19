"""
Real-time driver drowsiness detection using OpenCV and MediaPipe.

The detector estimates the Eye Aspect Ratio (EAR) from face landmarks.
If both eyes stay below the EAR threshold for longer than the configured
duration, it shows an on-screen warning and plays a short alarm.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence, Tuple

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


# MediaPipe Face Mesh landmark indices for each eye.
# Each tuple is ordered as: left corner, upper-left, upper-right,
# right corner, lower-right, lower-left. This supports the standard EAR formula.
LEFT_EYE = (33, 160, 158, 133, 153, 144)
RIGHT_EYE = (362, 385, 387, 263, 373, 380)


@dataclass
class DrowsinessState:
    """Tracks how long the driver's eyes have remained closed."""

    closed_since: Optional[float] = None
    alarm_active: bool = False
    last_alarm_at: float = 0.0


class DrowsinessFrameProcessor:
    """Process webcam frames and draw drowsiness detection feedback."""

    def __init__(
        self,
        model_path: Path = Path("face_landmarker.task"),
        ear_threshold: float = 0.21,
        closed_seconds: float = 2.0,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        play_sound: bool = True,
    ) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"MediaPipe model not found: {model_path}. "
                "Download face_landmarker.task into this project folder."
            )

        self.ear_threshold = ear_threshold
        self.closed_seconds = closed_seconds
        self.play_sound = play_sound
        self.state = DrowsinessState()
        self._last_timestamp_ms = 0

        landmarker_options = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=min_detection_confidence,
            min_face_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(landmarker_options)

    def close(self) -> None:
        """Release MediaPipe resources."""

        self.landmarker.close()

    def process(self, frame: np.ndarray) -> np.ndarray:
        """Return an annotated frame with EAR and alert status."""

        frame = cv2.flip(frame, 1)
        frame_height, frame_width = frame.shape[:2]

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = int(time.monotonic() * 1000)
        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = timestamp_ms

        results = self.landmarker.detect_for_video(mp_image, timestamp_ms)
        current_time = time.monotonic()
        average_ear: Optional[float] = None

        if results.face_landmarks:
            face_landmarks = results.face_landmarks[0]

            left_eye_points = landmarks_to_points(face_landmarks, LEFT_EYE, frame_width, frame_height)
            right_eye_points = landmarks_to_points(face_landmarks, RIGHT_EYE, frame_width, frame_height)

            left_ear = eye_aspect_ratio(left_eye_points)
            right_ear = eye_aspect_ratio(right_eye_points)
            average_ear = (left_ear + right_ear) / 2.0

            draw_eye_landmarks(frame, left_eye_points)
            draw_eye_landmarks(frame, right_eye_points)

            if average_ear < self.ear_threshold:
                if self.state.closed_since is None:
                    self.state.closed_since = current_time

                closed_duration = current_time - self.state.closed_since
                if closed_duration >= self.closed_seconds:
                    self.state.alarm_active = True
            else:
                self.state.closed_since = None
                self.state.alarm_active = False
        else:
            self.state.closed_since = None
            self.state.alarm_active = False

        if average_ear is not None:
            put_label(frame, f"EAR: {average_ear:.2f}", (20, 35), (255, 255, 255))
        else:
            put_label(frame, "No face detected", (20, 35), (0, 255, 255))

        closed_for = 0.0
        if self.state.closed_since is not None:
            closed_for = current_time - self.state.closed_since
        put_label(frame, f"Eyes closed: {closed_for:.1f}s", (20, 70), (255, 255, 255))

        if self.state.alarm_active:
            put_label(frame, "DROWSINESS DETECTED", (20, 120), (0, 0, 255), 1.0, 3)

            if self.play_sound and current_time - self.state.last_alarm_at >= 1.0:
                play_alarm()
                self.state.last_alarm_at = current_time

        return frame


def euclidean_distance(point_a: np.ndarray, point_b: np.ndarray) -> float:
    """Return the Euclidean distance between two 2D points."""

    return float(np.linalg.norm(point_a - point_b))


def eye_aspect_ratio(eye_points: Sequence[np.ndarray]) -> float:
    """
    Compute Eye Aspect Ratio (EAR).

    EAR = (||p2 - p6|| + ||p3 - p5||) / (2 * ||p1 - p4||)
    Lower values usually indicate a closed eye.
    """

    vertical_1 = euclidean_distance(eye_points[1], eye_points[5])
    vertical_2 = euclidean_distance(eye_points[2], eye_points[4])
    horizontal = euclidean_distance(eye_points[0], eye_points[3])

    if horizontal == 0:
        return 0.0

    return (vertical_1 + vertical_2) / (2.0 * horizontal)


def landmarks_to_points(
    landmarks: Iterable,
    landmark_indices: Sequence[int],
    frame_width: int,
    frame_height: int,
) -> list[np.ndarray]:
    """Convert normalized MediaPipe landmarks to pixel coordinates."""

    points: list[np.ndarray] = []
    landmarks_list = list(landmarks)

    for index in landmark_indices:
        landmark = landmarks_list[index]
        x = int(landmark.x * frame_width)
        y = int(landmark.y * frame_height)
        points.append(np.array([x, y], dtype=np.float32))

    return points


def draw_eye_landmarks(frame: np.ndarray, points: Sequence[np.ndarray]) -> None:
    """Draw eye landmark points on the frame for visual feedback."""

    for point in points:
        cv2.circle(frame, tuple(point.astype(int)), 2, (0, 255, 0), -1)


def play_alarm() -> None:
    """
    Play a short alarm tone.

    Uses winsound on Windows. On other platforms, prints the terminal bell
    character as a lightweight fallback.
    """

    if sys.platform.startswith("win"):
        try:
            import winsound

            winsound.Beep(2500, 500)
            return
        except RuntimeError:
            pass

    print("\a", end="", flush=True)


def put_label(
    frame: np.ndarray,
    text: str,
    origin: Tuple[int, int],
    color: Tuple[int, int, int],
    scale: float = 0.7,
    thickness: int = 2,
) -> None:
    """Draw high-contrast text with a black shadow."""

    cv2.putText(frame, text, origin, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thickness + 2)
    cv2.putText(frame, text, origin, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness)


def parse_args() -> argparse.Namespace:
    """Parse command line options."""

    parser = argparse.ArgumentParser(description="Real-time driver drowsiness detector")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index, usually 0")
    parser.add_argument(
        "--model",
        type=Path,
        default=Path("face_landmarker.task"),
        help="Path to the MediaPipe Face Landmarker .task model",
    )
    parser.add_argument(
        "--ear-threshold",
        type=float,
        default=0.21,
        help="EAR value below which eyes are treated as closed",
    )
    parser.add_argument(
        "--closed-seconds",
        type=float,
        default=2.0,
        help="Seconds eyes must stay closed before alarm triggers",
    )
    parser.add_argument(
        "--min-detection-confidence",
        type=float,
        default=0.5,
        help="Minimum MediaPipe face detection confidence",
    )
    parser.add_argument(
        "--min-tracking-confidence",
        type=float,
        default=0.5,
        help="Minimum MediaPipe landmark tracking confidence",
    )
    return parser.parse_args()


def main() -> None:
    """Run webcam capture, face landmark detection, EAR calculation, and alerting."""

    args = parse_args()
    state = DrowsinessState()

    if not args.model.exists():
        raise FileNotFoundError(
            f"MediaPipe model not found: {args.model}\n"
            "Download face_landmarker.task into this project folder, or pass its path with "
            "--model C:\\path\\to\\face_landmarker.task.\n"
            "Model URL: "
            "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
            "face_landmarker/float16/latest/face_landmarker.task"
        )

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise RuntimeError(
            f"Could not open webcam index {args.camera}. "
            "Try another index with --camera 1 or check camera permissions."
        )

    landmarker_options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(args.model)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        min_face_detection_confidence=args.min_detection_confidence,
        min_face_presence_confidence=args.min_detection_confidence,
        min_tracking_confidence=args.min_tracking_confidence,
    )

    with vision.FaceLandmarker.create_from_options(landmarker_options) as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            frame = cv2.flip(frame, 1)
            frame_height, frame_width = frame.shape[:2]

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
            timestamp_ms = int(cap.get(cv2.CAP_PROP_POS_MSEC))
            if timestamp_ms <= 0:
                timestamp_ms = int(time.monotonic() * 1000)
            results = landmarker.detect_for_video(mp_image, timestamp_ms)

            current_time = time.monotonic()
            average_ear: Optional[float] = None

            if results.face_landmarks:
                face_landmarks = results.face_landmarks[0]

                left_eye_points = landmarks_to_points(
                    face_landmarks, LEFT_EYE, frame_width, frame_height
                )
                right_eye_points = landmarks_to_points(
                    face_landmarks, RIGHT_EYE, frame_width, frame_height
                )

                left_ear = eye_aspect_ratio(left_eye_points)
                right_ear = eye_aspect_ratio(right_eye_points)
                average_ear = (left_ear + right_ear) / 2.0

                draw_eye_landmarks(frame, left_eye_points)
                draw_eye_landmarks(frame, right_eye_points)

                if average_ear < args.ear_threshold:
                    if state.closed_since is None:
                        state.closed_since = current_time

                    closed_duration = current_time - state.closed_since
                    if closed_duration >= args.closed_seconds:
                        state.alarm_active = True
                else:
                    state.closed_since = None
                    state.alarm_active = False
            else:
                state.closed_since = None
                state.alarm_active = False

            if average_ear is not None:
                put_label(frame, f"EAR: {average_ear:.2f}", (20, 35), (255, 255, 255))
            else:
                put_label(frame, "No face detected", (20, 35), (0, 255, 255))

            closed_for = 0.0
            if state.closed_since is not None:
                closed_for = current_time - state.closed_since
            put_label(frame, f"Eyes closed: {closed_for:.1f}s", (20, 70), (255, 255, 255))

            if state.alarm_active:
                put_label(frame, "DROWSINESS DETECTED", (20, 120), (0, 0, 255), 1.0, 3)

                # Beep at a controlled interval so the UI remains responsive.
                if current_time - state.last_alarm_at >= 1.0:
                    play_alarm()
                    state.last_alarm_at = current_time

            put_label(frame, "Press Q to quit", (20, frame_height - 20), (255, 255, 255), 0.6)
            cv2.imshow("Driver Drowsiness Detection", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
