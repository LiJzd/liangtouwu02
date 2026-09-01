package com.liangtouwu.business.service;

import com.liangtouwu.business.dto.AlertBroadcastRequest;
import com.liangtouwu.business.dto.ai.*;
import com.liangtouwu.domain.entity.Alert;

/**
 * AI Tool 服务接口
 *
 * 职责：
 * 1. 为 AI Agent 提供数据查询服务
 * 2. 强制租户隔离（所有方法必须传入租户标识）
 * 3. 数据扁平化处理
 *
 * <h3>关于参数名 userId</h3>
 * 各方法的首个参数是<b>租户标识</b>，而非登录用户名。名称沿用 {@code userId} 是为了
 * 与其承载的数据库列 {@code pig.user_id}（见迁移脚本 001）保持一致——该列存放的
 * 是猪场编号，同一猪场的多个账号共享同一取值。
 *
 * <p>调用方必须传入 {@code VerifiedIdentity.getTenantId()}。传入登录用户名会让
 * 每个账号只能看到以自己用户名打标的猪只，即静默返回空结果。
 */
public interface AiToolService {

    /**
     * 列出猪只列表
     * 
     * @param userId 租户标识（猪场编号），取自已验证身份的 tenantId
     * @param request 查询参数
     * @return 猪只列表
     */
    PigListResponse listPigs(String userId, PigListRequest request);

    /**
     * 查询猪只详细档案
     * 
     * @param userId 租户标识（猪场编号），取自已验证身份的 tenantId
     * @param request 查询参数
     * @return 猪只档案
     */
    PigInfoResponse getPigInfo(String userId, PigInfoRequest request);

    /**
     * 查询异常猪只列表
     * 
     * @param userId 租户标识（猪场编号），取自已验证身份的 tenantId
     * @param request 查询参数
     * @return 异常猪只列表
     */
    AbnormalPigsResponse getAbnormalPigs(String userId, AbnormalPigsRequest request);

    /**
     * 获取猪场统计概览
     * 
     * @param userId 租户标识（猪场编号），取自已验证身份的 tenantId
     * @param request 查询参数
     * @return 猪场统计
     */
    FarmStatsResponse getFarmStats(String userId, FarmStatsRequest request);

    Alert publishAlert(String userId, AlertBroadcastRequest request);
}
