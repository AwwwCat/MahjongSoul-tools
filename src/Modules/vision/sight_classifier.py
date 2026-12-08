from pathlib import Path

import cv2
import numpy as np

from .config import PROJECT_ROOT, VISION_CONFIG
from .templates import is_blank_face, normalize_face, _face_quad, FACE_PARAMETERS


MODEL_ID = VISION_CONFIG["sight_model_id"]
LABELS = {
    "ew": "east",
    "sw": "south",
    "wd": "west",
    "nw": "north",
    "ww": "white",
    "gd": "green",
    "rd": "red",
}


def _tile_label(model_label):
    label = model_label.strip().lower()
    if label in LABELS:
        return LABELS[label]
    if len(label) >= 2 and label[:-1].isdigit():
        suit = {"n": "m", "p": "p", "b": "s"}.get(label[-1])
        rank = int(label[:-1])
        if suit is not None and 1 <= rank <= 9:
            return f"{rank}{suit}"
    return None


def _correct_honor_label(label, face):
    if label not in {"west", "white"}:
        return label
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    center = gray[int(height * 0.15):int(height * 0.85), int(width * 0.15):int(width * 0.85)]
    if center.size == 0:
        return label
    dark_ratio = float((center < 110).mean())
    bright_ratio = float((center > 180).mean())
    if label == "west" and dark_ratio < 0.015 and bright_ratio > 0.70:
        return "white"
    if label == "white" and dark_ratio > 0.04:
        return "west"
    return label


class SightTileClassifier:
    """Run the sight Mahjong classifier on cropped tile faces."""

    def __init__(self):
        self.model_dir = PROJECT_ROOT / "models" / "sight"
        self._onnx = None
        if (self.model_dir/"model.onnx").is_file():
            from .sight_onnx import OnnxSightModel
            self._onnx = OnnxSightModel(self.model_dir, VISION_CONFIG["sight_device"])
            self.device = self._onnx.device
            self.labels = self._onnx.labels
            self.batch_size = VISION_CONFIG["sight_batch_size"]
            self.confidence_threshold = VISION_CONFIG["sight_confidence_threshold"]
            return
        import torch
        from transformers import AutoImageProcessor, AutoModelForImageClassification

        self.torch = torch
        device_name = VISION_CONFIG["sight_device"]
        if device_name == "auto":
            device_name = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device_name)
        required_files = ("config.json", "preprocessor_config.json", "model.safetensors")
        missing_files = [name for name in required_files if not (self.model_dir / name).is_file()]
        if missing_files:
            raise FileNotFoundError(
                f"sight model files are missing from {self.model_dir}: {', '.join(missing_files)}"
            )
        self.processor = AutoImageProcessor.from_pretrained(
            self.model_dir, local_files_only=True, use_fast=False
        )
        self.model = AutoModelForImageClassification.from_pretrained(
            self.model_dir, local_files_only=True
        ).to(self.device)
        self.model.eval()
        self.labels = {
            int(index): str(label)
            for index, label in self.model.config.id2label.items()
        }
        self.batch_size = VISION_CONFIG["sight_batch_size"]
        self.confidence_threshold = VISION_CONFIG["sight_confidence_threshold"]

    @property
    def status(self):
        return {
            "name": "sight",
            "model": MODEL_ID,
            "device": self._onnx.device if self._onnx is not None else str(self.device),
            "runtime": "onnxruntime" if self._onnx is not None else "pytorch",
            "device_fallback": self._onnx.fallback_reason if self._onnx is not None else None,
            "confidence_threshold": self.confidence_threshold,
        }

    @staticmethod
    def _rectified_face(face):
        if normalize_face(face) is None:return None
        background=np.percentile(face,FACE_PARAMETERS["background_percentile"],axis=(0,1)).astype(np.float32)
        normalized=np.clip(face.astype(np.float32)/np.maximum(background,FACE_PARAMETERS["minimum_background"]),0,1)
        quad=_face_quad(normalized,FACE_PARAMETERS["white_min_channel"],FACE_PARAMETERS["minimum_area_fraction"])
        if quad is None:return None
        destination=np.array([[0,0],[47,0],[47,71],[0,71]],np.float32)
        return cv2.warpPerspective(face,cv2.getPerspectiveTransform(quad,destination),(48,72))

    def classify_many(self, faces, rotations_by_face, *, _retry=True):
        if not faces:
            return []

        requests = []
        for face_index, face in enumerate(faces):
            for degrees in rotations_by_face[face_index]:
                image = face
                if degrees:
                    image = cv2.rotate(
                        face,
                        {
                            90: cv2.ROTATE_90_COUNTERCLOCKWISE,
                            180: cv2.ROTATE_180,
                            270: cv2.ROTATE_90_CLOCKWISE,
                        }[degrees],
                    )
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                requests.append((face_index, degrees, rgb))

        class_scores = [{} for _ in faces]
        for start in range(0, len(requests), self.batch_size):
            batch = requests[start:start + self.batch_size]
            if self._onnx is not None:
                rows = self._onnx.predict([item[2] for item in batch])
            else:
                inputs = self.processor(images=[item[2] for item in batch], return_tensors="pt")
                inputs = {key: value.to(self.device) for key, value in inputs.items()}
                with self.torch.inference_mode():
                    probabilities = self.torch.softmax(self.model(**inputs).logits, dim=-1)
                rows = probabilities.cpu().numpy()
            for (face_index, degrees, _), scores in zip(batch, rows):
                for class_index, score in enumerate(scores):
                    previous = class_scores[face_index].get(class_index)
                    if previous is None or score > previous[0]:
                        class_scores[face_index][class_index] = (float(score), degrees)

        results = []
        for scores in class_scores:
            ranked = sorted(scores.items(), key=lambda item: item[1][0], reverse=True)
            best_index, (best_score, orientation) = ranked[0]
            second_score = ranked[1][1][0] if len(ranked) > 1 else 0.0
            candidate = _correct_honor_label(
                _tile_label(self.labels[best_index]), faces[len(results)]
            )
            accepted = candidate is not None and best_score >= self.confidence_threshold
            reason = None if accepted else "low_sight_confidence"
            if accepted and candidate == "white" and not is_blank_face(normalize_face(faces[len(results)])):
                accepted = False
                reason = "nonblank_white_candidate"
            results.append({
                "label": candidate if accepted else None,
                "candidate": candidate,
                "score": best_score,
                "margin": best_score - second_score,
                "orientation": orientation,
                "reason": reason,
            })
        if _retry:
            retries=[]
            indices=[]
            for index,result in enumerate(results):
                if result["label"] is not None or result["reason"]!="low_sight_confidence":continue
                for degrees in rotations_by_face[index]:
                    face=faces[index]
                    if degrees:
                        face=cv2.rotate(face,{90:cv2.ROTATE_90_COUNTERCLOCKWISE,180:cv2.ROTATE_180,270:cv2.ROTATE_90_CLOCKWISE}[degrees])
                    rectified=self._rectified_face(face)
                    if rectified is not None:retries.append(rectified);indices.append(index)
            if retries:
                predictions=self.classify_many(retries,[(0,)]*len(retries),_retry=False)
                for index,prediction in zip(indices,predictions):
                    if prediction["label"] is not None and prediction["label"]==results[index]["candidate"]:
                        if results[index]["label"] is None or prediction["score"]>results[index]["score"]:
                            results[index]={**prediction,"rectified_retry":True,"original_candidate":results[index]["candidate"]}
        return results
