"""
职鼠精 AI 助手 API 视图
统一对话入口 + 会话管理 + 配置
"""
import json
import re
from datetime import datetime
from django.http import StreamingHttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from apps.users.views import _require_login
from .models import ZhishujingSession
from .persona import (
    ZHISHUJING_SYSTEM_PROMPT,
    ZHISHUJING_QUICK_ACTIONS,
    ZHISHUJING_GREETINGS,
    ZHISHUJING_PERSONA_TRAITS,
)
from .dispatcher import get_detector, get_market_provider
from utils.ai_client import get_client


def _auto_title(message: str) -> str:
    """从用户首条消息截取会话标题"""
    if not message:
        return '新对话'
    clean = re.sub(r'[，。！？、；：""''【】《》（）\s]+', '', message)
    return clean[:20] if clean else '新对话'


def _build_system_prompt(market_context: str = '', ability_id: str = '') -> str:
    """构建完整的系统提示词：职鼠精人设 + 市场数据 + 能力专项"""
    from .dispatcher import ABILITY_DEFINITIONS

    parts = [ZHISHUJING_SYSTEM_PROMPT]

    # 注入市场数据
    if market_context:
        parts.append(f"\n\n---\n## 当前平台最新市场数据\n\n{market_context}")

    # 注入能力专项提示
    if ability_id and ability_id in ABILITY_DEFINITIONS:
        snippet = ABILITY_DEFINITIONS[ability_id].get("system_prompt_snippet", "")
        if snippet:
            parts.append(snippet)

    return '\n'.join(parts)


# ==================== 对话 API ====================

@api_view(['POST'])
def zhishujing_chat(request):
    """
    职鼠精统一对话入口
    POST /api/zhishujing/chat/
    Body: {
        session_id: int|null,  # 会话ID（新建时不传）
        message: str,          # 用户消息
        stream: bool,          # 是否流式输出（默认false）
        context: dict|null,    # 用户上下文（当前页面、预测结果等）
    }
    """
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    message = (request.data.get('message', '') or '').strip()
    if not message:
        return Response({'code': 400, 'msg': '吱吱~ 你还没输入问题呢！', 'data': None})

    session_id = request.data.get('session_id')
    stream = request.data.get('stream', False)
    user_context = request.data.get('context') or {}

    # 获取或创建会话
    if session_id:
        try:
            session = ZhishujingSession.objects.get(id=session_id, user=user)
        except ZhishujingSession.DoesNotExist:
            return Response({'code': 404, 'msg': '会话不存在', 'data': None})
    else:
        session = ZhishujingSession.objects.create(
            user=user,
            title=_auto_title(message),
            messages=[],
        )

    # 意图识别
    detector = get_detector()
    top_ability = detector.get_top_ability(message)
    ability_id = top_ability["ability_id"]
    ability_name = top_ability["name"]

    # 追加用户消息
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    messages = list(session.messages or [])
    messages.append({
        'role': 'user',
        'content': message,
        'timestamp': timestamp,
    })

    # 构建历史消息（AI上下文）
    history = [
        {'role': m['role'], 'content': m['content']}
        for m in messages[-20:]  # 只保留最近20轮
    ]

    # 获取市场数据（仅首条消息注入）
    is_first_message = len([m for m in messages if m['role'] == 'assistant']) == 0
    market_context = ''
    if is_first_message:
        market_provider = get_market_provider()
        market_context = market_provider.build_context()

    # 构建注入用户上下文
    if user_context:
        ctx_str = "\n\n---\n## 用户当前上下文\n"
        if user_context.get('page'):
            ctx_str += f"- 当前页面：{user_context['page']}\n"
        if user_context.get('prediction'):
            ctx_str += f"- 最近薪资预测：{json.dumps(user_context['prediction'], ensure_ascii=False)}\n"
        if user_context.get('resume_score'):
            ctx_str += f"- 最近简历评分：{user_context['resume_score']}分\n"
        history.insert(0, {'role': 'system', 'content': f"（以下为用户当前的平台上下文信息，供你参考）{ctx_str}"})

    # 构建系统提示词
    system_prompt = _build_system_prompt(market_context, ability_id)
    full_messages = [{'role': 'system', 'content': system_prompt}] + history

    client = get_client()

    # 流式输出
    if stream:
        def generate():
            collected = []
            for chunk in client.chat_stream(full_messages):
                collected.append(chunk)
                yield f"data: {json.dumps({'chunk': chunk})}\n\n"
            # 保存完整消息
            full_reply = ''.join(collected)
            if full_reply:
                _save_reply(session, messages, full_reply, ability_id, is_first_message, message)
            yield "data: [DONE]\n\n"

        response = StreamingHttpResponse(
            generate(),
            content_type='text/event-stream',
        )
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        return response

    # 非流式输出
    reply, error = client.chat(full_messages)

    if error:
        # 尝试 fallback 回复
        reply = _fallback_reply(message)
        source = 'fallback'
    else:
        source = 'deepseek_ai'

    # 保存AI回复
    messages.append({
        'role': 'assistant',
        'content': reply,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'ability': ability_id,
        'source': source,
    })
    session.messages = messages

    # 更新标题
    if is_first_message:
        session.title = _auto_title(message)

    session.save(update_fields=['messages', 'title'])

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'session_id': session.id,
            'reply': reply,
            'title': session.title,
            'source': source,
            'ability': {
                'id': ability_id,
                'name': ability_name,
                'icon': top_ability.get('icon', 'message-circle'),
            },
        }
    })


def _save_reply(session, messages, reply, ability_id, is_first_message, raw_message):
    """保存 AI 回复到会话"""
    messages.append({
        'role': 'assistant',
        'content': reply,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'ability': ability_id,
        'source': 'deepseek_ai',
    })
    session.messages = messages
    if is_first_message:
        session.title = _auto_title(raw_message)
    session.save(update_fields=['messages', 'title'])


# ==================== 会话管理 ====================

@api_view(['GET'])
def session_list(request):
    """获取当前用户的会话列表"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try: page = int(request.GET.get('page', 1))
    except (ValueError, TypeError): page = 1
    try: limit = min(int(request.GET.get('limit', 20)), 50)
    except (ValueError, TypeError): limit = 20
    offset = (page - 1) * limit

    qs = ZhishujingSession.objects.filter(user=user).order_by('-updated_at')
    total = qs.count()
    items = [s.to_dict() for s in qs[offset:offset + limit]]

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'total': total,
            'page': page,
            'limit': limit,
            'items': items,
        }
    })


@api_view(['GET'])
def session_detail(request, session_id):
    """获取会话详情（含完整消息历史）"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        session = ZhishujingSession.objects.get(id=session_id, user=user)
    except ZhishujingSession.DoesNotExist:
        return Response({'code': 404, 'msg': '会话不存在', 'data': None})

    return Response({
        'code': 200,
        'msg': 'success',
        'data': session.to_dict(),
    })


@api_view(['PATCH'])
def session_update(request, session_id):
    """更新会话（标题/状态）"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        session = ZhishujingSession.objects.get(id=session_id, user=user)
    except ZhishujingSession.DoesNotExist:
        return Response({'code': 404, 'msg': '会话不存在', 'data': None})

    title = request.data.get('title', '').strip()
    status = request.data.get('status', '').strip()

    if title:
        session.title = title[:200]
    if status in ('active', 'archived'):
        session.status = status

    session.save(update_fields=['title', 'status'])
    return Response({'code': 200, 'msg': '更新成功', 'data': session.to_dict()})


@api_view(['POST', 'DELETE'])
def session_delete(request, session_id):
    """删除会话"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        session = ZhishujingSession.objects.get(id=session_id, user=user)
    except ZhishujingSession.DoesNotExist:
        return Response({'code': 404, 'msg': '会话不存在', 'data': None})

    session.delete()
    return Response({'code': 200, 'msg': '删除成功', 'data': None})


# ==================== 配置 & 快捷操作 ====================

@api_view(['GET'])
@permission_classes([AllowAny])
def zhishujing_config(request):
    """获取职鼠精配置（人设信息 + 快捷操作）"""
    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'persona': {
                'name': ZHISHUJING_PERSONA_TRAITS['name'],
                'name_en': ZHISHUJING_PERSONA_TRAITS['name_en'],
                'tagline': ZHISHUJING_PERSONA_TRAITS['tagline'],
                'expertise': ZHISHUJING_PERSONA_TRAITS['expertise'],
                'primary_color': ZHISHUJING_PERSONA_TRAITS['primary_color'],
                'secondary_color': ZHISHUJING_PERSONA_TRAITS['secondary_color'],
            },
            'quick_actions': ZHISHUJING_QUICK_ACTIONS,
            'greeting': ZHISHUJING_GREETINGS['first_time'],
        }
    })


@api_view(['GET'])
def zhishujing_greeting(request):
    """获取个性化欢迎语"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    # 检查是否有历史会话
    has_history = ZhishujingSession.objects.filter(user=user).exists()

    if not has_history:
        greeting = ZHISHUJING_GREETINGS['first_time']
    else:
        # 根据时间段返回不同欢迎语
        hour = datetime.now().hour
        if hour < 12:
            greeting = ZHISHUJING_GREETINGS['morning']
        elif hour < 18:
            greeting = ZHISHUJING_GREETINGS['afternoon']
        else:
            greeting = ZHISHUJING_GREETINGS['evening']

    return Response({
        'code': 200,
        'msg': 'success',
        'data': {
            'greeting': greeting,
            'has_history': has_history,
        }
    })


# ==================== Fallback 回复 ====================

def _fallback_reply(user_message: str) -> str:
    """API 不可用时的规则回复"""
    msg_lower = user_message.lower()

    # 关键词匹配
    keywords_map = {
        '薪资': '吱吱~ 根据平台最新数据，全国岗位整体平均月薪约15,000元。IT互联网、金融行业薪资领先，AI相关岗位平均薪资可达25,000元以上。具体薪资受城市、学历、经验影响较大。建议使用平台的薪资预测功能获取更精准的评估哦~',
        '转行': '吱吱~ 转行确实需要好好规划！本鼠建议从三个维度入手：1）技能盘点——看看你现在会的技能能迁移到哪些岗位；2）学习路径——通过课程和项目补齐目标行业的技能短板；3）经验积累——从小项目或实习开始积累行业经验。要不要先告诉本鼠你目前在做什么、想转去哪行？',
        '城市': '吱吱~ 从平台数据来看，深圳、上海、北京是岗位最多、薪资最高的三大城市。不过选城市不能只看薪资哦——还要考虑生活成本、行业聚集度和你个人的发展规划。比如深圳在IT和智能硬件方面很强，上海的金融业发达，北京互联网和AI公司多。你想了解哪个城市的情况？',
        '面试': '吱吱~ 面试这件事本鼠最熟了！记住几个要点：1）用STAR法则组织项目经历；2）准备3-5个有针对性的反问问题；3）薪资谈判时给出区间而非单一数字；4）面试前一定要研究目标公司和行业。平台的AI模拟面试功能也可以帮你提前练练手哦~',
        '简历': '吱吱~ 简历是敲门砖，一定要打磨好！本鼠的建议：1）每条经历用STAR法则（情境→任务→行动→结果）来写；2）尽量用量化数据支撑成果（提升XX%、管理XX人团队等）；3）用强势动词开头（主导/推动/达成）；4）根据目标岗位定制关键词。你可以上传简历让本鼠帮你详细分析！',
        '技能': '吱吱~ 目前在平台上最抢手的技能集中在AI/机器学习、大数据开发、云计算和前后端开发。Python和Java是需求量最大的编程语言。从趋势看，AI相关技能的需求增速最快——本鼠建议你精通一门核心技术的同时，也拓展一下AI方向的知识面！',
    }

    for keyword, reply in keywords_map.items():
        if keyword in msg_lower:
            return f"{reply}\n\n[Tip] 提示：当前AI服务暂不可用，以上是基于平台数据的通用建议。如需更个性化的指导，请稍后再试~"

    # 默认回复
    return (
        "吱吱~ 感谢你的提问！\n\n"
        "作为你的专属职场参谋，本鼠通常会结合平台真实的招聘市场数据来给你具体的建议。\n\n"
        "目前AI服务暂时不可用，建议你：\n"
        "1. 浏览「可视化分析」了解市场行情\n"
        "2. 使用「AI薪资预测」评估你的市场价值\n"
        "3. 查看「知名企业库」了解目标公司\n"
        "4. 上传简历获取AI诊断\n"
        "5. 稍后再来找本鼠聊更具体的问题~\n\n"
        "试试问本鼠：「Python开发在深圳能拿多少？」「帮我规划一下职业发展」「我的简历有什么问题？」"
    )
