"""
语音特征分析器
分析从浏览器 Web Audio API 发送的语音特征数据
（实际音频不传后端，前端提取特征后发数值）
"""
from ..prompts import VOICE_BASELINE


class VoiceAnalyzer:
    """
    语音特征分析器
    输入：前端 Web Audio API 提取的特征
    输出：压力指标、自信度、沟通质量等维度评分
    """

    def __init__(self):
        self.baseline = VOICE_BASELINE

    def analyze_segment(self, voice_features: dict) -> dict:
        """
        分析单段语音特征
        输入: {pitch_mean, pitch_variance, rms_mean, rms_variance,
               speaking_rate_wpm, hesitation_count, filler_word_count}
        输出: {stress_indicator, confidence_level, engagement_score, speech_quality}
        """
        if not voice_features:
            return self._empty_result()

        pitch_mean = voice_features.get('pitch_mean', 150)
        pitch_variance = voice_features.get('pitch_variance', 30)
        rms_mean = voice_features.get('rms_mean', 0.1)
        rms_variance = voice_features.get('rms_variance', 0.05)
        wpm = voice_features.get('speaking_rate_wpm', 150)
        hesitations = voice_features.get('hesitation_count', 0)
        filler_count = voice_features.get('filler_word_count', 0)

        # 1. 压力指标 (0-1, 越高越紧张)
        stress = 0.0
        # 音调方差大 → 声线不稳 → 紧张
        if pitch_variance > self.baseline['stress_pitch_variance_threshold']:
            stress += 0.35
        else:
            stress += (pitch_variance / self.baseline['stress_pitch_variance_threshold']) * 0.35

        # 语速过快 → 焦虑
        normal_low, normal_high = self.baseline['normal_speech_rate']
        if wpm > self.baseline['stress_rate_threshold_high']:
            stress += 0.25
        elif wpm < self.baseline['stress_rate_threshold_low']:
            stress += 0.20  # 过慢也是不自信
        else:
            stress += max(0, abs(wpm - (normal_low + normal_high) / 2) / 100) * 0.1

        # 停顿过多 → 紧张/犹豫
        if hesitations > self.baseline['stress_pause_threshold']:
            stress += 0.25
        else:
            stress += (hesitations / self.baseline['stress_pause_threshold']) * 0.25

        # 填充词 → 犹豫
        stress += min(filler_count * 0.05, 0.15)

        stress_indicator = round(min(stress, 1.0), 2)

        # 2. 自信度 (0-1, 越高越自信)
        # 音量适中且稳定 + 语速适中 + 停顿少
        confidence = 0.5  # baseline
        if 0.08 <= rms_mean <= 0.25:
            confidence += 0.15  # 音量适中
        if rms_variance < 0.08:
            confidence += 0.15  # 音量稳定
        if normal_low <= wpm <= normal_high:
            confidence += 0.10  # 语速适中
        if hesitations <= 5:
            confidence += 0.10  # 停顿少

        confidence_level = round(min(confidence, 1.0), 2)

        # 3. 投入度 (0-1)
        engagement = 0.5
        if rms_mean > 0.05:
            engagement += 0.15  # 有声音
        if wpm > 80:
            engagement += 0.15  # 在说话
        if pitch_variance > 10:
            engagement += 0.10  # 有语调变化
        if filler_count <= 3:
            engagement += 0.10

        engagement_score = round(min(engagement, 1.0), 2)

        # 4. 语音质量综合
        speech_quality = round(
            (confidence_level * 0.4 + (1 - stress_indicator) * 0.4 + engagement_score * 0.2),
            2
        )

        return {
            'stress_indicator': stress_indicator,
            'confidence_level': confidence_level,
            'engagement_score': engagement_score,
            'speech_quality': speech_quality,
            'anomalies': self._detect_anomalies(voice_features),
        }

    def analyze_timeline(self, voice_timeline: list) -> dict:
        """
        分析整条语音时间线的趋势
        返回汇总统计
        """
        if not voice_timeline:
            return self._empty_result()

        segments = [self.analyze_segment(v) for v in voice_timeline]
        stresses = [s['stress_indicator'] for s in segments]
        confidences = [s['confidence_level'] for s in segments]
        engagements = [s['engagement_score'] for s in segments]

        n = len(segments)
        return {
            'stress_indicator': round(sum(stresses) / n, 2) if n else 0.5,
            'confidence_level': round(sum(confidences) / n, 2) if n else 0.5,
            'engagement_score': round(sum(engagements) / n, 2) if n else 0.5,
            'stress_trend': self._calc_trend(stresses),
            'speech_quality': round(
                sum(s['speech_quality'] for s in segments) / n, 2
            ) if n else 0.5,
            'anomalies': [],
        }

    def _detect_anomalies(self, features: dict) -> list:
        """检测异常语音特征"""
        anomalies = []
        wpm = features.get('speaking_rate_wpm', 150)
        pitch_var = features.get('pitch_variance', 30)
        hesitations = features.get('hesitation_count', 0)

        if wpm > 220:
            anomalies.append('语速异常快，可能极度紧张')
        elif wpm < 60:
            anomalies.append('语速异常慢，可能缺乏自信')

        if pitch_var > 80:
            anomalies.append('音调波动极大，情绪不稳定')

        if hesitations > 15:
            anomalies.append('停顿过多，回答不流畅')

        return anomalies

    def _calc_trend(self, values: list) -> str:
        """计算趋势方向"""
        if len(values) < 2:
            return 'stable'
        first_half = sum(values[:len(values) // 2]) / (len(values) // 2)
        second_half = sum(values[len(values) // 2:]) / (len(values) - len(values) // 2)
        diff = second_half - first_half
        if diff > 0.1:
            return 'increasing'
        elif diff < -0.1:
            return 'decreasing'
        return 'stable'

    @staticmethod
    def _empty_result() -> dict:
        return {
            'stress_indicator': 0.5,
            'confidence_level': 0.5,
            'engagement_score': 0.5,
            'speech_quality': 0.5,
            'anomalies': [],
        }
