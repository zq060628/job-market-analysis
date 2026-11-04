"""
AI 薪资预测 API v2

核心接口:
  POST /predict/smart  — 能力画像+市场映射（推荐）
  POST /predict/fast   — ML快速预测（兼容旧版）
  GET  /feature-importance — ML模型特征重要性

新增 v2 能力维度:
  skills, competitions, internships, papers, projects, certificates,
  school_tier, major_match
"""
import json
import os
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

_MODELS_DIR = os.path.join(os.path.dirname(__file__), 'models')
_METADATA_PATH = os.path.join(_MODELS_DIR, 'metadata_v1.json')


def _parse_request_params(data):
    """解析请求参数，新旧格式兼容"""
    params = {}

    # 基础必填
    for key in ['city', 'education', 'experience']:
        params[key] = data.get(key, '')

    # 岗位类型（兼容 type / job_type）
    params['job_type'] = data.get('type') or data.get('job_type', '')
    params['scale'] = data.get('scale') or data.get('scale', '100-499')
    params['industry'] = data.get('industry', '')
    params['job_name'] = data.get('job_name') or data.get('expected_role', '')
    params['use_llm'] = data.get('use_llm', data.get('use_llm_explanation', True))

    # 旧版参数
    params['skill'] = data.get('skill', '')
    params['skill_count'] = data.get('skill_count', 3)

    # ── 新版能力维度参数 ──

    # 技能体系
    params['skills'] = data.get('skills', None)

    # 竞赛履历
    params['competitions'] = data.get('competitions', None)

    # 实习经历
    params['internships'] = data.get('internships', None)

    # 论文产出
    params['papers'] = data.get('papers', None)

    # 项目经验
    params['projects'] = data.get('projects', None)

    # 证书
    params['certificates'] = data.get('certificates', None)

    # 学历补充
    params['school_tier'] = data.get('school_tier', '未知')
    params['major_match'] = data.get('major_match', '未知')

    return params


# ══════════════════════════════════════════════════════════════════
# 主接口: 能力画像预测（推荐）
# ══════════════════════════════════════════════════════════════════

@api_view(['POST'])
@permission_classes([AllowAny])
def predict_smart(request):
    """
    智能薪资预测 v2 — 基于求职者能力画像 + 市场校准

    输入示例:
    {
        "city": "上海",
        "education": "本科",
        "experience": "1-3年",
        "type": "Java开发",
        "scale": "100-499",

        // ── 能力维度（全部可选，越完整预测越准） ──
        "skills": [
            {"name": "Java", "level": "精通"},
            {"name": "Spring Boot", "level": "熟练"},
            {"name": "MySQL", "level": "熟练"}
        ],
        "competitions": [
            {"name": "ACM-ICPC", "level": "国际", "award": "二等奖"}
        ],
        "internships": [
            {"company": "字节跳动", "role": "后端开发", "months": 4, "relevant": true}
        ],
        "papers": [
            {"level": "EI", "position": "一作", "field": "NLP"}
        ],
        "projects": [
            {"name": "分布式任务调度平台", "scale": "中型", "role": "主导", "tech_depth": "high"}
        ],
        "certificates": ["AWS-SAA"],
        "school_tier": "211",
        "major_match": "对口",
        "use_llm": true
    }
    """
    p = _parse_request_params(request.data)

    # 校验
    required = ['city', 'education', 'experience']
    missing = [f for f in required if not p[f]]
    if missing:
        return Response({
            'code': 400, 'msg': f'缺少参数: {", ".join(missing)}', 'data': None
        }, status=400)

    if not p['job_type']:
        return Response({
            'code': 400, 'msg': '缺少参数: type (岗位类型)', 'data': None
        }, status=400)

    from .predictor import get_predictor
    predictor = get_predictor()

    result = predictor.predict_smart(
        city=p['city'],
        education=p['education'],
        experience=p['experience'],
        job_type=p['job_type'],
        scale=p['scale'],
        skill=p['skill'],
        industry=p['industry'],
        job_name=p['job_name'],
        skill_count=p['skill_count'],
        use_llm=p['use_llm'],
        # 新能力维度
        skills=p['skills'],
        competitions=p['competitions'],
        internships=p['internships'],
        papers=p['papers'],
        projects=p['projects'],
        certificates=p['certificates'],
        school_tier=p['school_tier'],
        major_match=p['major_match'],
    )

    return Response({
        'code': 200,
        'msg': 'success',
        'data': result,
    })


# ══════════════════════════════════════════════════════════════════
# 兼容旧接口
# ══════════════════════════════════════════════════════════════════

@api_view(['POST'])
@permission_classes([AllowAny])
def predict_salary(request):
    """
    旧版薪资预测接口 — 兼容旧调用方
    内部委托给 predict_smart 的新逻辑
    """
    p = _parse_request_params(request.data)

    required = ['city', 'education', 'experience', 'type', 'scale']
    missing = [f for f in required if f not in request.data or not request.data.get(f)]
    if missing:
        return Response({
            'code': 400, 'msg': f'缺少参数: {", ".join(missing)}', 'data': None
        }, status=400)

    from .predictor import get_predictor
    predictor = get_predictor()

    result = predictor.predict_smart(
        city=p['city'],
        education=p['education'],
        experience=p['experience'],
        job_type=p['job_type'],
        scale=p['scale'],
        skill=p['skill'],
        industry=p['industry'],
        job_name=p['job_name'],
        skill_count=p['skill_count'],
        use_llm=p['use_llm'],
        skills=p['skills'],
        competitions=p['competitions'],
        internships=p['internships'],
        papers=p['papers'],
        projects=p['projects'],
        certificates=p['certificates'],
        school_tier=p['school_tier'],
        major_match=p['major_match'],
    )

    return Response({
        'code': 200,
        'msg': 'success',
        'data': result,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def predict_fast(request):
    """快速预测 — ML only（轻量、离线可用）"""
    required = ['city', 'education', 'experience', 'type', 'scale']
    missing = [f for f in required if f not in request.data or not request.data.get(f)]
    if missing:
        return Response({
            'code': 400, 'msg': f'缺少参数: {", ".join(missing)}', 'data': None
        }, status=400)

    from .predictor import get_predictor
    predictor = get_predictor()

    result = predictor.predict_fast(
        city=request.data['city'],
        education=request.data['education'],
        experience=request.data['experience'],
        job_type=request.data['type'],
        scale=request.data['scale'],
        skill=request.data.get('skill', ''),
        industry=request.data.get('industry', ''),
        job_name=request.data.get('job_name', ''),
        skill_count=request.data.get('skill_count', 3),
    )

    return Response({
        'code': 200,
        'msg': 'success',
        'data': result,
    })


# ══════════════════════════════════════════════════════════════════
# 特征重要性
# ══════════════════════════════════════════════════════════════════

@api_view(['GET'])
@permission_classes([AllowAny])
def feature_importance(request):
    """获取 ML 模型特征重要性"""
    try:
        if not os.path.exists(_METADATA_PATH):
            return Response({
                'code': 404, 'msg': '模型元数据不存在，请先运行 train.py 训练模型',
                'data': None,
            })

        with open(_METADATA_PATH, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        global_importance = metadata.get('global_importance', {})
        result = {}
        for name, imp_value in global_importance.items():
            result[name] = {'importance': round(float(imp_value), 4)}

        return Response({
            'code': 200, 'msg': 'success',
            'data': {
                'importance': result,
                'model_version': metadata.get('version', 'unknown'),
                'n_samples': metadata.get('n_samples', 0),
                'n_features': metadata.get('n_features', 0),
                'test_r2': metadata.get('test_r2', 0),
                'test_mae': metadata.get('test_mae', 0),
            }
        })

    except Exception as e:
        return Response({'code': 500, 'msg': str(e), 'data': None})
