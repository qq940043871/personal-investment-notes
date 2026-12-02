/*
 * 匠联到家 · 云服务公开配置
 * 来源：workbuddy_cloud_service 激活成功后返回的 publicConfig
 * 仅含可安全下发到前端的公开值；resourceId 仅用于识别，不含任何权限。
 * 服务端强制校验 Origin，publishableKey 本身不携带权限。
 */
window.CLOUD_CONFIG = {
  resourceId: "wbcs_bFN96pWE86dw8ioG0Zx6HB",
  endpoint: "https://jldj-service-site.app.workbuddy.host",
  oauthRelayBaseUrl: "https://www.workbuddy.cn/v2/as/genie-baas/oauth",
  publishableKey: "wbpk_wQzksTRJBS8LNyACBo2DrE_XNeQZCA7J5z17RcSEy5B2KcEzRs5jVC2"
};
