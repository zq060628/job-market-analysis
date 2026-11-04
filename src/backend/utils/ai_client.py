"""
职鼠精 — 统一 DeepSeek API 客户端
封装所有 DeepSeek API 调用，被所有 AI 模块共享使用
"""
import json
import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class AIServiceError(Exception):
    """AI 服务异常"""
    pass


class AITimeoutError(AIServiceError):
    """AI 服务超时"""
    pass


class AIConnectionError(AIServiceError):
    """AI 服务连接失败"""
    pass


class DeepSeekClient:
    """
    统一的 DeepSeek API 客户端
    替代各模块中分散的 requests.post 调用，提供：
    - 多轮对话 (chat)
    - 流式输出 (chat_stream)
    - JSON 结构化输出 (structured_output)
    - 统一的错误处理与重试
    """

    def __init__(self, api_key=None, base_url=None, model=None):
        self._api_key = api_key  # 显式传入的 key（优先）
        self.base_url = base_url or getattr(settings, 'DEEPSEEK_API_URL',
                                            'https://api.deepseek.com/v1/chat/completions')
        self.model = model or getattr(settings, 'DEEPSEEK_MODEL', 'deepseek-chat')
        self._session = None

    @property
    def api_key(self):
        """动态解析 API Key：实例变量 > Django settings > 空字符串"""
        key = (self._api_key or '').strip()
        if key:
            return key
        # 回退到 settings（支持运行时 .env 更新）
        return (getattr(settings, 'DEEPSEEK_API_KEY', '') or '').strip()

    @property
    def session(self):
        """懒加载 requests.Session，复用连接；key 变更时自动重建"""
        current_key = self.api_key
        if self._session is not None:
            # 检查缓存的 key 是否与当前 key 一致
            cached_auth = self._session.headers.get('Authorization', '')
            expected_auth = f"Bearer {current_key}"
            if cached_auth != expected_auth:
                self._session = None  # key 变了，重建 session
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update({
                "Authorization": f"Bearer {current_key}",
                "Content-Type": "application/json",
            })
        return self._session

    @property
    def is_available(self):
        """检查 API 是否可用（排除占位符和默认值）"""
        key = (self.api_key or '').strip()
        if not key:
            return False
        # 排除明显的占位符
        placeholders = (
            'your_deepseek_api_key_here',
            'your_api_key_here',
            'your-deepseek-api-key',
            'sk-your-api-key',
            'changeme',
            'placeholder',
        )
        key_lower = key.lower()
        if key_lower in placeholders or 'your_' in key_lower:
            return False
        return True

    # ==================== 核心对话 ====================

    def chat(self, messages, temperature=0.7, max_tokens=1500,
             json_mode=False, timeout=60, extra_body=None):
        """
        标准对话完成
        Args:
            messages: [{"role":"system"|"user"|"assistant", "content":"..."}, ...]
            temperature: 0.0-1.0
            max_tokens: 最大输出 token 数
            json_mode: 是否启用 JSON 模式
            timeout: 请求超时秒数
            extra_body: 额外的请求体字段 (如 response_format)
        Returns:
            (content: str|dict, error: str|None)
        """
        if not self.api_key:
            return None, 'API Key 未配置'

        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_mode:
            body["response_format"] = {"type": "json_object"}

        if extra_body:
            body.update(extra_body)

        try:
            resp = self.session.post(
                self.base_url,
                json=body,
                timeout=timeout,
            )
            resp.raise_for_status()
            result = resp.json()
            content = result['choices'][0]['message']['content']

            if json_mode:
                try:
                    return json.loads(content), None
                except json.JSONDecodeError:
                    return content, None
            return content.strip(), None

        except requests.exceptions.Timeout:
            logger.error(f"DeepSeek API timeout after {timeout}s")
            return None, '请求超时'
        except requests.exceptions.ConnectionError as e:
            logger.error(f"DeepSeek API connection error: {e}")
            return None, '网络连接失败'
        except requests.exceptions.HTTPError as e:
            logger.error(f"DeepSeek API HTTP error: {e}")
            status_code = e.response.status_code if e.response else None
            if status_code == 429:
                return None, '请求过于频繁，请稍后再试'
            elif status_code == 401:
                return None, 'API Key 无效'
            elif status_code and status_code >= 500:
                return None, 'AI 服务暂时不可用'
            return None, f'AI 服务异常 (HTTP {status_code})'
        except Exception as e:
            logger.error(f"DeepSeek API unexpected error: {e}")
            return None, str(e)

    # ==================== 流式输出 ====================

    def chat_stream(self, messages, temperature=0.7, max_tokens=1500, timeout=90):
        """
        SSE 流式对话生成器
        Yields:
            str: 文本片段
        """
        if not self.api_key:
            yield "[AI 服务暂不可用]"
            return

        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        try:
            resp = self.session.post(
                self.base_url,
                json=body,
                timeout=timeout,
                stream=True,
            )
            resp.raise_for_status()

            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith('data: '):
                    continue
                data_str = line[6:]  # Remove 'data: ' prefix
                if data_str == '[DONE]':
                    break
                try:
                    data = json.loads(data_str)
                    delta = data.get('choices', [{}])[0].get('delta', {})
                    content = delta.get('content', '')
                    if content:
                        yield content
                except json.JSONDecodeError:
                    continue
                except Exception:
                    continue

        except requests.exceptions.Timeout:
            logger.error("DeepSeek streaming timeout")
            yield "\n\n吱吱... 网络有点慢，请稍后再试~"
        except requests.exceptions.ConnectionError:
            logger.error("DeepSeek streaming connection error")
            yield "\n\n吱吱... 网络断开了，检查一下连接吧~"
        except requests.exceptions.HTTPError as e:
            logger.error(f"DeepSeek streaming HTTP error: {e}")
            status_code = e.response.status_code if e.response else None
            if status_code == 401:
                yield "\n\n吱吱... API Key 无效或已过期，请联系管理员更新 DeepSeek API Key~"
            elif status_code == 429:
                yield "\n\n吱吱... 请求太频繁了，请稍后再来找本鼠~"
            elif status_code and status_code >= 500:
                yield "\n\n吱吱... DeepSeek 服务暂时不可用，请稍后再试~"
            else:
                yield f"\n\n吱吱... AI 服务异常 (HTTP {status_code})，请稍后再试~"
        except Exception as e:
            logger.error(f"DeepSeek streaming error: {e}")
            yield "\n\n吱吱... 出了点小问题，请稍后再试~"

    # ==================== 结构化输出 ====================

    def structured_output(self, messages, temperature=0.3, max_tokens=4000, timeout=90):
        """
        JSON 结构化输出
        Args:
            messages: 对话消息列表
        Returns:
            (parsed_dict|None, error_string|None)
        """
        if not self.api_key:
            return None, 'API Key 未配置'

        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }

        try:
            resp = self.session.post(
                self.base_url,
                json=body,
                timeout=timeout,
            )
            resp.raise_for_status()
            result = resp.json()
            content = result['choices'][0]['message']['content']

            try:
                return json.loads(content), None
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse structured output as JSON: {e}")
                logger.debug(f"Raw content: {content[:500]}")
                return None, 'AI 返回格式异常，请重试'

        except requests.exceptions.Timeout:
            return None, '请求超时'
        except requests.exceptions.ConnectionError:
            return None, '网络连接失败'
        except Exception as e:
            logger.error(f"Structured output error: {e}")
            return None, str(e)

    # ==================== 便捷方法 ====================

    def simple_chat(self, system_prompt, user_message, temperature=0.7, max_tokens=1500):
        """单轮对话便捷方法"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        return self.chat(messages, temperature=temperature, max_tokens=max_tokens)

    def simple_stream(self, system_prompt, user_message, temperature=0.7, max_tokens=1500):
        """单轮流式对话便捷方法"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        yield from self.chat_stream(messages, temperature=temperature, max_tokens=max_tokens)


# 全局单例
_client = None


def get_client():
    """获取 DeepSeekClient 全局单例"""
    global _client
    if _client is None:
        _client = DeepSeekClient()
    return _client
