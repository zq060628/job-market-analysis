"""
简历优化 API — 上传简历、AI分析、历史管理
"""
import os
import logging
import chardet
from django.conf import settings
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response

from apps.users.views import _require_login
from .models import Resume
from .serializers import ResumeUploadSerializer
from .analyzer import ResumeAnalyzer

logger = logging.getLogger(__name__)

# 允许的文件类型和大小限制
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'doc', 'txt'}
ALLOWED_MIME_TYPES = {
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # docx
    'application/msword',  # doc
    'text/plain',
}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB


def _parse_pdf(file_obj):
    """解析 PDF 文件，提取文本"""
    import pdfplumber
    text_parts = []
    with pdfplumber.open(file_obj) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return '\n'.join(text_parts)


def _parse_docx(file_obj):
    """解析 DOCX 文件，提取文本"""
    from docx import Document
    doc = Document(file_obj)
    text_parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            text_parts.append(para.text.strip())
    # 也提取表格中的文本
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    text_parts.append(cell.text.strip())
    return '\n'.join(text_parts)


def _parse_txt(file_obj):
    """解析 TXT 文件，自动检测编码"""
    raw = file_obj.read()
    result = chardet.detect(raw)
    encoding = result['encoding'] or 'utf-8'
    try:
        return raw.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return raw.decode('utf-8', errors='replace')


PARSERS = {
    'pdf': _parse_pdf,
    'docx': _parse_docx,
    'doc': _parse_docx,  # doc 文件尝试用 docx 解析器
    'txt': _parse_txt,
}


def _extract_text(file_obj, ext):
    """根据文件类型提取文本"""
    parser = PARSERS.get(ext)
    if not parser:
        return ''
    try:
        return parser(file_obj)
    except Exception as e:
        # 解析失败时返回空字符串，由调用方处理
        logger.error(f"Parse error for {ext}: {e}")
        return ''


@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def resume_upload(request):
    """上传简历文件，解析文本并调用AI分析"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    serializer = ResumeUploadSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({'code': 400, 'msg': '请选择要上传的文件', 'data': None})

    uploaded_file = serializer.validated_data['file']

    # 校验文件类型
    original_name = uploaded_file.name
    ext = original_name.rsplit('.', 1)[-1].lower() if '.' in original_name else ''
    if ext not in ALLOWED_EXTENSIONS:
        return Response({
            'code': 400,
            'msg': f'不支持的文件格式，请上传 {", ".join(ALLOWED_EXTENSIONS).upper()} 文件',
            'data': None
        })

    # 校验文件 MIME 类型
    content_type = uploaded_file.content_type or ''
    if content_type and content_type not in ALLOWED_MIME_TYPES:
        logger.warning(f"Rejected file with MIME type: {content_type}")
        return Response({
            'code': 400,
            'msg': f'不支持的文件类型，请上传 {", ".join(ALLOWED_EXTENSIONS).upper()} 文件',
            'data': None
        })

    # 校验文件大小
    if uploaded_file.size > MAX_FILE_SIZE:
        return Response({
            'code': 400,
            'msg': '文件大小不能超过5MB',
            'data': None
        })

    # 提取文本
    raw_text = _extract_text(uploaded_file, ext)
    if not raw_text or not raw_text.strip():
        return Response({
            'code': 400,
            'msg': '无法从文件中提取文本内容，请确保文件包含可读文字',
            'data': None
        })

    # 重置文件指针，保存文件
    uploaded_file.seek(0)
    # 生成安全的文件名
    import time
    safe_name = f"{user.id}_{int(time.time())}_{original_name}"

    resume = Resume.objects.create(
        user=user,
        original_filename=original_name,
        file_type=ext,
        raw_text=raw_text,
    )
    # 单独保存文件
    resume.file.save(safe_name, uploaded_file, save=True)

    # 调用 AI 分析
    analyzer = ResumeAnalyzer()
    result = analyzer.analyze(raw_text)

    # 保存分析结果
    resume.score = result.get('overall_score', 0)
    resume.analysis_result = result
    resume.save(update_fields=['score', 'analysis_result'])

    return Response({
        'code': 200,
        'msg': '简历分析完成',
        'data': resume.to_dict(),
    })


@api_view(['GET'])
def resume_list(request):
    """获取当前用户的简历列表（分页）"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    page = int(request.GET.get('page', 1))
    limit = min(int(request.GET.get('limit', 10)), 50)
    offset = (page - 1) * limit

    qs = Resume.objects.filter(user=user).order_by('-created_at')
    total = qs.count()
    items = [r.to_dict() for r in qs[offset:offset + limit]]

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
def resume_detail(request, resume_id):
    """获取单条简历详情及分析结果"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        resume = Resume.objects.get(id=resume_id, user=user)
    except Resume.DoesNotExist:
        return Response({'code': 404, 'msg': '简历记录不存在', 'data': None})

    return Response({
        'code': 200,
        'msg': 'success',
        'data': resume.to_dict(),
    })


@api_view(['DELETE'])
def resume_delete(request, resume_id):
    """删除简历记录"""
    user = _require_login(request)
    if not user:
        return Response({'code': 401, 'msg': '未登录', 'data': None})

    try:
        resume = Resume.objects.get(id=resume_id, user=user)
    except Resume.DoesNotExist:
        return Response({'code': 404, 'msg': '简历记录不存在', 'data': None})

    # 删除物理文件
    if resume.file:
        resume.file.delete(save=False)
    resume.delete()

    return Response({
        'code': 200,
        'msg': '删除成功',
        'data': None,
    })
