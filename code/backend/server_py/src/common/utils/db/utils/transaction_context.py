"""事务上下文与 @DaoRel 执行器。

设计目标（保留现有 @DaoRel 写法，同时把事务边界提升到 service 用例层）：

1. 显式传入 session  -> 复用该会话；若当前任务还没有事务上下文，则把它绑定为
                        本任务的上下文，方法内部未传 session 的 DAO 调用也会加入
                        同一会话（避免各自开事务造成锁等待 / 部分提交）
2. 当前任务已存在事务 -> 自动复用（嵌套 service / DAO 调用不再各自开事务）
3. 都没有             -> 新建 session + 事务，并在本任务内设置上下文

@DaoRel 装饰的方法如果带 ``session`` 参数，会自动注入会话；如果不带
（典型是 service 方法），只设置上下文，内部 DAO 调用会通过 ContextVar 自动复用。
read_only（SET TRANSACTION READ ONLY）只在最外层事务生效，嵌套调用跟随外层。

任务边界：
- 事务上下文只在创建它的 asyncio 任务内有效。asyncio.create_task / gather 会复制
  ContextVar 快照，子任务拿到的会话在父任务结束后必然失效，因此子任务一律视为
  "无事务"并开启独立事务（记录一次 WARNING）。有意的后台任务请显式声明：
  ``asyncio.create_task(coro, context=detached_context())``。
- 显式传入其他任务开启的 session 直接报错（AsyncSession 非并发安全）。
- after_commit / after_rollback 回调只在外层事务真正提交/回滚后、且上下文已清除
  时执行；回调内再访问数据库会开启独立事务，适合做缓存失效、向量索引补偿等
  "事务外副作用"。由调用方管理的显式 session 没有提交边界，不能注册回调
  （in_transaction() 此时为 False，副作用应直接执行或放到外层 transaction()）。
"""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache, partial, wraps
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# session.info 中标记"会话由哪个任务开启"，仅本模块开启/绑定的会话才有
_OWNER_KEY = "codebiu_tx_owner"


@dataclass(slots=True)
class _TxState:
    """一个任务内的事务上下文（单一 ContextVar 持有，避免多处状态不一致）"""

    session: AsyncSession
    owner: asyncio.Task | None
    # None 表示当前边界不负责提交(调用方管理的显式 session)，不可注册回调
    after_commit: list[Callable[[], Any]] | None
    after_rollback: list[Callable[[], Any]] | None
    foreign_warned: bool = False  # 子任务继承快照上下文只告警一次


_STATE: contextvars.ContextVar[_TxState | None] = contextvars.ContextVar(
    "db_tx_state", default=None
)

# 测试/嵌入式场景可注入自定义 session_factory 提供者
_factory_provider: Callable[[], Any] | None = None


def set_session_factory_provider(provider: Callable[[], Any] | None) -> None:
    """覆盖默认的 session_factory 来源（仅测试或特殊装配场景使用）。"""
    global _factory_provider
    _factory_provider = provider


def get_session_factory() -> Any:
    """获取当前关系库的 async_sessionmaker（调用时解析，连接重建后自动生效）。"""
    if _factory_provider is not None:
        return _factory_provider()
    # 延迟导入，避免 common.config.db 与 utils 之间循环依赖
    from common.runtime import runtime

    manager = runtime.db_manager
    if manager is None or getattr(manager, "db_rel", None) is None:
        raise RuntimeError(
            "关系库未初始化: 请先 await init_runtime()（lifespan/worker/脚本装配点）"
        )
    factory = getattr(manager.db_rel, "session_factory", None)
    if factory is None:
        raise RuntimeError("关系库 session_factory 未就绪")
    return factory


def _active_state() -> _TxState | None:
    """当前任务可用的事务状态；子任务继承的快照上下文视为无事务。"""
    state = _STATE.get()
    if state is None:
        return None
    if state.owner is not None and state.owner is not asyncio.current_task():
        if not state.foreign_warned:
            state.foreign_warned = True
            logger.warning(
                "子任务继承了父任务的事务上下文(已忽略, 将开启独立事务); "
                "有意的后台任务请用 asyncio.create_task(coro, context=detached_context()): %r",
                asyncio.current_task(),
            )
        return None
    return state


def detached_context() -> contextvars.Context:
    """返回已剔除事务上下文的 Context 副本。

    用法: ``asyncio.create_task(coro, context=detached_context())``
    用于有意脱离父事务的后台任务(后台连通性检查、异步落库等)。
    """
    ctx = contextvars.copy_context()
    ctx.run(_STATE.set, None)
    return ctx


def current_session() -> AsyncSession | None:
    """返回当前任务绑定的事务会话（没有则为 None）。"""
    state = _active_state()
    return state.session if state is not None else None


def in_transaction() -> bool:
    """当前任务是否处于可注册 after_commit/after_rollback 的事务边界内。"""
    state = _active_state()
    return state is not None and state.after_commit is not None


def after_commit(callback: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """注册事务提交后回调（仅最外层事务结束后执行一次）。"""
    state = _active_state()
    if state is None or state.after_commit is None:
        raise RuntimeError(
            "after_commit() 只能在 @DaoRel / transaction() 事务内调用"
            "（调用方管理的显式 session 没有提交边界）"
        )
    state.after_commit.append(partial(callback, *args, **kwargs))


def after_rollback(callback: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """注册事务回滚后回调（仅最外层事务回滚时执行）。"""
    state = _active_state()
    if state is None or state.after_rollback is None:
        raise RuntimeError(
            "after_rollback() 只能在 @DaoRel / transaction() 事务内调用"
            "（调用方管理的显式 session 没有提交边界）"
        )
    state.after_rollback.append(partial(callback, *args, **kwargs))


@lru_cache(maxsize=None)
def _signature(func: Callable[..., Any]) -> inspect.Signature | None:
    try:
        return inspect.signature(func)
    except (TypeError, ValueError):
        return None


def _extract_explicit_session(
    func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> AsyncSession | None:
    """提取调用方显式传入的 session；显式 None 视为未传并移除。"""
    if "session" in kwargs:
        value = kwargs["session"]
        if value is not None:
            if any(isinstance(arg, AsyncSession) for arg in args):
                raise TypeError(
                    f"{func.__module__}.{func.__qualname__}: session 不能同时按位置和关键字传入"
                )
            return value
        # 显式 session=None 会与自动注入重复，导致 TypeError
        kwargs.pop("session", None)

    for arg in reversed(args):
        if isinstance(arg, AsyncSession):
            return arg
    return None


def _assert_session_owner(session: AsyncSession, func: Callable[..., Any]) -> None:
    """显式传入的会话若由其他任务开启则拒绝复用（AsyncSession 非并发安全）"""
    info = getattr(session, "info", None)
    owner = info.get(_OWNER_KEY) if isinstance(info, dict) else None
    if owner is not None and owner is not asyncio.current_task():
        raise RuntimeError(
            f"{func.__qualname__}: session 由其他 asyncio 任务开启, 禁止跨任务复用; "
            "子任务请重新开启事务(@DaoRel / transaction())"
        )


async def _invoke(
    func: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    session: AsyncSession,
    inject: bool,
) -> Any:
    """调用被装饰函数；inject 时仅在调用方未提供 session（含按位置传入 None）时注入。"""
    sig = _signature(func) if inject else None
    if sig is None or "session" not in sig.parameters:
        return await func(*args, **kwargs)
    try:
        bound = sig.bind_partial(*args, **kwargs)
    except TypeError:  # 参数不匹配: 交给原调用抛出真实错误
        return await func(*args, **kwargs)
    if bound.arguments.get("session") is None:  # 未提供或显式 None
        bound.arguments["session"] = session
    return await func(*bound.args, **bound.kwargs)


async def _run_hooks(hooks: list[Callable[[], Any]]) -> None:
    """执行事务外副作用；失败只记录日志，不影响已提交/已回滚的业务结果。"""
    for hook in hooks:
        try:
            result = hook()
            if inspect.isawaitable(result):
                await result
        except Exception:
            logger.exception("事务回调执行失败: %r", hook)


def _bind(session: AsyncSession, *, own_hooks: bool) -> tuple[_TxState, contextvars.Token]:
    """把 session 绑定为当前任务的事务上下文，返回 (状态, Token)"""
    task = asyncio.current_task()
    state = _TxState(
        session=session,
        owner=task,
        after_commit=[] if own_hooks else None,
        after_rollback=[] if own_hooks else None,
    )
    info = getattr(session, "info", None)
    if isinstance(info, dict):
        info[_OWNER_KEY] = task
    return state, _STATE.set(state)


async def _finish(token: contextvars.Token, hooks: list[Callable[[], Any]] | None) -> None:
    """先清除上下文再执行回调：回调内访问数据库会开启独立事务，而不是写入已结束的会话。"""
    _STATE.reset(token)
    await _run_hooks(hooks or [])


async def _apply_transaction_options(
    session: AsyncSession, *, read_only: bool
) -> None:
    if not read_only:
        return
    # PostgreSQL 只读事务；其他方言忽略（项目当前基线为 PostgreSQL）
    try:
        await session.execute(text("SET TRANSACTION READ ONLY"))
    except Exception:
        logger.debug("当前数据库不支持 SET TRANSACTION READ ONLY，已忽略", exc_info=True)


def _log_rollback(label: str, exc: BaseException) -> None:
    # 堆栈由各入口的异常处理器记录，这里只留一行便于检索
    logger.warning("事务回滚: %s (%s: %s)", label, type(exc).__name__, exc)


async def execute_with_transaction(
    factory: Callable[[], Any],
    func: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    read_only: bool = False,
) -> Any:
    """@DaoRel / @ServiceRel 的运行时执行器。"""
    explicit = _extract_explicit_session(func, args, kwargs)
    if explicit is not None:
        # 外部会话：事务生命周期由调用方负责，不提交、不回滚、不执行 hooks
        _assert_session_owner(explicit, func)
        if _active_state() is not None:
            return await _invoke(func, args, kwargs, explicit, inject=False)
        # 当前任务无上下文：绑定显式会话，使内部未传 session 的 DAO 调用加入同一会话
        _, token = _bind(explicit, own_hooks=False)
        try:
            return await _invoke(func, args, kwargs, explicit, inject=False)
        finally:
            _STATE.reset(token)

    active = _active_state()
    if active is not None:
        return await _invoke(func, args, kwargs, active.session, inject=True)

    async with factory() as session:
        state, token = _bind(session, own_hooks=True)
        try:
            async with session.begin():
                await _apply_transaction_options(session, read_only=read_only)
                result = await _invoke(func, args, kwargs, session, inject=True)
        except BaseException as exc:
            _log_rollback(func.__qualname__, exc)
            await _finish(token, state.after_rollback)
            raise
        await _finish(token, state.after_commit)
        return result


@asynccontextmanager
async def transaction(*, read_only: bool = False):
    """手动事务边界。

    ``async with transaction() as session:`` 内部的 @DaoRel 调用会自动复用该会话。
    嵌套调用会加入外层事务，不做 savepoint；read_only 仅在最外层生效。
    """
    active = _active_state()
    if active is not None:
        yield active.session
        return

    async with get_session_factory()() as session:
        state, token = _bind(session, own_hooks=True)
        try:
            async with session.begin():
                await _apply_transaction_options(session, read_only=read_only)
                yield session
        except BaseException as exc:
            _log_rollback("transaction()", exc)
            await _finish(token, state.after_rollback)
            raise
        await _finish(token, state.after_commit)


class TransactionalDecorator:
    """事务装饰器（同时支持 ``@X`` 与 ``@X(read_only=True)``）。

    - 与 @DaoRel 可混用；两者都通过 ContextVar 复用已开启的事务。
    - 适合跨多个 DAO 的写操作，或需要一致性快照的 list + count。
    - 不要在事务内做 LLM / HTTP / 对象存储 / 向量库等外部 IO。
    - session_factory 在调用时解析（经 get_session_factory），连接重建后自动生效。
    """

    def __call__(
        self, func: Callable[..., Any] | None = None, *, read_only: bool = False
    ):
        if func is None:
            return lambda real_func: self._decorate(real_func, read_only=read_only)
        return self._decorate(func, read_only=read_only)

    @staticmethod
    def _decorate(func: Callable[..., Any], *, read_only: bool):
        if not inspect.iscoroutinefunction(func):
            raise TypeError(f"事务装饰器只支持 async 函数: {func.__qualname__}")

        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any):
            return await execute_with_transaction(
                get_session_factory(), func, args, kwargs, read_only=read_only
            )

        return wrapper


# service 用例事务装饰器（与 DaoRel 同一机制，命名上强调"用例边界"）
ServiceRel = TransactionalDecorator()
