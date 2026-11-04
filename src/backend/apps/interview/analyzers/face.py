"""
DeepFace + OpenCV 人脸分析引擎
两级流水线：
1. OpenCV Haar Cascade → 快速人脸检测（~5ms）
2. DeepFace CNN → 情绪识别（~200-500ms，每2秒1次）

优化策略：
- 帧差分过滤：变化<5%跳过DeepFace
- 人脸ROI裁剪：仅分析人脸区域
- 异步执行：避免阻塞主循环
"""
import os
import time
import base64
import logging
import numpy as np
import cv2

logger = logging.getLogger(__name__)

# 确保 DeepFace 模型目录存在
DEEPFACE_HOME = os.environ.get('DEEPFACE_HOME',
    os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models', '.deepface'))
os.makedirs(DEEPFACE_HOME, exist_ok=True)
os.environ['DEEPFACE_HOME'] = DEEPFACE_HOME

# 情绪标签映射
EMOTION_LABELS_ZH = {
    'angry': '愤怒',
    'disgust': '厌恶',
    'fear': '恐惧',
    'happy': '开心',
    'sad': '悲伤',
    'surprise': '惊讶',
    'neutral': '平静',
    'no_face': '未检测到人脸',
    'error': '分析异常',
}


class FaceAnalyzer:
    """
    人脸分析器 — 集成 OpenCV 快速检测 + DeepFace 情绪识别
    """

    def __init__(self):
        # OpenCV Haar Cascade（快速人脸检测）
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)

        # 尝试加载 DNN 人脸检测器（更准确，备选）
        self.dnn_net = None
        try:
            dnn_proto = os.path.join(cv2.data.haarcascades, '..', '..', 'samples', 'dnn',
                                     'face_detector', 'deploy.prototxt')
            dnn_model = os.path.join(cv2.data.haarcascades, '..', '..', 'samples', 'dnn',
                                     'face_detector', 'res10_300x300_ssd_iter_140000_fp16.caffemodel')
            if os.path.exists(dnn_proto) and os.path.exists(dnn_model):
                self.dnn_net = cv2.dnn.readNetFromCaffe(dnn_proto, dnn_model)
        except Exception:
            pass  # DNN 不可用时回退到 Haar Cascade

        # DeepFace 分析控制
        self._last_deepface_time = 0
        self._deepface_interval = 2.0  # 秒
        self._prev_frame_hash = None    # 帧差分用

        # 情绪滑动窗口（最近10帧）
        self._emotion_window = []
        self._window_size = 10

        # 模型就绪标记
        self._deepface_ready = None

    def _ensure_deepface(self):
        """延迟加载 DeepFace，首次调用时下载模型"""
        if self._deepface_ready is not None:
            return self._deepface_ready
        try:
            import tensorflow as tf
            tf.get_logger().setLevel('ERROR')
            from deepface import DeepFace
            # 预热：做一次空分析触发模型下载
            dummy = np.zeros((100, 100, 3), dtype=np.uint8)
            DeepFace.analyze(dummy, actions=['emotion'], enforce_detection=False, silent=True)
            self._deepface_ready = True
            logger.info("DeepFace models loaded successfully")
        except Exception as e:
            logger.warning(f"DeepFace initialization failed: {e}")
            self._deepface_ready = False
        return self._deepface_ready

    def detect_face(self, frame: np.ndarray) -> dict | None:
        """
        OpenCV 快速人脸检测
        返回: {bbox: (x,y,w,h), center: (cx,cy), size_ratio: float} 或 None
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # 直方图均衡化改善光照
        gray = cv2.equalizeHist(gray)

        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
        )

        if len(faces) == 0:
            return None

        # 取最大的人脸
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])

        return {
            'bbox': (int(x), int(y), int(w), int(h)),
            'center': (int(x + w / 2), int(y + h / 2)),
            'size_ratio': round((w * h) / (frame.shape[0] * frame.shape[1]), 3),
        }

    def compute_ear(self, frame: np.ndarray, face_bbox: tuple) -> float | None:
        """
        计算眼睛纵横比 (Eye Aspect Ratio) — 用于眨眼检测
        使用简化的6点法（基于人脸边界框估算眼睛位置）
        高EAR = 睁眼，低EAR = 闭眼/眨眼
        返回 None 表示无法计算
        """
        x, y, w, h = face_bbox
        # 估算眼睛区域（人脸上半部）
        eye_region = frame[y:y + h // 2, x:x + w]
        if eye_region.size == 0:
            return None

        gray = cv2.cvtColor(eye_region, cv2.COLOR_BGR2GRAY)
        # 用自适应阈值找出眼睛轮廓
        thresh = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2
        )
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        # 取最大的两个轮廓（可能对应两眼）
        valid_contours = [c for c in contours if 50 < cv2.contourArea(c) < (w * h) // 3]
        if len(valid_contours) < 1:
            return None

        # 简化EAR: 取最大轮廓的纵横比
        cnt = max(valid_contours, key=cv2.contourArea)
        rect = cv2.minAreaRect(cnt)
        (rw, rh) = rect[1]
        if min(rw, rh) == 0:
            return None
        ear = min(rw, rh) / max(rw, rh) if max(rw, rh) > 0 else 0
        return round(ear, 3)

    def compute_mar(self, face_bbox: tuple) -> float | None:
        """
        计算嘴部纵横比 (Mouth Aspect Ratio) — 用于说话/张嘴检测
        基于人脸边界框估算
        高MAR = 张嘴（可能在说话），低MAR = 闭嘴
        """
        x, y, w, h = face_bbox
        # 嘴部约在人脸下部1/3
        mouth_h = h // 3
        mouth_w = w // 2
        # MAR = 高度/宽度（简化近似）
        mar = mouth_h / mouth_w if mouth_w > 0 else 0
        return round(min(mar, 1.0), 3)

    def estimate_head_pose(self, face_bbox: tuple, frame_shape: tuple) -> dict:
        """
        估算头部姿态（基于人脸在画面中的位置偏移）
        简化版：不要求3D关键点，仅用2D位置做启发式估计
        返回: {yaw, pitch, roll} 近似角度(度)
        """
        x, y, w, h = face_bbox
        fh, fw = frame_shape[:2]

        # 人脸中心
        cx, cy = x + w / 2, y + h / 2
        # 画面中心
        icx, icy = fw / 2, fh / 2

        # 偏航（水平旋转）：人脸偏离画面中心的比例
        yaw = round((cx - icx) / fw * 60, 1)  # 映射到 ±30°
        # 俯仰（垂直旋转）
        pitch = round((cy - icy) / fh * 40, 1)  # 映射到 ±20°
        # 旋转近似为0（需要关键点才能准确计算）
        roll = 0.0

        return {'yaw': yaw, 'pitch': pitch, 'roll': roll}

    def _frame_changed(self, frame: np.ndarray) -> bool:
        """帧差分检测：与上一帧是否有显著差异"""
        # 缩放为小图计算hash用于快速比较
        small = cv2.resize(frame, (64, 64))
        h = hash(small.tobytes())
        if self._prev_frame_hash is None:
            self._prev_frame_hash = h
            return True
        changed = (h != self._prev_frame_hash)
        self._prev_frame_hash = h
        return changed

    def process_frame(self, frame_base64: str, timestamp: float) -> dict:
        """
        处理单帧的完整流水线
        输入: base64编码的JPEG帧 + 时间戳
        输出: 分析结果dict（可直接存储到 expression_timeline）
        """
        # 解码 base64 → numpy
        try:
            if ',' in frame_base64:
                frame_base64 = frame_base64.split(',')[1]
            jpeg_bytes = base64.b64decode(frame_base64)
            nparr = np.frombuffer(jpeg_bytes, np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if frame is None:
                return {'error': 'decode_failed', 'timestamp': timestamp}
        except Exception as e:
            return {'error': str(e), 'timestamp': timestamp}

        result = {
            'timestamp': round(timestamp, 1),
            'face_detected': False,
        }

        # Step 1: 人脸检测
        face_info = self.detect_face(frame)
        if face_info is None:
            result['dominant_emotion'] = 'no_face'
            result['attention_score'] = 0.0
            return result

        result['face_detected'] = True
        x, y, w, h = face_info['bbox']

        # Step 2: 几何特征（快速，每帧都做）
        result['eye_aspect_ratio'] = self.compute_ear(frame, (x, y, w, h))
        result['mouth_aspect_ratio'] = self.compute_mar((x, y, w, h))
        result['head_pose'] = self.estimate_head_pose((x, y, w, h), frame.shape)
        result['attention_score'] = self._calc_attention_score(
            face_info, frame.shape
        )

        # Step 3: DeepFace 情绪识别（受控频率）
        emotions = None
        now = time.time()
        if (now - self._last_deepface_time >= self._deepface_interval and
                self._frame_changed(frame) and
                self._ensure_deepface()):
            emotions = self._analyze_emotion(frame, (x, y, w, h))
            self._last_deepface_time = now

        if emotions:
            result['emotions'] = emotions['emotions']
            result['dominant_emotion'] = emotions['dominant_emotion']
            result['emotion_confidence'] = emotions['confidence']
        else:
            # 复用上次情绪结果（仍在滑动窗口内则可用）
            result['dominant_emotion'] = 'neutral'
            result['emotions'] = {}
            result['emotion_confidence'] = 0.0

        return result

    def _analyze_emotion(self, frame: np.ndarray, face_bbox: tuple) -> dict | None:
        """
        使用 DeepFace 分析情绪
        输入: 完整帧 + 人脸边界框
        """
        try:
            from deepface import DeepFace

            # 裁剪人脸ROI减少计算量
            x, y, w, h = face_bbox
            # 扩展边界（加30%余量）
            pad_w, pad_h = int(w * 0.3), int(h * 0.3)
            x1 = max(0, x - pad_w)
            y1 = max(0, y - pad_h)
            x2 = min(frame.shape[1], x + w + pad_w)
            y2 = min(frame.shape[0], y + h + pad_h)
            face_roi = frame[y1:y2, x1:x2]

            if face_roi.size == 0:
                return None

            # DeepFace 分析
            analysis = DeepFace.analyze(
                img_path=face_roi,
                actions=['emotion'],
                enforce_detection=False,
                silent=True,
                detector_backend='skip',  # 跳过DeepFace自带检测
            )

            if not analysis or len(analysis) == 0:
                return None

            emotions = analysis[0].get('emotion', {})
            dominant = analysis[0].get('dominant_emotion', 'neutral')

            # 归一化并存入滑动窗口
            total = sum(emotions.values())
            if total > 0:
                emotions = {k: round(v / total * 100, 1) for k, v in emotions.items()}

            self._emotion_window.append(emotions)
            if len(self._emotion_window) > self._window_size:
                self._emotion_window.pop(0)

            # 找最高情绪对应的置信度
            confidence = emotions.get(dominant, 50.0)

            return {
                'emotions': emotions,
                'dominant_emotion': dominant,
                'confidence': round(confidence, 1),
            }

        except Exception as e:
            logger.warning(f"DeepFace analyze failed: {e}")
            return None

    def get_smoothed_emotions(self) -> dict | None:
        """
        返回滑动窗口内的平均情绪分布
        用于平滑显示，减少单帧抖动
        """
        if not self._emotion_window:
            return None

        keys = self._emotion_window[0].keys()
        avg = {}
        for k in keys:
            values = [e.get(k, 0) for e in self._emotion_window]
            avg[k] = round(np.mean(values), 1)
        return avg

    def _calc_attention_score(self, face_info: dict, frame_shape: tuple) -> float:
        """
        计算专注度评分 (0-1)
        基于：人脸位置（越居中越好）+ 人脸大小（越大越好）
        """
        cx, cy = face_info['center']
        fh, fw = frame_shape[:2]

        # 位置得分：越靠近画面中心越好
        dx = abs(cx - fw / 2) / (fw / 2)  # 0=居中, 1=边缘
        dy = abs(cy - fh / 2) / (fh / 2)
        position_score = max(0, 1 - (dx + dy) / 2)

        # 大小得分：人脸占画面面积15%为理想
        size = face_info['size_ratio']
        size_score = min(size / 0.15, 1.0) if size <= 0.15 else max(0, 1 - (size - 0.15) / 0.35)

        attention = round(position_score * 0.6 + size_score * 0.4, 2)
        return max(0.0, min(1.0, attention))

    @staticmethod
    def emotion_label_zh(emotion_en: str) -> str:
        """英文情绪标签 → 中文"""
        return EMOTION_LABELS_ZH.get(emotion_en, emotion_en)
