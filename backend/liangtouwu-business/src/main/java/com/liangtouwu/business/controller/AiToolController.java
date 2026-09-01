package com.liangtouwu.business.controller;

import com.liangtouwu.business.dto.AlertBroadcastRequest;
import com.liangtouwu.business.dto.ai.*;
import com.liangtouwu.business.service.AiToolService;
import com.liangtouwu.common.security.VerifiedIdentity;
import com.liangtouwu.common.vo.ApiResponse;
import com.liangtouwu.domain.entity.Alert;
import jakarta.validation.Valid;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

/**
 * AI Tool 专用 API 控制器
 *
 * 设计原则：
 * 1. 扁平化 DTO：避免嵌套超过 2 层
 * 2. 精简字段：只返回 AI 需要的核心数据
 * 3. 租户隔离：租户标识<b>只</b>取自已验证身份
 *
 * <h3>租户标识来源的变更</h3>
 * 此前每个方法都以 {@code @RequestHeader("X-User-ID") String userId} 接收租户，
 * 而该请求头由调用方自行填写。对一个面向 AI Agent 的接口来说这尤其危险：
 * 提示词注入只要促使模型改一个请求头，就能读到其他猪场的数据；接口本身也无法
 * 分辨请求究竟来自哪个租户。
 *
 * <p>现在租户来自 {@link VerifiedIdentity#getTenantId()}——即 JWT 中经签名保护的
 * {@code tid} 声明。请求体、请求头与模型输出都无法影响它。
 */
@RestController
@RequestMapping("/v1/ai-tool")
public class AiToolController {

    private final AiToolService aiToolService;

    public AiToolController(AiToolService aiToolService) {
        this.aiToolService = aiToolService;
    }

    /**
     * 列出猪只列表
     */
    @PostMapping("/pigs/list")
    public ApiResponse<PigListResponse> listPigs(
        @AuthenticationPrincipal VerifiedIdentity identity,
        @RequestBody @Valid PigListRequest request
    ) {
        return ApiResponse.success(aiToolService.listPigs(tenantOf(identity), request));
    }

    /**
     * 查询猪只详细档案
     */
    @PostMapping("/pigs/info")
    public ApiResponse<PigInfoResponse> getPigInfo(
        @AuthenticationPrincipal VerifiedIdentity identity,
        @RequestBody @Valid PigInfoRequest request
    ) {
        return ApiResponse.success(aiToolService.getPigInfo(tenantOf(identity), request));
    }

    /**
     * 查询异常猪只列表
     */
    @PostMapping("/pigs/abnormal")
    public ApiResponse<AbnormalPigsResponse> getAbnormalPigs(
        @AuthenticationPrincipal VerifiedIdentity identity,
        @RequestBody @Valid AbnormalPigsRequest request
    ) {
        return ApiResponse.success(aiToolService.getAbnormalPigs(tenantOf(identity), request));
    }

    /**
     * 获取猪场统计概览
     */
    @PostMapping("/farm/stats")
    public ApiResponse<FarmStatsResponse> getFarmStats(
        @AuthenticationPrincipal VerifiedIdentity identity,
        @RequestBody(required = false) FarmStatsRequest request
    ) {
        return ApiResponse.success(aiToolService.getFarmStats(tenantOf(identity), request));
    }

    @PostMapping("/alerts/publish")
    public ApiResponse<Alert> publishAlert(
        @AuthenticationPrincipal VerifiedIdentity identity,
        @RequestBody AlertBroadcastRequest request
    ) {
        return ApiResponse.success(aiToolService.publishAlert(tenantOf(identity), request));
    }

    /**
     * 取出租户标识。
     *
     * <p>过滤链保证到达此处的请求均已认证，因此 {@code identity} 正常不会为 null。
     * 但一旦安全配置被改错，静默地把 null 传给下游会让查询退化成"无租户条件"，
     * 那是最坏的失败方式——跨租户数据泄露且毫无痕迹。因此在此显式失败。
     */
    private String tenantOf(VerifiedIdentity identity) {
        if (identity == null) {
            throw new IllegalStateException(
                    "缺少已验证身份：该接口必须经过认证过滤链，拒绝以无租户条件执行查询");
        }
        return identity.getTenantId();
    }
}
