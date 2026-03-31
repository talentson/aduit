from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Dict, Optional

from app.services.llm_service import llm_manager
from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class AuditWenRequest(BaseModel):
    """AuditWen请求模型"""
    query: str
    context: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 1000


class AuditWenResponse(BaseModel):
    """AuditWen响应模型"""
    answer: str
    model: str
    processing_time: float


class AuditWenBatchRequest(BaseModel):
    """AuditWen批量请求模型"""
    queries: List[str]
    temperature: float = 0.7
    max_tokens: int = 500


class AuditWenBatchResponse(BaseModel):
    """AuditWen批量响应模型"""
    answers: List[str]
    model: str
    processing_time: float


class AuditWenAnalysisRequest(BaseModel):
    """AuditWen分析请求模型"""
    content: str
    audit_type: str = "财务审计"
    dimensions: List[str] = ["risk", "compliance", "efficiency", "effectiveness"]
    context: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2000


class AuditWenRiskAssessmentRequest(BaseModel):
    """AuditWen风险评估请求模型"""
    content: str
    industry: str = "通用"
    risk_types: List[str] = ["财务风险", "运营风险", "合规风险", "战略风险"]
    context: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 1500


class AuditWenComplianceCheckRequest(BaseModel):
    """AuditWen合规性检查请求模型"""
    content: str
    regulations: List[str] = ["会计法", "审计法", "企业会计准则"]
    context: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 1500


class AuditWenDocumentAnalysisRequest(BaseModel):
    """AuditWen文档分析请求模型"""
    content: str
    document_type: str = "财务报表"
    analysis_type: str = "全面分析"
    context: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2000


@router.post("/auditwen/chat", response_model=AuditWenResponse)
async def auditwen_chat(request: AuditWenRequest):
    """AuditWen审计知识问答接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建消息
        messages = [
            {"role": "user", "content": request.query}
        ]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        answer = llm_manager.chat("auditwen", messages, 
                                 temperature=request.temperature, 
                                 max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        return AuditWenResponse(
            answer=answer,
            model="auditwen",
            processing_time=processing_time
        )
    except Exception as e:
        logger.error(f"AuditWen chat error: {e}")
        raise HTTPException(status_code=500, detail=f"AuditWen服务出错: {str(e)}")


@router.post("/auditwen/batch", response_model=AuditWenBatchResponse)
async def auditwen_batch(request: AuditWenBatchRequest):
    """AuditWen批量问答接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建批量消息
        batch_messages = []
        for query in request.queries:
            batch_messages.append([{"role": "user", "content": query}])
        
        # 使用AuditWen模型进行批量处理
        answers = llm_manager.batch_chat("auditwen", batch_messages)
        
        processing_time = time.time() - start_time
        
        return AuditWenBatchResponse(
            answers=answers,
            model="auditwen",
            processing_time=processing_time
        )
    except Exception as e:
        logger.error(f"AuditWen batch error: {e}")
        raise HTTPException(status_code=500, detail=f"AuditWen批量服务出错: {str(e)}")


@router.get("/auditwen/models")
async def get_auditwen_models():
    """获取可用的AuditWen模型"""
    try:
        models = llm_manager.list_models()
        # 过滤出AuditWen相关模型
        auditwen_models = [model for model in models if "auditwen" in model.lower()]
        return {"models": auditwen_models}
    except Exception as e:
        logger.error(f"Get AuditWen models error: {e}")
        raise HTTPException(status_code=500, detail=f"获取模型列表失败: {str(e)}")


@router.post("/auditwen/analyze")
async def auditwen_analyze(request: AuditWenRequest):
    """AuditWen审计分析接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建审计分析提示
        analysis_prompt = f"""请对以下审计相关内容进行专业分析：

{request.query}

请从以下几个方面进行分析：
1. 问题识别：识别可能存在的审计问题
2. 法规依据：指出相关的审计法规和准则
3. 风险评估：评估问题的严重程度和潜在影响
4. 改进建议：提出具体的整改建议
5. 合规性判断：判断是否符合相关法规要求

请提供详细、专业、客观的分析报告。"""
        
        messages = [{"role": "user", "content": analysis_prompt}]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        analysis = llm_manager.chat("auditwen", messages, 
                                  temperature=request.temperature, 
                                  max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        return {
            "analysis": analysis,
            "model": "auditwen",
            "processing_time": processing_time
        }
    except Exception as e:
        logger.error(f"AuditWen analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"AuditWen分析服务出错: {str(e)}")


@router.post("/auditwen/audit-analysis")
async def auditwen_audit_analysis(request: AuditWenAnalysisRequest):
    """AuditWen专业审计分析接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建专业审计分析提示
        analysis_prompt = f"""请对以下审计内容进行专业分析：

{request.content}

审计类型：{request.audit_type}
分析维度：{', '.join(request.dimensions)}

请提供详细的审计分析报告，包括：
1. 问题识别：识别可能存在的审计问题
2. 风险评估：评估问题的严重程度和潜在影响
3. 合规性分析：判断是否符合相关法规要求
4. 改进建议：提出具体的整改建议
5. 审计结论：给出专业的审计结论

请确保分析报告专业、准确、详细，符合审计准则和法规要求。"""
        
        messages = [{"role": "user", "content": analysis_prompt}]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        analysis = llm_manager.chat("auditwen", messages, 
                                  temperature=request.temperature, 
                                  max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        # 解析分析结果，提取关键洞察
        insights = parse_audit_insights(analysis)
        
        return {
            "analysis": analysis,
            "insights": insights,
            "model": "auditwen",
            "processing_time": processing_time
        }
    except Exception as e:
        logger.error(f"Audit analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"审计分析服务出错: {str(e)}")


@router.post("/auditwen/risk-assessment")
async def auditwen_risk_assessment(request: AuditWenRiskAssessmentRequest):
    """AuditWen风险评估接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建风险评估提示
        risk_prompt = f"""请对以下内容进行风险评估：

{request.content}

行业类型：{request.industry}
风险类型：{', '.join(request.risk_types)}

请提供详细的风险评估报告，包括：
1. 风险识别：识别可能存在的各类风险
2. 风险分析：分析风险的性质、原因和潜在影响
3. 风险评级：对风险进行等级评估（低、中、高）
4. 风险应对：提出具体的风险应对措施
5. 风险监控：建议风险监控的方法和频率

请确保评估报告专业、客观、全面，符合审计风险评估的专业要求。"""
        
        messages = [{"role": "user", "content": risk_prompt}]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        assessment = llm_manager.chat("auditwen", messages, 
                                    temperature=request.temperature, 
                                    max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        return {
            "assessment": assessment,
            "model": "auditwen",
            "processing_time": processing_time
        }
    except Exception as e:
        logger.error(f"Risk assessment error: {e}")
        raise HTTPException(status_code=500, detail=f"风险评估服务出错: {str(e)}")


@router.post("/auditwen/compliance-check")
async def auditwen_compliance_check(request: AuditWenComplianceCheckRequest):
    """AuditWen合规性检查接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建合规性检查提示
        compliance_prompt = f"""请对以下内容进行合规性检查：

{request.content}

适用法规：{', '.join(request.regulations)}

请提供详细的合规性检查报告，包括：
1. 合规性分析：分析是否符合相关法规要求
2. 法规依据：引用具体的法规条款
3. 不合规问题：指出存在的不合规问题
4. 整改建议：提出具体的整改措施
5. 合规性结论：给出明确的合规性结论

请确保检查报告专业、准确、详细，符合审计合规性检查的专业要求。"""
        
        messages = [{"role": "user", "content": compliance_prompt}]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        compliance = llm_manager.chat("auditwen", messages, 
                                    temperature=request.temperature, 
                                    max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        return {
            "compliance": compliance,
            "model": "auditwen",
            "processing_time": processing_time
        }
    except Exception as e:
        logger.error(f"Compliance check error: {e}")
        raise HTTPException(status_code=500, detail=f"合规性检查服务出错: {str(e)}")


@router.post("/auditwen/document-analysis")
async def auditwen_document_analysis(request: AuditWenDocumentAnalysisRequest):
    """AuditWen文档分析接口"""
    import time
    start_time = time.time()
    
    try:
        # 构建文档分析提示
        document_prompt = f"""请对以下文档进行专业分析：

{request.content}

文档类型：{request.document_type}
分析类型：{request.analysis_type}

请提供详细的文档分析报告，包括：
1. 文档概述：概括文档的主要内容和结构
2. 关键发现：识别文档中的关键信息和问题
3. 合规性分析：分析文档内容的合规性
4. 风险评估：评估文档相关的风险
5. 改进建议：提出具体的改进建议

请确保分析报告专业、全面、深入，符合审计文档分析的专业要求。"""
        
        messages = [{"role": "user", "content": document_prompt}]
        
        if request.context:
            messages.insert(0, {"role": "system", "content": request.context})
        
        # 使用AuditWen模型
        analysis = llm_manager.chat("auditwen", messages, 
                                  temperature=request.temperature, 
                                  max_tokens=request.max_tokens)
        
        processing_time = time.time() - start_time
        
        return {
            "analysis": analysis,
            "model": "auditwen",
            "processing_time": processing_time
        }
    except Exception as e:
        logger.error(f"Document analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"文档分析服务出错: {str(e)}")


def parse_audit_insights(analysis: str) -> Dict[str, any]:
    """解析审计分析结果，提取关键洞察"""
    insights = {
        "risk_level": "中等",
        "compliance_status": "基本合规",
        "recommendations": [],
        "key_issues": []
    }
    
    # 简单的解析逻辑，实际应用中可以使用更复杂的NLP技术
    if "重大风险" in analysis or "高风险" in analysis:
        insights["risk_level"] = "高"
    elif "低风险" in analysis:
        insights["risk_level"] = "低"
    
    if "不合规" in analysis or "违规" in analysis:
        insights["compliance_status"] = "不合规"
    elif "完全合规" in analysis:
        insights["compliance_status"] = "完全合规"
    
    # 提取建议
    if "建议" in analysis:
        lines = analysis.split('\n')
        for line in lines:
            if "建议" in line:
                insights["recommendations"].append(line.strip())
    
    # 提取关键问题
    if "问题" in analysis:
        lines = analysis.split('\n')
        for line in lines:
            if "问题" in line:
                insights["key_issues"].append(line.strip())
    
    return insights
