# -*- coding: utf-8 -*-
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Any, Dict
import logging

from v1.logic.social_gateway.graph import gateway_app
from v1.logic.social_gateway.schemas import UnifiedIncomingMessage

logger = logging.getLogger("gateway_controller")
router = APIRouter()

class GatewayHandleRequest(BaseModel):
    channel: Literal["web", "qq", "wechat", "api"] = Field(..., description="调用渠道")
    user_id: str = Field(..., description="外部系统用户ID")
    message: str = Field(default="", description="用户文本请求")
    image_urls: List[str] = Field(default_factory=list, description="携带的图片链接")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="额外透传信息")

class GatewayHandleResponse(BaseModel):
    success: bool = Field(default=True)
    reply: str = Field(..., description="系统最终答复")
    image: Optional[str] = Field(default="", description="前端兼容图片字段")
    data: Optional[Any] = Field(default=None)
    error_code: Optional[str] = Field(default=None)
    metadata: Dict[str, Any] = Field(default_factory=dict)

@router.post("/handle", response_model=GatewayHandleResponse)
async def gateway_handle_api(request: Request):
    """
    系统统一的 Social Agent Gateway 入口。
    无论是 Web, QQ 还是其他渠道，未来都建议直接或通过 Adapter 转发到此接口。

    身份规则：边缘中间件已验签并把 VerifiedIdentity 挂到 request.state.identity，
    用户与租户一律取自该身份，请求体里自报的 user_id / tenant_id 只在开发模式下作为兜底。
    """
    import json
    import os
    import tempfile

    content_type = request.headers.get("content-type", "")

    channel = "web"
    user_id = "demo_user"
    user_input_text = ""
    image_urls: List[str] = []
    metadata: Dict[str, Any] = {}
    image_temp_paths: List[str] = []
    audio_path: Optional[str] = None
    audio_bytes: Optional[bytes] = None
    audio_filename = "voice.webm"

    try:
        if "multipart/form-data" in content_type:
            form = await request.form()
            channel = str(form.get("channel", "web"))
            user_id = str(form.get("user_id", "demo_user"))
            try:
                metadata = json.loads(str(form.get("metadata", "{}"))) or {}
            except (ValueError, TypeError):
                metadata = {}

            if "message" in form:
                user_input_text = str(form.get("message", ""))
            elif "messages" in form:
                try:
                    messages_list = json.loads(str(form.get("messages", "[]")))
                    last_msg = messages_list[-1] if messages_list else {"content": ""}
                    user_input_text = str(last_msg.get("content", ""))
                except (ValueError, TypeError, AttributeError):
                    user_input_text = ""

            try:
                image_urls = json.loads(str(form.get("image_urls", "[]"))) or []
            except (ValueError, TypeError):
                image_urls = []

            raw_images = form.getlist("images") if hasattr(form, "getlist") else (
                [form.get("images")] if form.get("images") else []
            )
            images = [f for f in raw_images if f and getattr(f, "filename", None)]
            for img in images:
                suffix = f".{img.filename.split('.')[-1]}" if "." in img.filename else ".jpg"
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(await img.read())
                    image_temp_paths.append(tmp.name)
            if image_temp_paths:
                image_urls.extend(image_temp_paths)

            audio_field = form.get("audio")
            if audio_field and getattr(audio_field, "filename", None):
                audio_filename = audio_field.filename or "voice.webm"
                suffix = f".{audio_filename.split('.')[-1]}" if "." in audio_filename else ".webm"
                audio_bytes = await audio_field.read()
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(audio_bytes)
                    audio_path = tmp.name
        else:
            payload_data = await request.json()
            channel = payload_data.get("channel", "web")
            user_id = payload_data.get("user_id", "demo_user")

            if "message" in payload_data:
                user_input_text = payload_data.get("message", "")
            elif "messages" in payload_data:
                messages_list = payload_data.get("messages", [])
                last_msg = messages_list[-1] if messages_list else {"content": ""}
                user_input_text = last_msg.get("content", "")

            image_urls = payload_data.get("image_urls", []) or []
            metadata = payload_data.get("metadata", {}) or {}

        # 可信身份覆盖自报身份
        identity = getattr(request.state, "identity", None)
        tenant_id = metadata.get("tenant_id", "tenant_jinhua")
        if identity is not None:
            user_id = identity.user_id
            tenant_id = identity.tenant_id
            metadata["tenant_id"] = tenant_id

        trace_id = metadata.get("trace_id") or f"trace_{user_id}_{channel}"

        if audio_bytes is not None:
            try:
                from v1.logic.voice_to_text import file_to_text
                transcribed = await file_to_text(audio_bytes, audio_filename)
                if transcribed and str(transcribed).strip():
                    user_input_text = str(transcribed).strip()
            except Exception as asr_err:
                logger.warning(f"Gateway ASR fallback triggered: {asr_err}")
            if not user_input_text:
                user_input_text = "请根据我上传的现场语音进行生猪健康与环控会诊"
            metadata["audio_path"] = audio_path

        logger.info(f"Gateway /handle invoked by {user_id} via {channel}")

        engine_header = request.headers.get("X-PigBot-Engine", "").lower().strip()
        if engine_header == "dsh":
            try:
                from runtime.agent_loop import global_agent_loop
                dsh_res = await global_agent_loop.run_turn(
                    session_id=metadata.get("session_id", f"sess_{user_id}"),
                    prompt=user_input_text,
                    user_id=user_id,
                    tenant_id=tenant_id,
                    channel=channel,
                )
                return GatewayHandleResponse(
                    success=dsh_res.get("success", True),
                    reply=dsh_res.get("reply", "处理完成"),
                    image="",
                    data=dsh_res.get("data"),
                    error_code=dsh_res.get("error_code"),
                    metadata={"trace_id": dsh_res.get("trace_id", trace_id), "engine": "dsh"},
                )
            except Exception as dsh_err:
                logger.warning(f"DSH execution failed, falling back to legacy: {dsh_err}")

        # 构造统一个体输入
        unified_msg = UnifiedIncomingMessage(
            channel=channel,
            external_user_id=user_id,
            raw_text=user_input_text,
            images=image_urls,
            metadata=metadata,
        )

        initial_state = {
            "message": unified_msg,
            "trace_id": trace_id,
        }

        res = await gateway_app.ainvoke(initial_state)
        reply_text = res.get("final_response") or "系统暂时无法处理您的请求。"
        trace_id = res.get("trace_id", trace_id)

        success = True
        error_code = None
        if res.get("interruption_reason"):
            success = False
            error_code = res.get("interruption_reason")
            reply_text = res.get("interruption_message") or reply_text

        return GatewayHandleResponse(
            success=success,
            reply=reply_text,
            image="",
            error_code=error_code,
            metadata={"trace_id": trace_id},
        )
    except Exception as e:
        logger.error(f"Gateway Execution Failed: {str(e)}", exc_info=True)
        return GatewayHandleResponse(
            success=False,
            reply="网关暂时无法处理该请求，请稍后重试",
            image="",
            error_code="INTERNAL_ERROR",
            metadata={"trace_id": "error"},
        )
    finally:
        # 无论解析、校验还是推理阶段出错，都清理落盘的临时文件
        for path in ([audio_path] if audio_path else []) + image_temp_paths:
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass
