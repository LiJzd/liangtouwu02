# -*- coding: utf-8 -*-
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Any, Dict
from datetime import datetime, timezone

class UnifiedIncomingMessage(BaseModel):
    """统一内部输入消息对象"""
    channel: Literal["qq", "wechat", "wecom", "feishu", "dingtalk", "sms", "web", "api", "cron"] = Field(..., description="消息来源渠道")
    external_user_id: str = Field(..., description="外部平台用户唯一ID")
    external_group_id: Optional[str] = Field(default=None, description="外部群组ID（如有）")
    raw_text: Optional[str] = Field(default=None, description="原始文本内容")
    images: List[str] = Field(default_factory=list, description="图片URL列表")
    voice_text: Optional[str] = Field(default=None, description="语音识别转换的文本")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tenant_hint: Optional[str] = Field(default=None, description="可能的租户提示")
    metadata: Dict[str, Any] = Field(default_factory=dict)

class UserContext(BaseModel):
    """统一用户/租户上下文对象"""
    internal_user_id: Optional[str] = Field(default=None, description="系统内部绑定的用户ID")
    tenant_id: Optional[str] = Field(default=None, description="绑定的租户ID")
    role: Optional[str] = Field(default=None, description="用户角色(如 admin, farmer, viewer)")
    permissions: List[str] = Field(default_factory=list, description="用户具体操作权限列表")
    is_bound: bool = Field(default=False, description="用户是否已在系统中绑定")

class PlanStep(BaseModel):
    """执行计划中的单个任务步骤"""
    step_id: str = Field(..., description="步骤唯一标识")
    tool_name: str = Field(..., description="Tool Registry中注册的工具或工作流名称")
    args: Dict[str, Any] = Field(default_factory=dict, description="传递给工具的参数")
    reason: str = Field(..., description="为什么要执行这一步的解释")
    risk_level: Literal["low", "medium", "high"] = Field(default="low", description="步骤风险等级")
    requires_confirmation: bool = Field(default=False, description="是否需要用户二次确认")

class ExecutionPlan(BaseModel):
    """由 Planner 输出的结构化执行计划"""
    intent: Literal[
        "single_pig_query",
        "disease_analysis",
        "growth_prediction",
        "farm_inspection",
        "daily_briefing",
        "environment_query",
        "alert_query",
        "composite_task",
        "unknown"
    ] = Field(..., description="解析出的用户意图")
    goal: str = Field(..., description="本次任务的整体目标")
    required_clarification: bool = Field(default=False, description="是否缺少必要参数需要追问")
    clarification_question: Optional[str] = Field(default=None, description="需要向用户追问的问题内容")
    steps: List[PlanStep] = Field(default_factory=list, description="具体执行步骤序列")
    final_response_style: Literal[
        "farmer_friendly_summary",
        "brief_report",
        "detailed_report"
    ] = Field(default="farmer_friendly_summary", description="期望的最终回复风格")

class StepResult(BaseModel):
    """单步工具执行结果"""
    step_id: str
    tool_name: str
    success: bool
    output: Any
    error_msg: Optional[str] = None

class GatewayState(BaseModel):
    """Social Agent Gateway 图状态定义 (用于 LangGraph)"""
    # 原始输入
    message: UnifiedIncomingMessage
    
    # 解析与鉴权
    user_context: Optional[UserContext] = None
    
    # 计划生成
    plan: Optional[ExecutionPlan] = None
    
    # 计划校验与权限 (校验通过且允许执行的计划)
    validated_plan: Optional[ExecutionPlan] = None
    
    # 阻断/追问原因 (如果有，则在这一步向用户返回信息)
    interruption_reason: Optional[str] = None
    interruption_message: Optional[str] = None
    
    # 执行过程
    execution_results: List[StepResult] = Field(default_factory=list)
    
    # 聚合结果
    final_response: Optional[str] = None
    
    # 审计使用
    trace_id: str = Field(default_factory=lambda: f"trace_{datetime.now(timezone.utc).timestamp()}")
    errors: List[str] = Field(default_factory=list)
