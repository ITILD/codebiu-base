"""动态配置组 schema(单一事实来源: 组元数据/字段类型/脱敏声明/表单描述全在此声明)

约定:
- _group 必须与 config.dev.yaml 对应顶层节同名(首启种子按名取节)
- 字段默认值 = 现 yaml 值; 首启种子 = yaml 节覆盖默认值, 此后 DB 为准
- 密钥类字段进 _secret_fields(回读打码/更新时缺省保持); 嵌套子组字段写 "tavily.api_key" 形式
- _restart_required=True 的组为连接级配置(改后重启生效), 页面顶部会标注
"""
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SettingsGroup(BaseModel):
    """配置组基类(顶层组与嵌套子组共用; extra=forbid 拒绝未知字段)"""

    model_config = ConfigDict(extra="forbid")

    _group: ClassVar[str] = ""
    _name: ClassVar[str] = ""
    _description: ClassVar[str] = ""
    _restart_required: ClassVar[bool] = False
    _secret_fields: ClassVar[frozenset[str]] = frozenset()  # 顶层字段; 嵌套组字段写 "tavily.api_key" 形式


# ############################# 令牌认证 #############################
class TokenSettings(SettingsGroup):
    _group = "token"
    _name = "令牌认证"
    _description = "JWT 签名与有效期; 修改签名密钥会使所有已登录用户令牌失效(需重新登录)"

    secret_key: str = Field("test123456789123456789123456789123456789", title="签名密钥", description="JWT 签名密钥(≥32位随机字符串)")
    algorithm: str = Field("HS256", title="签名算法")
    expire_minutes: int = Field(30, title="访问令牌有效期(分钟)", ge=1)
    refresh_expire_days: int = Field(20, title="刷新令牌有效期(天)", ge=1)

    _secret_fields = frozenset({"secret_key"})


# ############################# 邮箱服务 #############################
class EmailSettings(SettingsGroup):
    _group = "email"
    _name = "邮箱服务"
    _description = "SMTP 发件配置; 用于注册验证码等邮件发送"

    smtp_server: str = Field("smtp.qq.com", title="SMTP 服务器")
    smtp_port: int = Field(465, title="SMTP 端口", ge=1, le=65535)
    sender_email: str = Field("", title="发件邮箱")
    sender_password: str = Field("", title="SMTP 授权码", description="邮箱服务商提供的授权码(非登录密码); 为空视为未配置")
    sender_name: str = Field("", title="发件人名称", description="可留空")
    use_for_register: bool = Field(False, title="注册需邮箱验证", description="开启后注册需先获取邮件验证码")

    _secret_fields = frozenset({"sender_password"})


# ############################# 短信服务 #############################
class SmsSettings(SettingsGroup):
    _group = "sms"
    _name = "短信服务"
    _description = "阿里云短信发件配置; 用于手机验证码等短信发送"

    access_key_id: str = Field("", title="AccessKey ID", description="阿里云 RAM 访问密钥 ID")
    access_key_secret: str = Field("", title="AccessKey Secret", description="阿里云访问密钥 Secret; 为空视为未配置")
    sign_name: str = Field("", title="短信签名", description="已在阿里云备案通过的签名名称")
    template_code: str = Field("", title="验证码模板 CODE", description="模板需含 ${code} 变量, 如 SMS_123456789")
    notify_template_code: str = Field(
        "",
        title="通知模板 CODE",
        description="通知中心短信模板(REQ-011, 模板需含 ${title} 变量); 为空时通知短信自动降级站内",
    )
    use_for_register: bool = Field(
        False, title="注册需短信验证", description="开启后注册需先获取手机验证码(与邮箱验证可同时开启)"
    )

    _secret_fields = frozenset({"access_key_secret"})


# ############################# 文件存储 #############################
class FileSystemSettings(SettingsGroup):
    _group = "file_system"
    _name = "文件存储"
    _description = "S3 兼容对象存储(rustfs/MinIO 等)连接配置; 上传限额即时生效, 连接信息变更需重启"

    max_size: float = Field(10, title="上传大小限制(MB)", gt=0)
    allowed_extensions: list[str] = Field(
        default_factory=lambda: [
            "application/zip",
            "application/pdf",
            "image/*",
            "application/msword",
            "application/vnd.ms-word.document.macroEnabled.12",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.ms-powerpoint",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "text/plain",
            "text/markdown",
            "text/csv",
            "application/json",
            "application/octet-stream",
        ],
        title="允许的 MIME 类型",
    )
    endpoint_url: str = Field(
        "", title="S3 Endpoint", description="S3 兼容存储地址(rustfs/MinIO 等), 如 http://127.0.0.1:9000"
    )
    access_key: str = Field("", title="Access Key")
    secret_key: str = Field("", title="Secret Key")
    bucket: str = Field(
        "", title="存储桶",
        description="S3 存储桶名(动态配置; 服务启动时桶不存在会自动创建)",
    )
    region: str = Field("us-east-1", title="Region")
    secure: bool = Field(False, title="启用 HTTPS")

    _secret_fields = frozenset({"access_key", "secret_key"})
    _restart_required = True


# ############################# 数据库(缓存/向量/图) #############################
class DBCacheSettings(SettingsGroup):
    _group = "db_cache"
    _name = "缓存数据库"
    _description = "Redis 连接; 变更需重启生效"

    db: int = Field(0, title="逻辑库编号", ge=0)
    host: str = Field("127.0.0.1", title="主机")
    port: int = Field(6379, title="端口", ge=1, le=65535)
    password: str = Field("", title="密码")

    _secret_fields = frozenset({"password"})
    _restart_required = True


class DBVectorSettings(SettingsGroup):
    _group = "db_vector"
    _name = "向量数据库"
    _description = "Milvus 连接; 变更需重启生效, 更换实例后需重建向量索引"

    database: str = Field("default", title="数据库", description="milvus 库名(默认 default)")
    uri: str | None = Field(None, title="URI", description="milvus 完整地址(如 http://ip:20005), 配置后忽略 host/port")
    host: str | None = Field(None, title="主机", description="milvus 地址")
    port: int | None = Field(None, title="端口", description="milvus 端口")
    user: str | None = Field(None, title="用户名", description="milvus 用户名")
    password: str | None = Field(None, title="密码", description="milvus 密码")

    _secret_fields = frozenset({"password"})  # 密码打码展示
    _restart_required = True


# ############################# 任务队列 #############################
class TasksSettings(SettingsGroup):
    _group = "tasks"
    _name = "任务队列"
    _description = "任务统一经 Celery broker 派发至 app_task.py worker 执行; broker 地址变更需重启 worker 与 API"

    broker_url: str = Field("memory://", title="Broker 地址", description="celery 的 Redis broker(与缓存库同实例分库)")
    result_backend: str = Field("cache+memory://", title="结果后端", description="celery 的结果回写地址")
    scheduler_enabled: bool = Field(
        True,
        title="周期调度开关",
        description="定时任务总开关: 控制 beat tick 是否派发(beat 进程需重启读取)",
    )

    _secret_fields = frozenset({"broker_url", "result_backend"})  # URL 内嵌密码, 一并打码


# ############################# 默认管理员 #############################
class AdminSettings(SettingsGroup):
    _group = "admin"
    _name = "默认管理员"
    _description = "启动引导账户(绑定全局 admin 角色); reset_password 开启时每次启动将密码重置为配置值(忘记密码自救)"

    username: str = Field("admin", title="用户名")
    password: str = Field("admin123", title="密码", description="引导创建/重置用; 日常改密请走用户管理")
    nickname: str = Field("系统管理员", title="昵称")
    email: str = Field("admin@codebiu.local", title="邮箱")
    reset_password: bool = Field(False, title="启动时重置密码")

    _secret_fields = frozenset({"password"})


# ############################# 网页搜索 #############################
class TavilySettings(SettingsGroup):
    """Tavily 引擎子配置(嵌套组, 密钥路径在顶层组 _secret_fields 声明为 tavily.api_key)"""

    api_key: str = Field("", title="API Key", description="https://app.tavily.com 免费注册获取; 为空则该引擎不可用")
    search_depth: Literal["basic", "advanced"] = Field(
        "basic", title="搜索深度", description="basic(快速) / advanced(更全但更慢、消耗额度更多)"
    )
    include_answer: bool = Field(False, title="返回 AI 摘要答案")


class FirecrawlSettings(SettingsGroup):
    """Firecrawl 引擎子配置"""

    api_key: str = Field("", title="API Key", description="https://www.firecrawl.dev 免费注册获取; 为空则该引擎不可用")
    api_base: str = Field("https://api.firecrawl.dev", title="API 地址", description="可替换为自部署实例地址")


class AnySearchSettings(SettingsGroup):
    """AnySearch 引擎子配置(免 Key 可用免费额度, 配置 Key 享更高额度)"""

    api_key: str = Field(
        "", title="API Key", description="为空直接使用免费额度; 申请 Key 后填写可获更高额度/更优配额"
    )
    api_base: str = Field("https://api.anysearch.com", title="API 地址", description="可替换为自部署实例地址")
    default_tag: str = Field(
        "", title="默认 tag", description="搜索场景标签(如 code.doc), 由 API 按标签路由检索策略; 为空不传"
    )


class WebSearchSettings(SettingsGroup):
    _group = "websearch"
    _name = "网页搜索"
    _description = (
        "module_websearch 全局参数(anysearch/duckduckgo 直连无需密钥); "
        "RAG 联网检索默认开关与结果数也在此组"
    )

    default_engine: Literal["anysearch", "duckduckgo", "tavily", "firecrawl"] = Field("anysearch", title="默认搜索引擎")
    timeout: float = Field(15, title="请求超时(秒)", gt=0)
    max_results: int = Field(10, title="默认返回条数上限", ge=1, le=30)
    proxy: str | None = Field(None, title="出网代理", description="为空直连; 如 http://127.0.0.1:7890")
    rag_enable: bool = Field(False, title="RAG 联网检索", description="知识库问答默认开启网络搜索(会话内开关可按次覆盖)")
    web_results_limit: int = Field(8, title="RAG 联网结果数上限", ge=1, le=30, description="RAG 联网检索最多并入精排的网络结果条数")

    tavily: TavilySettings = Field(default_factory=TavilySettings, title="Tavily 配置")
    firecrawl: FirecrawlSettings = Field(default_factory=FirecrawlSettings, title="Firecrawl 配置")
    anysearch: AnySearchSettings = Field(default_factory=AnySearchSettings, title="AnySearch 配置")

    _secret_fields = frozenset({"tavily.api_key", "firecrawl.api_key", "anysearch.api_key"})


# ############################# 脚本沙箱 #############################
class E2BSandboxSettings(SettingsGroup):
    """E2B 云沙箱子配置(隔离 microVM; 密钥路径在顶层组声明为 e2b.api_key)"""

    api_key: str = Field("", title="API Key", description="https://e2b.dev 注册获取; 为空则该后端不可用")
    domain: str = Field("", title="Domain", description="自托管/区域接入点域名; 为空使用官方云")
    template: str = Field(
        "code-interpreter-v1", title="沙箱模板",
        description="官方 code-interpreter-v1(python 常用库 + node/npm + zip); 旧名 code-interpreter 已下线(404)",
    )
    timeout_s: int = Field(
        120, ge=10, le=900, title="远端等待上限(秒)", description="含创建/上传/执行的单次总等待, 超时销毁沙箱"
    )


class SandboxSettings(SettingsGroup):
    _group = "sandbox"
    _name = "脚本沙箱"
    _description = (
        "Agent 思维运行时(sys.code_exec)与脚本类 Skill 的代码执行后端: E2B 云沙箱(隔离 microVM) → "
        "本地临时目录(零依赖兜底); 远端不可用或不支持当前脚本时显式回退本地, 变更即时生效"
    )

    backend: Literal["e2b", "local"] = Field(
        "e2b", title="沙箱后端",
        description="e2b=E2B 云沙箱(需 API Key, 强隔离) / local=本地一次性临时目录子进程(零依赖兜底)",
    )
    fallback_to_local: bool = Field(
        True, title="不可用时回退本地",
        description="所选后端不可用或不支持该脚本语言/伴随文件时回退 local 执行(结果与状态接口标注 fallback)",
    )
    timeout_s: int = Field(60, ge=1, le=600, title="执行硬超时(秒)")
    max_output_kb: int = Field(1024, ge=16, le=8192, title="输出上限(KB)", description="stdout+stderr 合计上限")
    max_concurrency: int = Field(
        2, ge=1, le=16, title="本地并发上限",
        description="同时在跑的本地沙箱进程数上限, 防止批量脚本拖垮异步服务",
    )
    session_ttl_s: int = Field(
        1800, ge=60, le=28800, title="会话闲置回收(秒)",
        description="会话式工作区(同一对话多步脚本)闲置超过该时长自动关闭",
    )
    max_sessions: int = Field(
        8, ge=1, le=64, title="会话数上限", description="超限时按最久未用淘汰(先关工作区再建新会话)"
    )
    max_workspace_mb: int = Field(
        64, ge=1, le=1024, title="工作区容量上限(MB)", description="单会话工作区文件总量建议上限(超限告警)"
    )
    e2b: E2BSandboxSettings = Field(default_factory=E2BSandboxSettings, title="E2B 配置")

    _secret_fields = frozenset({"e2b.api_key"})

    @field_validator("backend", mode="before")
    @classmethod
    def _legacy_backend(cls, value):
        """历史值兼容: 早期草稿的 langgraph(Pyodide) 后端已下线, 落库旧值按本地兜底执行"""
        return "local" if value == "langgraph" else value


class LoginSecuritySettings(SettingsGroup):
    _group = "login_security"
    _name = "登录安全"

    _description = (
        "REQ-014 登录安全加固: 登录失败锁定/密码强度策略/登录二次验证; "
        "通用配置页修改后即时生效"
    )

    lock_enabled: bool = Field(
        True, title="启用登录失败锁定", description="连续失败达到阈值后锁定账户, 到期自动恢复"
    )
    max_failed_attempts: int = Field(
        5, title="最大失败次数", ge=1, le=100, description="连续失败达到该次数即触发锁定"
    )
    lock_minutes: int = Field(
        15, title="锁定时长(分钟)", ge=1, le=1440, description="锁定期内即使密码正确也拒绝登录"
    )
    password_policy_enabled: bool = Field(
        False, title="启用密码强度策略", description="注册与修改密码时校验最小长度与字符类别"
    )
    password_min_length: int = Field(8, title="密码最小长度", ge=6, le=64)
    password_require_classes: int = Field(
        2, title="最少字符类别数", ge=1, le=4, description="小写/大写/数字/特殊字符至少包含的类别数"
    )
    mfa_enabled: bool = Field(
        False, title="启用登录二次验证", description="登录需额外提交邮箱验证码(用户须已配置邮箱)"
    )


class AuditSettings(SettingsGroup):
    _group = "audit"
    _name = "操作审计"

    _description = "REQ-009 操作审计: 写操作与登录登出落库; 保留期到时启动清理(周期清理由定时任务接入)"

    enabled: bool = Field(True, title="启用审计", description="关闭后写操作不再落库(历史记录保留)")
    retention_days: int = Field(180, title="保留天数", ge=1, description="超过保留期的审计记录在启动时清理")


# ############################# 文档解析 #############################
class ParserSettings(SettingsGroup):
    _group = "parser"
    _name = "文档解析"

    _description = (
        "RAG 文档解析引擎路由顺序; 具体 OCR 厂商/密钥请在「模型配置」中添加多条 "
        "OCR 记录(按用户绑定 → 默认公共 → 其余生效配置形成降级链)"
    )

    primary_engine: Literal["auto", "mineru", "paddleocr", "office-local"] = Field(
        "auto",
        title="主引擎",
        description="auto 按内置优先级(MinerU > 在线 OCR > 本地 Office); 指定 paddleocr 可优先使用「模型配置」中的 OCR 解析器",
    )
    fallback_engines: list[Literal["mineru", "paddleocr", "office-local"]] = Field(
        default_factory=list,
        title="备用引擎顺序",
        description="主引擎失败时依次尝试; 可多选, 顺序即降级顺序",
    )


# 注册表(UI 展示顺序即此顺序)
GROUPS: list[type[SettingsGroup]] = [
    TokenSettings,
    EmailSettings,
    SmsSettings,
    FileSystemSettings,
    DBCacheSettings,
    DBVectorSettings,
    TasksSettings,
    WebSearchSettings,
    ParserSettings,
    SandboxSettings,
    LoginSecuritySettings,
    AuditSettings,
    AdminSettings,
]
