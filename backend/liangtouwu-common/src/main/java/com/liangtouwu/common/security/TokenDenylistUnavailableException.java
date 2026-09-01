package com.liangtouwu.common.security;

/**
 * 吊销名单不可查询
 * =====================================
 * 与 {@link AuthenticationException}（凭证本身有问题）区分开：这是一个
 * <b>基础设施</b>故障，调用方无从改正。
 *
 * <p>存在这个异常类型，是为了让"查不到吊销名单"必须被显式处理，而不能顺着
 * {@code catch (Exception e) { return false; }} 变成"视为未吊销"。后者会让
 * 一次数据库抖动使吊销机制整体静默失效——所有已吊销的令牌重新可用，
 * 且日志里只有一条被忽略的告警。
 *
 * <p>正确的处理是拒绝请求：吊销状态未知时，拒绝的代价是用户重新登录，
 * 放行的代价是被吊销的凭证继续可用。
 */
public class TokenDenylistUnavailableException extends RuntimeException {

    public TokenDenylistUnavailableException(String message, Throwable cause) {
        super(message, cause);
    }
}
