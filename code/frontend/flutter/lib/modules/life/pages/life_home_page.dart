import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import 'blog_tab.dart';
import 'group_invite_page.dart';
import 'group_manage_page.dart';
import 'ledger_tab.dart';
import 'schedule_tab.dart';

/// 生活三件套主页：博客 / 日程 / 记账 三个子页（Material 3 顶部页签）
///
/// 顶部提供数据范围切换：个人 | 公开广场(仅博客) | 共享群组；
/// 共享空间下可切换群组、进入群组管理、通过邀请链接加入群组。
/// LifeProvider 在应用根部注册（app.dart），子页直接 context.watch/read。
class LifeHomePage extends StatefulWidget {
  const LifeHomePage({super.key, this.initialGroupId});

  /// 从邀请落地页进入时直接定位到该群组
  final String? initialGroupId;

  @override
  State<LifeHomePage> createState() => _LifeHomePageState();
}

class _LifeHomePageState extends State<LifeHomePage>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs =
      TabController(length: 3, vsync: this, initialIndex: 0);

  @override
  void initState() {
    super.initState();
    _tabs.addListener(() {
      if (mounted) setState(() {});
    });
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      if (!mounted) return;
      final life = context.read<LifeProvider>();
      await life.loadGroups();
      if (!mounted) return;
      final gid = widget.initialGroupId;
      if (gid != null) {
        for (final g in life.groups) {
          if (g.id == gid) {
            life.selectGroup(g);
            return;
          }
        }
      }
      await Future.wait<dynamic>([life.loadBlog(), life.loadSchedule(), life.loadLedger()]);
    });
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  void _openGroupMenu(LifeProvider life) {
    final scheme = Theme.of(context).colorScheme;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 6),
              child: Row(
                children: [
                  Text('共享群组',
                      style: Theme.of(ctx)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700)),
                  const Spacer(),
                  TextButton.icon(
                    style: TextButton.styleFrom(
                        visualDensity: VisualDensity.compact),
                    onPressed: () {
                      Navigator.of(ctx).pop();
                      _joinByLink(life);
                    },
                    icon: const Icon(Icons.link_rounded, size: 16),
                    label: const Text('输入邀请链接', style: TextStyle(fontSize: 12.5)),
                  ),
                ],
              ),
            ),
            if (life.groups.isEmpty)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
                child: Text(
                    '还没有共享群组。新建一个，邀请家人或伙伴一起记录博客、日程与账目。',
                    style: TextStyle(
                        fontSize: 12.5, color: scheme.onSurfaceVariant)),
              )
            else
              RadioGroup<String>(
                groupValue: life.activeGroup?.id,
                onChanged: (v) {
                  if (v == null) return;
                  for (final g in life.groups) {
                    if (g.id == v) {
                      life.selectGroup(g);
                      break;
                    }
                  }
                  Navigator.of(ctx).pop();
                },
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    for (final g in life.groups)
                      RadioListTile<String>(
                        value: g.id,
                        title: Text(g.name,
                            maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text(
                            '${g.isOwner ? '群主' : '成员'} · ${g.memberCount} 人 · ${g.moduleLabel}',
                            style: const TextStyle(fontSize: 11.5)),
                        secondary:
                            Icon(Icons.groups_rounded, color: scheme.primary),
                      ),
                  ],
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 6, 16, 12),
              child: FilledButton.tonalIcon(
                style: FilledButton.styleFrom(
                    minimumSize: const Size.fromHeight(42)),
                onPressed: () {
                  Navigator.of(ctx).pop();
                  _createGroup(life);
                },
                icon: const Icon(Icons.group_add_rounded, size: 18),
                label: const Text('新建共享群组', style: TextStyle(fontSize: 13.5)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _createGroup(LifeProvider life) async {
    final name = await showDialog<String>(
      context: context,
      builder: (ctx) => _GroupNameDialog(initial: ''),
    );
    if (name == null || name.trim().isEmpty || !mounted) return;
    try {
      await life.createGroup(name.trim(), const ['blog', 'schedule', 'account']);
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('群组已创建，可在管理页开启共享模块')));
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('创建失败：$e')));
    }
  }

  /// 粘贴邀请链接 / 令牌 → 邀请落地页
  Future<void> _joinByLink(LifeProvider life) async {
    final text = await showDialog<String>(
      context: context,
      builder: (ctx) => _GroupNameDialog(
        initial: '',
        title: '加入群组',
        hint: '粘贴邀请链接或邀请令牌',
        icon: Icons.link_rounded,
      ),
    );
    if (text == null || text.trim().isEmpty || !mounted) return;
    final token = GroupInvitePage.tokenFromText(text.trim());
    if (token == null) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('未识别到邀请令牌，请检查链接')));
      return;
    }
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => GroupInvitePage(token: token)));
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final life = context.watch<LifeProvider>();
    final isBlog = _tabs.index == 0;

    return Scaffold(
      appBar: AppBar(
        title: const Text('生活三件套'),
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(104),
          child: Column(
            children: [
              TabBar(
                controller: _tabs,
                tabs: const [
                  Tab(text: '博客'),
                  Tab(text: '日程'),
                  Tab(text: '记账'),
                ],
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(14, 8, 14, 8),
                child: Row(
                  children: [
                    Expanded(
                      child: SegmentedButton<String>(
                        segments: [
                          const ButtonSegment(value: 'mine', label: Text('个人')),
                          if (isBlog)
                            const ButtonSegment(
                                value: 'public', label: Text('公开')),
                          const ButtonSegment(value: 'shared', label: Text('共享')),
                        ],
                        selected: {life.scope},
                        showSelectedIcon: false,
                        onSelectionChanged: (s) => life.setScope(s.first),
                      ),
                    ),
                    if (life.scope == 'shared') ...[
                      const SizedBox(width: 8),
                      IconButton(
                        tooltip: '选择群组',
                        visualDensity: VisualDensity.compact,
                        onPressed: () => _openGroupMenu(life),
                        icon: const Icon(Icons.groups_rounded, size: 20),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
        actions: [
          if (life.scope == 'shared' && life.activeGroup != null)
            TextButton.icon(
              style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
              onPressed: () async {
                final g = life.activeGroup;
                if (g == null) return;
                await Navigator.of(context).push(MaterialPageRoute<void>(
                    builder: (_) => GroupManagePage(groupId: g.id)));
              },
              icon: const Icon(Icons.settings_suggest_rounded, size: 16),
              label: const Text('群组管理',
                  style: TextStyle(fontSize: 12.5)),
            )
          else
            IconButton(
              tooltip: '加入群组',
              onPressed: () => _joinByLink(life),
              icon: Icon(Icons.group_add_rounded,
                  size: 20, color: scheme.onSurfaceVariant),
            ),
        ],
      ),
      body: life.scope == 'shared' && life.activeGroup == null
          ? _NoGroupView(
              onCreate: () => _createGroup(life),
              onJoin: () => _joinByLink(life),
            )
          : TabBarView(
              controller: _tabs,
              children: const [
                BlogTab(),
                ScheduleTab(),
                LedgerTab(),
              ],
            ),
    );
  }
}

/// 共享空间尚无群组时的空态
class _NoGroupView extends StatelessWidget {
  const _NoGroupView({required this.onCreate, required this.onJoin});

  final VoidCallback onCreate;
  final VoidCallback onJoin;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.groups_rounded,
                size: 54, color: scheme.primary.withValues(alpha: 0.6)),
            const SizedBox(height: 14),
            const Text('共享群组',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(
              '与家人、伙伴一起记录博客、日程与账目。\n'
              '群主可开启共享模块；「隐秘」内容永远只属于你个人。',
              textAlign: TextAlign.center,
              style: TextStyle(
                  fontSize: 12.5,
                  height: 1.6,
                  color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: 18),
            FilledButton.icon(
              onPressed: onCreate,
              icon: const Icon(Icons.group_add_rounded, size: 18),
              label: const Text('新建共享群组', style: TextStyle(fontSize: 13.5)),
            ),
            const SizedBox(height: 6),
            TextButton.icon(
              onPressed: onJoin,
              icon: const Icon(Icons.link_rounded, size: 16),
              label: const Text('输入邀请链接加入',
                  style: TextStyle(fontSize: 13)),
            ),
          ],
        ),
      ),
    );
  }
}

/// 单行文本输入对话框（新建群组 / 粘贴邀请链接）
class _GroupNameDialog extends StatefulWidget {
  const _GroupNameDialog({
    required this.initial,
    this.title = '新建共享群组',
    this.hint = '群组名称，如：我们家 / 室友合租',
    this.icon = Icons.group_add_rounded,
  });

  final String initial;
  final String title;
  final String hint;
  final IconData icon;

  @override
  State<_GroupNameDialog> createState() => _GroupNameDialogState();
}

class _GroupNameDialogState extends State<_GroupNameDialog> {
  late final TextEditingController _c = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Row(
        children: [
          Icon(widget.icon, size: 20),
          const SizedBox(width: 8),
          Text(widget.title, style: const TextStyle(fontSize: 16)),
        ],
      ),
      content: TextField(
        controller: _c,
        autofocus: true,
        style: const TextStyle(fontSize: 14),
        decoration: InputDecoration(
          hintText: widget.hint,
          isDense: true,
          border: const OutlineInputBorder(),
        ),
        onSubmitted: (v) => Navigator.of(context).pop(v),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('取消'),
        ),
        FilledButton(
          onPressed: () => Navigator.of(context).pop(_c.text),
          child: const Text('确定'),
        ),
      ],
    );
  }
}

/// 模块未开启共享时的空态提示（共享空间内）
class ModuleDisabledHint extends StatelessWidget {
  const ModuleDisabledHint({super.key, required this.module});

  final String module;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(top: 40),
      child: Column(
        children: [
          Icon(Icons.lock_clock_outlined,
              size: 40, color: scheme.onSurfaceVariant.withValues(alpha: 0.5)),
          const SizedBox(height: 10),
          Text('群主未开启「$module」共享',
              style: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant)),
        ],
      ),
    );
  }
}
