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
    """
    content_type = request.headers.get("content-type", "")
    
    channel = "web"
    user_id = "demo_user"
    user_input_text = ""
    image_urls = []
    metadata = {}
    image_temp_paths = []
    audio_path = None
    
    if "multipart/form-data" in content_type:
        form = await request.form()
        channel = str(form.get("channel", "web"))
        user_id = str(form.get("user_id", "demo_user"))
        metadata_raw = str(form.get("metadata", "{}"))
        try:
            import json
            metadata = json.loads(metadata_raw)
        except:
            metadata = {}
            
        # extract message
        if "message" in form:
            user_input_text = str(form.get("message", ""))
        elif "messages" in form:
            messages_raw = str(form.get("messages", "[]"))
            try:
                import json
                messages_list = json.loads(messages_raw)
                last_msg = messages_list[-1] if messages_list else {"content": ""}
                user_input_text = str(last_msg.get("content", ""))
            except:
                pass
                
        # Handle images
        image_urls_raw = str(form.get("image_urls", "[]"))
        try:
            import json
            image_urls = json.loads(image_urls_raw)
        except:
            image_urls = []
            
        import tempfile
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
            suffix = ".webm"
            if audio_field.filename and "." in audio_field.filename:
                suffix = f".{audio_field.filename.split('.')[-1]}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(await audio_field.read())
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
            
        image_urls = payload_data.get("image_urls", [])
        metadata = payload_data.get("metadata", {})

    if audio_path:
        try:
            from v1.logic.voice_to_text import file_to_text
            transcribed = await file_to_text(audio_path)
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
                tenant_id=metadata.get("tenant_id", "tenant_jinhua"),
                channel=channel,
            )
            return GatewayHandleResponse(
                success=dsh_res.get("success", True),
                reply=dsh_res.get("reply", "处理完成"),
                image="",
                data=dsh_res.get("data"),
                error_code=dsh_res.get("error_code"),
                metadata={"trace_id": dsh_res.get("trace_id", trace_id), "engine": "dsh"}
            )
        except Exception as dsh_err:
            logger.warning(f"DSH execution failed, falling back to legacy: {dsh_err}")

    # 构造统一个体输入
    unified_msg = UnifiedIncomingMessage(
        channel=channel,
        external_user_id=user_id,
        raw_text=user_input_text,
        images=image_urls,
        metadata=metadata
    )
    
    trace_id = metadata.get("trace_id", f"trace_{user_id}_{channel}")
    initial_state = {
        "message": unified_msg,
        "trace_id": trace_id
    }
    
    try:
        res = await gateway_app.ainvoke(initial_state)
        reply_text = res.get("final_response") or "系统暂时无法处理您的请求。"
        trace_id = res.get("trace_id", "")
        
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
            metadata={"trace_id": trace_id}
        )
    except Exception as e:
        logger.error(f"Gateway Execution Failed: {str(e)}", exc_info=True)
        return GatewayHandleResponse(
            success=False,
            reply=f"网关执行异常: {str(e)}",
            image="",
            error_code="INTERNAL_ERROR",
            metadata={"trace_id": "error"}
        )
    finally:
        import os
        if audio_path and os.path.exists(audio_path):
            try:
                os.unlink(audio_path)
            except:
                pass
        for path in image_temp_paths:
            if os.path.exists(path):
                try:
                    os.unlink(path)
                except:
                    pass
