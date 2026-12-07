import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../types/chat_message.dart';
import '../types/conversation.dart';
import '../widgets/baby_name_form.dart';
import '../widgets/message_bubble.dart';
import '../../../common/constants.dart';
import '../../../common/settings.dart';
import '../../authorization/providers/auth_provider.dart';
import '../providers/chat_provider.dart';
import '../../agent/pages/agent_page.dart';
import '../../rag/pages/knowledge_page.dart';
import '../../life/pages/life_home_page.dart';
import '../../update/update_provider.dart';
import '../../update/update_sheet.dart';
import 'model_picker_page.dart';
import '../../authorization/pages/profile_page.dart';
import '../../main/pages/settings_page.dart';

/// AI 助手对话主页（应用唯一主界面）
///
/// 结构：左侧抽屉（服务端会话历史 + 功能入口）；右上角智能体切换 + 头像菜单；
/// 新建对话时中间展示功能入口卡片（起名助手锁定时展示信息收集向导）。
/// [agentId]：从智能体编排「去对话」进入时锁定自定义智能体。
class ChatPage extends StatefulWidget {
  const ChatPage({super.key, this.agentId});

  final String? agentId;

  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  bool _nearBottom = true;
  bool _babyFormClosed = false;
  int _lastCount = 0;
  int _lastLength = 0;
  String? _lastActiveId;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      final pos = _scroll.position;
      _nearBottom =
          !pos.hasContentDimensions || pos.pixels >= pos.maxScrollExtent - 120;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final chat = context.read<ChatProvider>();
      chat.init();
      if (widget.agentId != null) chat.newConversation(agentId: widget.agentId);
      _silentCheckUpdate();
    });
  }

  /// 启动后静默检查应用更新(失败不打扰; 有新版本弹底部更新面板)
  Future<void> _silentCheckUpdate() async {
    final provider = context.read<UpdateProvider>();
    final hasUpdate = await provider.check(silent: true);
    if (!hasUpdate || !mounted || provider.prompted) return;
    provider.markPrompted();
    await showAppUpdateSheet(context);
  }

  void _autoScroll(ChatProvider chat) {
    final last = chat.messages.isEmpty ? null : chat.messages.last;
    final length = (last?.content.length ?? 0) + (last?.blocks.length ?? 0);
    final count = chat.messages.length;
    final switched = chat.active.id != _lastActiveId;
    if (!switched && count == _lastCount && length == _lastLength) return;
    _lastCount = count;
    _lastLength = length;
    _lastActiveId ??= chat.active.id;
    if (switched || _nearBottom || last?.role == ChatRole.user) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted || !_scroll.hasClients) return;
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 180),
          curve: Curves.easeOut,
        );
      });
    }
  }

  Future<void> _send([String? preset]) async {
    final chat = context.read<ChatProvider>();
    final text = (preset ?? _input.text).trim();
    if (text.isEmpty || chat.sending) return;
    if (preset == null) _input.clear();
    await chat.send(text);
  }

  void _showModeSheet(ChatProvider chat) {
    final scheme = Theme.of(context).colorScheme;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: RadioGroup<AiMode>(
          groupValue: chat.isLocal ? AiMode.local : AiMode.online,
          onChanged: (v) {
            if (v != null) chat.switchMode(v);
            Navigator.of(ctx).pop();
          },
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Text('AI 助手模式',
                      style: Theme.of(ctx)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700)),
                ),
              ),
              RadioListTile<AiMode>(
                value: AiMode.online,
                title: const Text('在线模式'),
                subtitle: const Text('调用服务器配置的大模型，能力更强',
                    style: TextStyle(fontSize: 12)),
                secondary: Icon(Icons.cloud_outlined, color: scheme.primary),
              ),
              RadioListTile<AiMode>(
                value: AiMode.local,
                title: const Text('本地模式'),
                subtitle: const Text('完全离线的内置助手，隐私安全、随时可用',
                    style: TextStyle(fontSize: 12)),
                secondary:
                    Icon(Icons.phone_android_rounded, color: scheme.primary),
              ),
              const SizedBox(height: 8),
            ],
          ),
        ),
      ),
    );
  }

  /// 智能体切换（快速=固定 RAG / 思考=ReAct；锁定态不可切换）
  void _showAgentSheet(ChatProvider chat) {
    if (chat.isAgentLocked) return;
    const options = <(String, String, String)>[
      ('builtin_fast', '快速', '固定 RAG 流程：按固定次数检索重检后直接作答'),
      ('builtin_thinking', '思考', 'ReAct 智能体：有界多轮取证与精排融合'),
    ];
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 6),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Text('对话智能体',
                    style: Theme.of(ctx)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w700)),
              ),
            ),
            RadioGroup<String>(
              groupValue: chat.selectedAgentId,
              onChanged: (v) {
                if (v != null) chat.selectAgent(v);
                Navigator.of(ctx).pop();
              },
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final (id, label, desc) in options)
                    RadioListTile<String>(
                      value: id,
                      title: Text(label),
                      subtitle: Text(desc,
                          style: const TextStyle(fontSize: 12), maxLines: 2),
                      secondary: Icon(
                          id == 'builtin_fast'
                              ? Icons.bolt_rounded
                              : Icons.psychology_rounded,
                          color: Theme.of(ctx).colorScheme.primary),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }

  Future<void> _confirmLogout() async {
    final scheme = Theme.of(context).colorScheme;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('退出登录'),
        content: const Text('确定要退出当前账号吗？'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: scheme.error,
                minimumSize: const Size(64, 36)),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('退出'),
          ),
        ],
      ),
    );
    if (ok == true && mounted) {
      await context.read<AuthProvider>().logout();
    }
  }

  @override
  void dispose() {
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final chat = context.watch<ChatProvider>();
    final user = context.watch<AuthProvider>().user;
    _autoScroll(chat);

    final agentName = chat.isAgentLocked
        ? (chat.selectedAgent?.name ?? '智能体')
        : (chat.selectedAgentId == 'builtin_thinking' ? '思考' : '快速');
    final subtitle = chat.isLocal
        ? '本地 · 离线可用'
        : (chat.isAgentLocked ? '智能体 · $agentName' : '在线 · $agentName');

    // 桌面端：左侧常驻会话侧栏 + 居中的宽内容区（类似常见 AI 桌面软件）
    final desktop =
        MediaQuery.sizeOf(context).width >= AppConstants.desktopBreakpoint;

    final appBar = AppBar(
      automaticallyImplyLeading: false,
      leading: desktop
          ? null
          : Builder(
          builder: (ctx) => IconButton(
            tooltip: '历史对话',
            icon: const Icon(Icons.menu_rounded, size: 22),
            onPressed: () => Scaffold.of(ctx).openDrawer(),
          ),
        ),
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('AI 助手'),
            const SizedBox(height: 1),
            Text(subtitle,
                style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w400,
                    color: scheme.onSurfaceVariant)),
          ],
        ),
        actions: [
          if (!chat.isLocal && chat.isChatModeAgent)
            IconButton(
              tooltip: chat.enableWebSearch ? '关闭联网搜索' : '启用联网搜索',
              visualDensity: VisualDensity.compact,
              style: IconButton.styleFrom(
                backgroundColor: chat.enableWebSearch
                    ? scheme.primary.withValues(alpha: 0.12)
                    : Colors.transparent,
              ),
              onPressed: () => chat.toggleWebSearch(),
              icon: Icon(Icons.travel_explore_rounded,
                  size: 20,
                  color: chat.enableWebSearch
                      ? scheme.primary
                      : scheme.onSurfaceVariant),
            ),
          // 模式快切（锁定智能体时展示名称，不可切换）
          if (!chat.isLocal)
            InkWell(
              borderRadius: BorderRadius.circular(16),
              onTap: () => _showAgentSheet(chat),
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: scheme.primary.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                        chat.isAgentLocked
                            ? Icons.smart_toy_rounded
                            : (chat.selectedAgentId == 'builtin_thinking'
                                ? Icons.psychology_rounded
                                : Icons.bolt_rounded),
                        size: 14,
                        color: scheme.primary),
                    const SizedBox(width: 4),
                    Text(agentName,
                        style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: scheme.primary)),
                    if (!chat.isAgentLocked) ...[
                      const SizedBox(width: 2),
                      Icon(Icons.keyboard_arrow_down_rounded,
                          size: 14, color: scheme.primary),
                    ],
                  ],
                ),
              ),
            )
          else
            InkWell(
              borderRadius: BorderRadius.circular(16),
              onTap: () => _showModeSheet(chat),
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: scheme.primary.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.phone_android_rounded,
                        size: 14, color: scheme.primary),
                    const SizedBox(width: 4),
                    Text('本地',
                        style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: scheme.primary)),
                  ],
                ),
              ),
            ),
          const SizedBox(width: 8),
          // 头像即「更多」菜单
          PopupMenuButton<String>(
            tooltip: '更多',
            position: PopupMenuPosition.under,
            iconSize: 38,
            onSelected: (action) {
              switch (action) {
                case 'history':
                  Scaffold.of(context).openDrawer();
                  break;
                case 'model':
                  _push(const ModelPickerPage());
                  break;
                case 'profile':
                  _push(const ProfilePage());
                  break;
                case 'settings':
                  _push(const SettingsPage());
                  break;
                case 'logout':
                  _confirmLogout();
                  break;
              }
            },
            itemBuilder: (_) => [
              if (!desktop)
                const PopupMenuItem(
                  value: 'history',
                  height: 44,
                  child: Row(children: [
                    Icon(Icons.history_rounded, size: 18),
                    SizedBox(width: 10),
                    Text('历史记录', style: TextStyle(fontSize: 14)),
                  ]),
                ),
              PopupMenuItem(
                value: 'model',
                height: 44,
                child: Row(children: [
                  Icon(Icons.model_training_rounded, size: 18),
                  SizedBox(width: 10),
                  Text('选择模型', style: TextStyle(fontSize: 14)),
                ]),
              ),
              PopupMenuItem(
                value: 'profile',
                height: 44,
                child: Row(children: [
                  Icon(Icons.person_outline_rounded, size: 18),
                  SizedBox(width: 10),
                  Text('我的', style: TextStyle(fontSize: 14)),
                ]),
              ),
              PopupMenuItem(
                value: 'settings',
                height: 44,
                child: Row(children: [
                  Icon(Icons.settings_outlined, size: 18),
                  SizedBox(width: 10),
                  Text('设置', style: TextStyle(fontSize: 14)),
                ]),
              ),
              PopupMenuDivider(),
              PopupMenuItem(
                value: 'logout',
                height: 44,
                child: Row(children: [
                  Icon(Icons.logout_rounded, size: 18),
                  SizedBox(width: 10),
                  Text('退出登录', style: TextStyle(fontSize: 14)),
                ]),
              ),
            ],
            icon: user == null
                ? CircleAvatar(
                    radius: 15,
                    backgroundColor: scheme.primary.withValues(alpha: 0.15),
                    child: Icon(Icons.person_rounded,
                        size: 17, color: scheme.primary),
                  )
                : UserAvatar(user: user, size: 32, radius: 16),
          ),
          const SizedBox(width: 4),
        ],
    );

    final Widget conversation = chat.loadingHistory
        ? const Center(child: CircularProgressIndicator(strokeWidth: 2.4))
        : chat.messages.isEmpty
            ? _EmptyView(
                onPick: (s) => _send(s),
                babyFormClosed: _babyFormClosed,
                onBabyFormClose: () => setState(() => _babyFormClosed = true),
                onBabyFormReopen: () => setState(() => _babyFormClosed = false),
              )
            : ListView.builder(
                controller: _scroll,
                padding: const EdgeInsets.fromLTRB(14, 14, 14, 8),
                itemCount: chat.messages.length,
                itemBuilder: (_, i) {
                  final m = chat.messages[i];
                  if (m.role == ChatRole.user) {
                    return UserBubble(message: m);
                  }
                  return MessageBubble(
                    message: m,
                    responding: chat.sending,
                    onRespond: (p) => chat.respondInteraction(p),
                    onRetry: chat.sending
                        ? null
                        : () => context.read<ChatProvider>().retryLast(),
                  );
                },
              );

    if (desktop) {
      return Scaffold(
        body: Row(
          children: [
            SizedBox(
              width: AppConstants.desktopSidebarWidth,
              child: _HistoryPanel(onClose: () {}),
            ),
            const VerticalDivider(width: 1),
            Expanded(
              child: Column(
                children: [
                  appBar,
                  const Divider(height: 1),
                  Expanded(
                    child: Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(
                            maxWidth: AppConstants.desktopContentMaxWidth),
                        child: conversation,
                      ),
                    ),
                  ),
                  const Divider(height: 1),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(24, 10, 24, 16),
                    child: Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(
                            maxWidth: AppConstants.desktopContentMaxWidth),
                        child: _InputBar(
                          controller: _input,
                          sending: chat.sending,
                          onSend: () => _send(),
                          onStop: () => chat.stop(),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    return Scaffold(
      appBar: appBar,
      drawer: _HistoryDrawer(onClose: () => Navigator.of(context).pop()),
      body: Column(
        children: [
          const Divider(height: 1),
          Expanded(child: conversation),
          const Divider(height: 1),
          _InputBar(
            controller: _input,
            sending: chat.sending,
            onSend: () => _send(),
            onStop: () => chat.stop(),
          ),
        ],
      ),
    );
  }

  void _push(Widget page) {
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
  }
}

/// 移动端抽屉：复用桌面侧栏面板
class _HistoryDrawer extends StatelessWidget {
  const _HistoryDrawer({required this.onClose});

  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    return Drawer(
      width: 300,
      backgroundColor: Theme.of(context).colorScheme.surface,
      child: SafeArea(child: _HistoryPanel(onClose: onClose)),
    );
  }
}

/// 会话历史 + 功能入口面板（移动端抽屉与桌面侧栏共用）
class _HistoryPanel extends StatelessWidget {
  const _HistoryPanel({required this.onClose});

  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final chat = context.watch<ChatProvider>();
    final user = context.watch<AuthProvider>().user;

    /// 跳转功能页；智能体编排「去对话」返回 agentId 时新建并锁定该智能体
    ///
    /// 抽屉会先关闭，闭包必须在关闭前取好 Navigator / ChatProvider
    /// （关闭后本组件已卸载，不能再读 context）。
    Future<void> jump(Widget page) async {
      final navigator = Navigator.of(context);
      final chat = context.read<ChatProvider>();
      onClose();
      final result = await navigator
          .push<Object>(MaterialPageRoute<Object>(builder: (_) => page));
      if (result is String && result.isNotEmpty) {
        chat.newConversation(agentId: result);
      }
    }

    return ColoredBox(
      color: scheme.surface,
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // 用户头部
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 12, 10),
              child: Row(
                children: [
                  if (user != null)
                    UserAvatar(user: user, size: 38, radius: 12)
                  else
                    CircleAvatar(
                      radius: 19,
                      backgroundColor: scheme.primary.withValues(alpha: 0.15),
                      child: Icon(Icons.person_rounded,
                          size: 20, color: scheme.primary),
                    ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(user?.displayName ?? '未登录',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                                fontSize: 15, fontWeight: FontWeight.w700)),
                        if (user != null)
                          Text('@${user.username}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                  fontSize: 11,
                                  color: scheme.onSurfaceVariant)),
                      ],
                    ),
                  ),
                  IconButton(
                    tooltip: '我的',
                    icon: Icon(Icons.chevron_right_rounded,
                        size: 20, color: scheme.onSurfaceVariant),
                    onPressed: () => jump(const ProfilePage()),
                  ),
                ],
              ),
            ),

            // 新建对话
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: FilledButton.tonalIcon(
                style: FilledButton.styleFrom(
                  minimumSize: const Size.fromHeight(42),
                  alignment: Alignment.centerLeft,
                ),
                onPressed: () {
                  context.read<ChatProvider>().newConversation();
                  onClose();
                },
                icon: const Icon(Icons.add_rounded, size: 18),
                label: const Text('新建对话', style: TextStyle(fontSize: 13.5)),
              ),
            ),
            const SizedBox(height: 6),

            Padding(
              padding: const EdgeInsets.fromLTRB(20, 6, 20, 4),
              child: Row(
                children: [
                  Text('历史对话',
                      style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.w600,
                          color: scheme.onSurfaceVariant)),
                  const Spacer(),
                  if (chat.conversationsLoading)
                    const SizedBox(
                        width: 12,
                        height: 12,
                        child: CircularProgressIndicator(strokeWidth: 1.6))
                  else
                    Text('${chat.conversations.length}',
                        style: TextStyle(
                            fontSize: 11, color: scheme.onSurfaceVariant)),
                ],
              ),
            ),
            const Divider(indent: 16, endIndent: 16, height: 4),

            // 历史列表
            Expanded(
              child: chat.historyError != null && chat.conversations.isEmpty
                  ? _drawerHint(
                      context,
                      icon: Icons.cloud_off_rounded,
                      text: chat.historyError!,
                      action: TextButton.icon(
                        onPressed: () => context.read<ChatProvider>().loadConversations(),
                        icon: const Icon(Icons.refresh_rounded, size: 15),
                        label: const Text('重试', style: TextStyle(fontSize: 12.5)),
                      ),
                    )
                  : chat.conversations.isEmpty
                      ? _drawerHint(
                          context,
                          icon: Icons.chat_bubble_outline_rounded,
                          text: chat.isLocal
                              ? '本地模式不保存会话\n切换在线模式后自动记录'
                              : '暂无历史对话\n发送第一条消息后自动记录',
                        )
                      : RefreshIndicator(
                          onRefresh: () => context.read<ChatProvider>().loadConversations(),
                          child: ListView.builder(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 10, vertical: 6),
                            itemCount: chat.conversations.length,
                            itemBuilder: (_, i) {
                              final c = chat.conversations[i];
                              final current = c.id == chat.active.id;
                              return _historyTile(context, c, current, chat);
                            },
                          ),
                        ),
            ),

            const Divider(height: 1, indent: 16, endIndent: 16),

            // 功能入口
            ListTile(
              dense: true,
              leading: const Icon(Icons.auto_awesome_rounded, size: 20),
              title: const Text('智能体编排', style: TextStyle(fontSize: 13.5)),
              trailing: Icon(Icons.chevron_right_rounded,
                  size: 17, color: scheme.onSurfaceVariant),
              onTap: () => jump(const AgentPage()),
            ),
            ListTile(
              dense: true,
              leading: const Icon(Icons.menu_book_outlined, size: 20),
              title: const Text('知识库', style: TextStyle(fontSize: 13.5)),
              trailing: Icon(Icons.chevron_right_rounded,
                  size: 17, color: scheme.onSurfaceVariant),
              onTap: () => jump(const KnowledgePage()),
            ),
            ListTile(
              dense: true,
              leading: const Icon(Icons.auto_awesome_motion_rounded, size: 20),
              title: const Text('生活三件套', style: TextStyle(fontSize: 13.5)),
              trailing: Icon(Icons.chevron_right_rounded,
                  size: 17, color: scheme.onSurfaceVariant),
              onTap: () => jump(const LifeHomePage()),
            ),
          ],
        ),
      ),
    );
  }

  Widget _drawerHint(
    BuildContext context, {
    required IconData icon,
    required String text,
    Widget? action,
  }) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 30, color: scheme.onSurfaceVariant),
            const SizedBox(height: 8),
            Text(text,
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
            ?action,
          ],
        ),
      ),
    );
  }

  Widget _historyTile(
      BuildContext context, Conversation c, bool current, ChatProvider chat) {
    final scheme = Theme.of(context).colorScheme;
    final title = c.title.isNotEmpty ? c.title : '新对话';
    final agentId = c.agentId;
    final updatedAt = c.updatedAt;
    final time = '${updatedAt.month.toString().padLeft(2, '0')}-'
        '${updatedAt.day.toString().padLeft(2, '0')} '
        '${updatedAt.hour.toString().padLeft(2, '0')}:'
        '${updatedAt.minute.toString().padLeft(2, '0')}';
    final isAgent = agentId != null &&
        agentId.isNotEmpty &&
        !const ['builtin_fast', 'builtin_thinking'].contains(agentId);
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Material(
        color: current
            ? scheme.primary.withValues(alpha: 0.08)
            : Colors.transparent,
        borderRadius: BorderRadius.circular(10),
        child: ListTile(
          dense: true,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          title: Row(
            children: [
              if (isAgent) ...[
                Icon(Icons.smart_toy_rounded,
                    size: 13, color: scheme.primary),
                const SizedBox(width: 5),
              ],
              Expanded(
                child: Text(title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: current ? FontWeight.w600 : FontWeight.w500)),
              ),
            ],
          ),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Text(
              isAgent ? '$time · 智能体' : time,
              style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
            ),
          ),
          onTap: () {
            context.read<ChatProvider>().switchTo(c.id);
            onClose();
          },
          trailing: IconButton(
            tooltip: '删除对话',
            visualDensity: VisualDensity.compact,
            icon: Icon(Icons.delete_outline_rounded,
                size: 17, color: scheme.onSurfaceVariant),
            onPressed: () {
              context.read<ChatProvider>().removeConversation(c.id);
            },
          ),
        ),
      ),
    );
  }
}

/// 空状态（新建对话）：功能入口卡片 + 建议问题；起名助手锁定时展示信息收集向导
///
/// 基线约定：后续新功能默认入口都注册在这里（_features 列表）。
class _EmptyView extends StatelessWidget {
  const _EmptyView({
    required this.onPick,
    required this.babyFormClosed,
    required this.onBabyFormClose,
    required this.onBabyFormReopen,
  });

  final ValueChanged<String> onPick;
  final bool babyFormClosed;
  final VoidCallback onBabyFormClose;
  final VoidCallback onBabyFormReopen;

  static const _features = <(IconData, String, String, String)>[
    (Icons.menu_book_outlined, '知识库', '文档与检索', 'kb'),
    (Icons.auto_awesome_motion_rounded, '生活三件套', '博客·日程·记账', 'life'),
    // 后续新功能入口在此追加：(图标, 名称, 说明, 动作key)
  ];

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final chat = context.watch<ChatProvider>();
    final local = chat.isLocal;
    final babyName = !local && chat.isBabyNameAgent;
    final suggestions = local
        ? const ['现在几点了？', '计算 (128+64)/8*2.5', '讲个笑话', '帮助']
        : babyName
            ? const [
                '帮王姓男宝宝起名，2025 年 8 月出生',
                '给女宝宝起个带「安」字的名字',
              ]
            : const [
                '你好，介绍一下你自己',
                '用通俗的语言解释一下量子纠缠',
                '帮我写一首关于春天的短诗',
                '推荐三本管理学经典书籍',
              ];

    void onFeature(String key) {
      switch (key) {
        case 'kb':
          Navigator.of(context).push(MaterialPageRoute<void>(
              builder: (_) => const KnowledgePage()));
          break;
        case 'life':
          Navigator.of(context).push(MaterialPageRoute<void>(
              builder: (_) => const LifeHomePage()));
          break;
      }
    }

    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 24, 16, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(
                color: scheme.primary.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: Icon(Icons.smart_toy_rounded,
                  size: 36, color: scheme.primary),
            ),
            const SizedBox(height: 16),
            Text(
                babyName
                    ? '你好，我是宝宝起名助手'
                    : '你好，我是 CodeBiu AI 助手',
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(
              babyName
                  ? '对话式收集宝宝信息，推算五行八字 / 生肖 / 三才五格，生成候选名并评分'
                  : local
                      ? '当前为本地模式：离线可用，擅长计算与查询'
                      : '当前为在线模式：由服务器大模型提供回答',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: 16),
            if (babyName)
              if (babyFormClosed)
                OutlinedButton.icon(
                  onPressed: onBabyFormReopen,
                  icon: const Icon(Icons.auto_awesome_rounded, size: 16),
                  label: const Text('填写起名信息',
                      style: TextStyle(fontSize: 13)),
                )
              else
                BabyNameForm(
                  onSubmit: onPick,
                  onClose: onBabyFormClose,
                )
            else if (_features.isNotEmpty) ...[
              // 功能入口卡片（仅新建对话时可见）
              Wrap(
                spacing: 10,
                runSpacing: 10,
                alignment: WrapAlignment.center,
                children: [
                  for (final (icon, name, desc, key) in _features)
                    _FeatureCard(
                      icon: icon,
                      name: name,
                      description: desc,
                      onTap: () => onFeature(key),
                    ),
                ],
              ),
            ],
            const SizedBox(height: 20),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              alignment: WrapAlignment.center,
              children: [
                for (final s in suggestions)
                  ActionChip(
                    label: Text(s, style: const TextStyle(fontSize: 12.5)),
                    onPressed: () => onPick(s),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// 功能入口卡片
class _FeatureCard extends StatelessWidget {
  const _FeatureCard({
    required this.icon,
    required this.name,
    required this.description,
    required this.onTap,
  });

  final IconData icon;
  final String name;
  final String description;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Container(
        width: 164,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: scheme.surface,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: scheme.outlineVariant),
        ),
        child: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: scheme.primary.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Icon(icon, size: 19, color: scheme.primary),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name,
                      style: const TextStyle(
                          fontSize: 13.5, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text(description,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 11, color: scheme.onSurfaceVariant)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 底部输入栏：回车发送 / Shift+回车换行 / 手机键盘「发送」键发送 / 生成中可停止
class _InputBar extends StatefulWidget {
  const _InputBar({
    required this.controller,
    required this.sending,
    required this.onSend,
    required this.onStop,
  });

  final TextEditingController controller;
  final bool sending;
  final VoidCallback onSend;
  final VoidCallback onStop;

  @override
  State<_InputBar> createState() => _InputBarState();
}

class _InputBarState extends State<_InputBar> {
  final _keyboardFocus = FocusNode();

  @override
  void dispose() {
    _keyboardFocus.dispose();
    super.dispose();
  }

  /// 硬件键盘：Enter 发送并拦截换行；Shift+Enter 放行换行
  KeyEventResult _onKey(FocusNode node, KeyEvent event) {
    if (event is KeyDownEvent &&
        (event.logicalKey == LogicalKeyboardKey.enter ||
            event.logicalKey == LogicalKeyboardKey.numpadEnter)) {
      if (HardwareKeyboard.instance.isShiftPressed) {
        return KeyEventResult.ignored; // 插入换行
      }
      if (!widget.sending) widget.onSend();
      return KeyEventResult.handled;
    }
    return KeyEventResult.ignored;
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SafeArea(
      top: false,
      child: Container(
        padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
        color: scheme.surface,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: Focus(
                focusNode: _keyboardFocus,
                onKeyEvent: _onKey,
                skipTraversal: true,
                canRequestFocus: false,
                child: TextField(
                  controller: widget.controller,
                  enabled: !widget.sending,
                  minLines: 1,
                  maxLines: 4,
                  // 软键盘显示「发送」动作键；硬件键盘的 Enter 由 Focus 处理
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) {
                    if (!widget.sending) widget.onSend();
                  },
                  decoration: InputDecoration(
                    hintText: '输入消息…',
                    fillColor: Theme.of(context).scaffoldBackgroundColor,
                    filled: true,
                    contentPadding:
                        const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 8),
            if (widget.sending)
              IconButton.filled(
                style: IconButton.styleFrom(
                  backgroundColor: scheme.onSurface.withValues(alpha: 0.12),
                  foregroundColor: scheme.onSurface,
                ),
                tooltip: '停止生成',
                onPressed: widget.onStop,
                icon: const Icon(Icons.stop_rounded, size: 20),
              )
            else
              ValueListenableBuilder<TextEditingValue>(
                valueListenable: widget.controller,
                builder: (context, value, _) {
                  final canSend = value.text.trim().isNotEmpty;
                  return IconButton.filled(
                    style: IconButton.styleFrom(
                      backgroundColor: canSend
                          ? scheme.primary
                          : scheme.primary.withValues(alpha: 0.35),
                      foregroundColor: scheme.onPrimary,
                    ),
                    onPressed: canSend ? widget.onSend : null,
                    icon: const Icon(Icons.arrow_upward_rounded, size: 20),
                  );
                },
              ),
          ],
        ),
      ),
    );
  }
}
