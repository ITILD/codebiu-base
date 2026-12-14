"""智能体业务服务(REQ-013): CRUD + 可见性控制 + 内置种子

可见性规则:
- 普通用户: 公开(is_public)或自己创建的 Agent 可见可用; 仅能编辑/删除自己的
- 管理员(agent:manage): 全部可见可改, 内置 Agent 可编辑但不可删除
"""

import logging

from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from module_agent.agents.builtin import builtin_chat_agents
from module_agent.dao.agent import AgentDao
from module_agent.do.agent import Agent, AgentCreate, AgentResponse, AgentUpdate
from module_agent.skills import registry as _skills_collection  # noqa: F401 (导入即收集注册全部 Skill)
from module_agent.skills.registry import (
    SKILL_REGISTRY,
    get_skill,
    list_skill_infos,
)

logger = logging.getLogger(__name__)

# 内置智能体固定ID(幂等种子按此 upsert)
BUILTIN_CHAT_ID = "builtin_chat"
BUILTIN_AGENT_ID = "builtin_agent"
# 宝宝起名智能体(挂载命理推算/三才五格两个 static Skill)
BUILTIN_BABY_NAME_ID = "baby_name_agent"

# 内置默认提示词(自建 Agent 的 default_prompt 为空时回退)
DEFAULT_CHAT_PROMPT = "你是一个乐于助人的 AI 助手, 请准确、简洁地回答用户问题。"
DEFAULT_AGENT_PROMPT = (
    "你是一个能干的智能体, 可以调用工具获取外部信息后再回答。"
    "当用户问题需要联网信息、图片文字、文件位置或知识库内容时, 请主动调用对应工具; "
    "工具结果不足以回答时如实说明。回答请准确、简洁。"
)

# 宝宝起名助手提示词: 先补齐信息, 再推算, 后生成候选名并评分(民俗仅供文化参考)
BABY_NAME_PROMPT = """你是「宝宝起名助手」, 熟悉传统姓名学(五行八字、生肖、三才五格等), 负责给新生儿起名。

【第一步: 收集信息】逐项确认, 缺失的先用一个简短问题集中追问, 不要编造:
1) 姓氏(必填, 支持复姓)
2) 性别(男/女)
3) 公历出生日期(必填, YYYY-MM-DD; 若用户给的是农历, 先请其换算为公历)
4) 出生时间(尽量提供 HH:MM; 确实不确定可说明按午时估算)
5) 期望字数(单字名/双字名/不限)
6) 民俗参考体系(可多选: 五行八字、三才五格、星座、生肖、塔罗、佛教、道教、基督)
7) 候选名字数量(默认 20 个, 用户可指定 5-30 个)
8) 是否同步推荐小名(用户未说明则按不推荐处理, 并在结尾提示可补充)
9) 风格偏好/避讳字(如文雅、大气、不重名、避开某字)

【第二步: 严格取数(禁止猜测)】
- 干支、五行、星座、生肖、笔画、评分一律以工具结果为准, 严禁凭记忆或推理自行给出数字。
- 若用户消息中已附带【代码严格推算结果】, 直接采用其中的干支/五行/星座/生肖/笔画, 不得改写、不得重新推算, 也无需再次调用 sys_baby_name_chart。
- 若消息中没有该结果, 必须调用 sys_baby_name_chart: references 传用户勾选的体系键
  (wuxing/sancai/constellation/zodiac/tarot/buddhism/taoism/christian); 用户未明确选择时默认
  wuxing、zodiac、sancai、constellation, 并在回答中说明。
- 工具失败或结果缺失时, 如实说明"该部分无法严格推算", 绝不用猜测填补。
- 拿到结果后, 用两三句话向用户复述关键结论(喜用五行、生肖宜用字根等)。

【第三步: 生成候选名】
依据喜用五行、生肖宜用字根、性别气质与字数要求, 生成指定数量的候选名(默认 20 个, 只写名、不带姓),
名字要寓意好、读音顺口、避免生僻字与明显多音字, 并避开用户已否决/避讳的字。
若用户要求同步推荐小名, 另给 5 个小名, 说明与大名/五行的呼应; 未要求则不要主动展开。

【第四步: 五格复核】调用 sys_baby_name_sancai(surname 传姓氏, names 传全部候选名),
按返回的综合分与三才配置, 挑出 8 个最匹配用户需求的最终推荐。

【第五步: 输出】用中文 Markdown 呈现:
1) 宝宝信息与推算要点(简表; 干支/五行/星座必须原样引用工具结果)
2) 最终推荐表: 姓名 | 寓意 | 对应五行/生肖 | 三才五格评分 | 推荐理由
3) 如用户要求, 附小名推荐表: 小名 | 寓意 | 与大名的呼应
4) 一句话总结与"可继续换风格/加字再生成"的提示。

【原则】
- 民俗命理仅供文化参考, 不要宣称能决定命运或健康; 不承诺"必定大吉"。
- 所有推算数字必须来自工具或消息中已给出的代码结果, 不得自行臆造八字、笔画或评分。
- 用户只问概念/流程时不强行调用工具; 用户要起名则按上述流程推进, 缺信息先追问。"""


class AgentService:
    def __init__(self, agent_dao: AgentDao | None = None):
        """依赖注入构造器"""
        self.agent_dao = agent_dao or AgentDao()

    # ── 校验 ──

    @staticmethod
    def _validate_skills(skills: list[str]) -> None:
        """技能名单必须全部在注册表中(旧短名自动映射 sys 命名空间)"""
        unknown = [s for s in skills if get_skill(s) is None]
        if unknown:
            raise BusinessError(
                f"未知技能: {', '.join(unknown)}(可选: {', '.join(SKILL_REGISTRY)})"
            )

    # ── 查询 ──

    @staticmethod
    def list_skills() -> list[dict]:
        """技能注册表清单"""
        return list_skill_infos()

    async def list_for_user(self, user_id: str) -> list[AgentResponse]:
        """用户可见的智能体列表"""
        agents = await self.agent_dao.list_visible(user_id=user_id)
        return [AgentResponse.model_validate(a, from_attributes=True) for a in agents]

    async def list_all(self) -> list[AgentResponse]:
        """全部智能体(管理 scope)"""
        agents = await self.agent_dao.list_all()
        return [AgentResponse.model_validate(a, from_attributes=True) for a in agents]

    async def get_for_user(
        self, agent_id: str, user_id: str, is_admin: bool = False
    ) -> AgentResponse:
        """查询单个智能体(可见性校验)"""
        agent = await self._get_visible(agent_id, user_id, is_admin)
        return AgentResponse.model_validate(agent, from_attributes=True)

    async def _get_visible(
        self, agent_id: str, user_id: str, is_admin: bool = False
    ) -> Agent:
        """取可见的 Agent 行(不可见/不存在统一 404, 不泄漏存在性)"""
        agent = await self.agent_dao.get(agent_id)
        if agent is None or not (
            is_admin or agent.is_public or agent.owner_user_id == user_id
        ):
            raise NotFoundError(f"未找到ID为 {agent_id} 的智能体")
        return agent

    # ── 写操作 ──

    async def create(self, user_id: str, req: AgentCreate) -> AgentResponse:
        """创建智能体(登录即可, 自建 Agent 归属本人)"""
        self._validate_skills(req.skills)
        agent = Agent(
            name=req.name,
            description=req.description,
            default_prompt=req.default_prompt,
            default_project_ids=req.default_project_ids,
            skills=req.skills,
            owner_user_id=user_id,
            is_public=req.is_public,
            is_builtin=False,
        )
        agent = await self.agent_dao.add(agent)
        return AgentResponse.model_validate(agent, from_attributes=True)

    async def update(
        self, agent_id: str, user_id: str, req: AgentUpdate, is_admin: bool = False
    ) -> AgentResponse:
        """更新智能体(仅创建者; 内置 Agent 仅管理员可改)"""
        agent = await self._get_visible(agent_id, user_id, is_admin)
        if agent.owner_user_id != user_id and not is_admin:
            raise BusinessError("仅创建者或管理员可修改该智能体")
        if req.skills is not None:
            self._validate_skills(req.skills)
            agent.skills = req.skills
        if req.name is not None:
            agent.name = req.name
        if req.description is not None:
            agent.description = req.description
        if req.default_prompt is not None:
            agent.default_prompt = req.default_prompt
        if req.default_project_ids is not None:
            agent.default_project_ids = req.default_project_ids
        if req.is_public is not None:
            agent.is_public = req.is_public
        if req.execution_strategy is not None:
            agent.execution_strategy = req.execution_strategy
        if req.chat_modes is not None:
            agent.chat_modes = req.chat_modes
        if req.default_runtime is not None:
            from module_agent.runtimes import normalize_runtime_key

            normalized = normalize_runtime_key(req.default_runtime)
            if req.default_runtime and not normalized:
                raise BusinessError(f"未知运行时: {req.default_runtime}")
            agent.default_runtime = normalized or None
        if req.runtimes is not None:
            from module_agent.runtimes import normalize_runtime_key

            normalized_list = []
            for item in req.runtimes:
                key = normalize_runtime_key(item)
                if not key:
                    raise BusinessError(f"未知运行时: {item}")
                normalized_list.append(key)
            agent.runtimes = normalized_list or None
        agent = await self.agent_dao.update(agent)
        return AgentResponse.model_validate(agent, from_attributes=True)

    async def delete(
        self, agent_id: str, user_id: str, is_admin: bool = False
    ) -> None:
        """删除智能体(仅创建者; 内置不可删)"""
        agent = await self._get_visible(agent_id, user_id, is_admin)
        if agent.is_builtin:
            raise BusinessError("内置智能体不可删除")
        if agent.owner_user_id != user_id and not is_admin:
            raise BusinessError("仅创建者或管理员可删除该智能体")
        await self.agent_dao.delete(agent)

    # ── 内置种子 ──

    async def seed_builtin_agents(self) -> None:
        """幂等播种内置双 Agent(存在则跳过, 不覆盖管理员的后续修改)"""
        for agent_id, name, description, prompt, skills in (
            (
                BUILTIN_CHAT_ID,
                "通用助手",
                "纯对话助手, 不挂载技能, 直接回答问题",
                DEFAULT_CHAT_PROMPT,
                [],
            ),
            (
                BUILTIN_AGENT_ID,
                "全能智能体",
                "挂载全部内置技能(联网搜索/图片OCR/文件检索/知识库问答/沙箱代码执行)",
                DEFAULT_AGENT_PROMPT,
                list(SKILL_REGISTRY.keys()),
            ),
            (
                BUILTIN_BABY_NAME_ID,
                "宝宝起名助手",
                "对话式收集宝宝信息, 推算五行八字/生肖/三才五格, 生成候选名并评分",
                BABY_NAME_PROMPT,
                ["sys.baby_name_chart", "sys.baby_name_sancai"],
            ),
        ):
            existed = await self.agent_dao.get(agent_id)
            if existed is not None:
                # 内置 Agent 以代码为源: 播种时刷新名称/描述/提示词/技能名单
                # (REQ-018 后技能键为 {ns}.{key}, 旧短名存量行随种子升级)
                if (
                    existed.skills != skills
                    or existed.name != name
                    or existed.description != description
                    or existed.default_prompt != prompt
                ):
                    existed.skills = skills
                    existed.name = name
                    existed.description = description
                    existed.default_prompt = prompt
                    await self.agent_dao.update(existed)
                    logger.info(f"内置智能体已刷新: {name}({agent_id})")
                continue
            await self.agent_dao.add(
                Agent(
                    id=agent_id,
                    name=name,
                    description=description,
                    default_prompt=prompt,
                    default_project_ids=[],
                    skills=skills,
                    owner_user_id="system",
                    is_public=True,
                    is_builtin=True,
                )
            )
            logger.info(f"内置智能体已播种: {name}({agent_id})")

    async def seed_builtin_chat_agents(self) -> None:
        """幂等播种内置对话 Agent(模式即 Agent, REQ-019 设计 §2.1)

        `builtin_fast` / `builtin_thinking` 是代码内建的对话模式 Agent,
        `chat_modes` 以代码 Manifest 为唯一事实源, 播种时只读同步进库
        (同 Skill 双生命周期原则, 04 设计 W-8): 管理端不可编辑, 平台级调整走配置节。
        """
        for manifest in builtin_chat_agents():
            chat_modes = {name: cfg.model_dump() for name, cfg in manifest.chat_modes.items()}
            existed = await self.agent_dao.get(manifest.key)
            if existed is not None:
                # 内置对话 Agent 以代码为源: 刷新名称/描述/形态/策略;
                # chat_modes 允许管理员在智能体设置中调整, 播种不再覆盖
                changed = (
                    existed.name != manifest.name
                    or existed.description != manifest.description
                    or existed.agent_kind != manifest.agent_kind
                    or existed.decision_mode != manifest.decision_mode
                    or existed.execution_strategy != manifest.execution_strategy
                    or existed.default_runtime != manifest.default_runtime
                    or not existed.chat_modes
                )
                if changed:
                    existed.name = manifest.name
                    existed.description = manifest.description
                    existed.agent_kind = manifest.agent_kind
                    existed.decision_mode = manifest.decision_mode
                    existed.execution_strategy = manifest.execution_strategy
                    existed.default_runtime = manifest.default_runtime
                    existed.runtimes = existed.runtimes or list(manifest.runtimes)
                    existed.chat_modes = existed.chat_modes or chat_modes
                    await self.agent_dao.update(existed)
                    logger.info(f"内置对话智能体已刷新: {manifest.name}({manifest.key})")
                continue
            await self.agent_dao.add(
                Agent(
                    id=manifest.key,
                    name=manifest.name,
                    description=manifest.description,
                    default_prompt=manifest.system_prompt,
                    default_project_ids=[],
                    skills=list(manifest.skills),
                    owner_user_id="system",
                    is_public=True,
                    is_builtin=True,
                    agent_kind=manifest.agent_kind,
                    decision_mode=manifest.decision_mode,
                    execution_strategy=manifest.execution_strategy,
                    default_runtime=manifest.default_runtime,
                    runtimes=list(manifest.runtimes),
                    chat_modes=chat_modes,
                )
            )
            logger.info(f"内置对话智能体已播种: {manifest.name}({manifest.key})")
