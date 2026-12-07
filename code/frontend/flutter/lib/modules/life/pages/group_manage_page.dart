import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../../../common/services/api_error.dart';
import '../providers/life_provider.dart';
import '../types/life.dart';

/// 群组管理页：共享模块开关 / 重命名 / 邀请成员 / 成员管理 / 合并个人数据 / 解散
///
/// 群主才可修改共享模块、邀请与移除成员、解散群组；所有成员都可合并个人数据。
class GroupManagePage extends StatefulWidget {
  const GroupManagePage({super.key, required this.groupId});

  final String groupId;

  @override
  State<GroupManagePage> createState() => _GroupManagePageState();
}

class _GroupManagePageState extends State<GroupManagePage> {
  List<LifeGroupMember> _members = <LifeGroupMember>[];
  bool _membersLoading = false;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadMembers());
  }

  Future<void> _loadMembers() async {
    setState(() => _membersLoading = true);
    try {
      _members = await context.read<LifeProvider>().members(widget.groupId);
    } catch (_) {
      // 成员列表失败不阻断其它操作
    } finally {
      if (mounted) setState(() => _membersLoading = false);
    }
  }

  Future<void> _run(Future<void> Function() action, {String? success}) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await action();
      if (!mounted) return;
      if (success != null) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(success)));
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('操作失败：${apiErrorMessage(e)}')));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _rename(LifeGroup group) async {
    final controller = TextEditingController(text: group.name);
    final name = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('重命名群组', style: TextStyle(fontSize: 16)),
        content: TextField(
          controller: controller,
          autofocus: true,
          decoration: const InputDecoration(
              isDense: true, border: OutlineInputBorder()),
          onSubmitted: (v) => Navigator.of(ctx).pop(v),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(), child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.of(ctx).pop(controller.text),
              child: const Text('保存')),
        ],
      ),
    );
    if (name == null || name.trim().isEmpty || !mounted) return;
    await _run(() => context.read<LifeProvider>().renameGroup(group.id, name.trim()),
        success: '已重命名');
  }

  Future<void> _toggleModule(LifeGroup group, String key, bool value) async {
    final modules = List<String>.from(group.modules);
    value ? modules.add(key) : modules.remove(key);
    await _run(
        () => context.read<LifeProvider>().updateGroupSharing(group.id, modules),
        success: value ? '已开启共享' : '已关闭共享');
  }

  Future<void> _invite(LifeGroup group) async {
    final invite = await showDialog<GroupInvite>(
      context: context,
      builder: (_) => _InviteUserDialog(groupId: group.id),
    );
    if (invite == null || !mounted) return;
    final link =
        '${context.read<LifeProvider>().core.settings.baseUrl.replaceFirst(RegExp(r'/base_server/?$'), '')}/life/join?token=${invite.token}';
    final copied = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('邀请已生成', style: TextStyle(fontSize: 16)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('已向「${invite.inviteeName}」发出加入「${invite.groupName}」的邀请。',
                style: const TextStyle(fontSize: 13)),
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Theme.of(ctx)
                    .colorScheme
                    .onSurface
                    .withValues(alpha: 0.05),
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(link,
                  style: const TextStyle(fontSize: 12)),
            ),
            const SizedBox(height: 6),
            Text('链接 7 天内有效，仅被邀请人可接受；也可直接在客户端「输入邀请链接」处粘贴。',
                style: TextStyle(
                    fontSize: 11.5,
                    color: Theme.of(ctx).colorScheme.onSurfaceVariant)),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('关闭'),
          ),
          FilledButton.icon(
            onPressed: () {
              Clipboard.setData(ClipboardData(text: link));
              Navigator.of(ctx).pop(true);
            },
            icon: const Icon(Icons.copy_rounded, size: 16),
            label: const Text('复制链接'),
          ),
        ],
      ),
    );
    if (copied == true && mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('邀请链接已复制')));
    }
  }

  Future<void> _removeMember(LifeGroup group, LifeGroupMember m) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('移除成员', style: TextStyle(fontSize: 16)),
        content: Text('确定将「${m.name}」移出群组？对方将无法再查看共享内容。'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('取消')),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: Theme.of(ctx).colorScheme.error),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('移除')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await _run(() async {
      await context.read<LifeProvider>().removeMember(group.id, m.userId);
      await _loadMembers();
    }, success: '已移除成员');
  }

  Future<void> _importPersonal(LifeGroup group) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('合并个人数据到群组', style: TextStyle(fontSize: 16)),
        content: const Text(
            '将把你的个人博客、日程与记账中尚未共享的内容复制到该群组（群主已开启的模块）；标记为「隐秘」的内容不会合并。'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.of(ctx).pop(true),
              child: const Text('开始合并')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await _run(() async {
      final counts = await context.read<LifeProvider>().importPersonal(group.id);
      if (!mounted) return;
      final entries = counts.entries
          .where((e) => e.key != 'detail')
          .map((e) => '${_countLabel(e.key)} ${e.value}');
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('合并完成${entries.isEmpty ? '' : '：${entries.join('、')}'}')));
    });
  }

  static String _countLabel(String key) => switch (key) {
        'blog' => '博客',
        'schedule' => '日程',
        'account' => '记账',
        _ => key,
      };

  Future<void> _dissolve(LifeGroup group) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('解散群组', style: TextStyle(fontSize: 16)),
        content: Text(
            '解散「${group.name}」后，所有成员将无法再访问群组内容（各自的数据仍保留在个人空间）。此操作不可恢复。'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('取消')),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: Theme.of(ctx).colorScheme.error),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('解散')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await _run(() async {
      await context.read<LifeProvider>().dissolveGroup(group.id);
      if (!mounted) return;
      Navigator.of(context)
        ..pop()
        ..pop();
    }, success: '群组已解散');
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final life = context.watch<LifeProvider>();
    LifeGroup? group;
    for (final g in life.groups) {
      if (g.id == widget.groupId) {
        group = g;
        break;
      }
    }
    if (group == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('群组管理')),
        body: Center(
          child: Text('群组不存在或已解散',
              style: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant)),
        ),
      );
    }
    final g = group;
    final isOwner = g.isOwner;

    Widget section(String title, {List<Widget> children = const []}) => Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 4),
          child: Text(title,
              style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: scheme.onSurfaceVariant)),
        );

    return Scaffold(
      appBar: AppBar(title: const Text('群组管理')),
      body: AbsorbPointer(
        absorbing: _busy,
        child: ListView(
          padding: const EdgeInsets.only(bottom: 32),
          children: [
            // 头部
            Container(
              margin: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: scheme.primary.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 22,
                    backgroundColor: scheme.primary.withValues(alpha: 0.15),
                    child: Icon(Icons.groups_rounded,
                        size: 24, color: scheme.primary),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(g.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                                fontSize: 16, fontWeight: FontWeight.w700)),
                        const SizedBox(height: 2),
                        Text(
                            '${isOwner ? '我是群主' : '我是成员'} · ${g.memberCount} 人 · ${g.moduleLabel}',
                            style: TextStyle(
                                fontSize: 12, color: scheme.onSurfaceVariant)),
                      ],
                    ),
                  ),
                  if (isOwner)
                    IconButton(
                      tooltip: '重命名',
                      visualDensity: VisualDensity.compact,
                      onPressed: () => _rename(g),
                      icon: Icon(Icons.edit_outlined,
                          size: 18, color: scheme.onSurfaceVariant),
                    ),
                ],
              ),
            ),

            // 共享模块
            section('共享模块'),
            Card(
              margin: const EdgeInsets.fromLTRB(16, 6, 16, 0),
              child: Column(
                children: [
                  _ModuleTile(
                    icon: Icons.article_outlined,
                    title: '博客',
                    subtitle: '成员可在群组内发布与浏览文章',
                    value: g.hasBlog,
                    enabled: isOwner,
                    onChanged: (v) => _toggleModule(g, 'blog', v),
                  ),
                  const Divider(height: 1, indent: 16, endIndent: 16),
                  _ModuleTile(
                    icon: Icons.event_note_rounded,
                    title: '日程',
                    subtitle: '成员日程互相可见，自动提示时间冲突',
                    value: g.hasSchedule,
                    enabled: isOwner,
                    onChanged: (v) => _toggleModule(g, 'schedule', v),
                  ),
                  const Divider(height: 1, indent: 16, endIndent: 16),
                  _ModuleTile(
                    icon: Icons.receipt_long_outlined,
                    title: '记账',
                    subtitle: '共享账目与成员分摊统计',
                    value: g.hasAccount,
                    enabled: isOwner,
                    onChanged: (v) => _toggleModule(g, 'account', v),
                  ),
                ],
              ),
            ),
            if (!isOwner)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 6, 20, 0),
                child: Text('共享模块由群主控制',
                    style: TextStyle(
                        fontSize: 11.5, color: scheme.onSurfaceVariant)),
              ),

            // 成员
            section('成员（${_members.length}）'),
            Card(
              margin: const EdgeInsets.fromLTRB(16, 6, 16, 0),
              child: Column(
                children: [
                  if (_membersLoading)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 18),
                      child: Center(
                          child: CircularProgressIndicator(strokeWidth: 2.2)),
                    )
                  else
                    for (var i = 0; i < _members.length; i++) ...[
                      if (i > 0) const Divider(height: 1, indent: 16, endIndent: 16),
                      ListTile(
                        dense: true,
                        leading: CircleAvatar(
                          radius: 16,
                          backgroundColor:
                              scheme.primary.withValues(alpha: 0.12),
                          child: Text(
                              _members[i].name.isEmpty
                                  ? '?'
                                  : _members[i].name.characters.first,
                              style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: scheme.primary)),
                        ),
                        title: Text(
                            _members[i].name.isEmpty
                                ? '未命名'
                                : _members[i].name,
                            style: const TextStyle(fontSize: 13.5)),
                        subtitle: Text(
                            _members[i].isOwner
                                ? '群主'
                                : ('加入于 ${_dateLabel(_members[i].joinedAt)}'),
                            style: TextStyle(
                                fontSize: 11.5,
                                color: scheme.onSurfaceVariant)),
                        trailing: isOwner && !_members[i].isOwner
                            ? IconButton(
                                tooltip: '移除成员',
                                visualDensity: VisualDensity.compact,
                                icon: Icon(Icons.person_remove_outlined,
                                    size: 18, color: scheme.error),
                                onPressed: () => _removeMember(g, _members[i]),
                              )
                            : null,
                      ),
                    ],
                  if (isOwner)
                    const Divider(height: 1, indent: 16, endIndent: 16),
                  if (isOwner)
                    ListTile(
                      dense: true,
                      leading: Icon(Icons.person_add_alt_rounded,
                          size: 20, color: scheme.primary),
                      title: Text('邀请成员',
                          style: TextStyle(
                              fontSize: 13.5,
                              fontWeight: FontWeight.w600,
                              color: scheme.primary)),
                      onTap: () => _invite(g),
                    ),
                ],
              ),
            ),

            // 数据
            section('数据'),
            Card(
              margin: const EdgeInsets.fromLTRB(16, 6, 16, 0),
              child: Column(
                children: [
                  ListTile(
                    dense: true,
                    leading: const Icon(Icons.merge_type_rounded, size: 20),
                    title: const Text('合并我的个人数据到群组',
                        style: TextStyle(fontSize: 13.5)),
                    subtitle: Text('隐秘内容不会合并',
                        style: TextStyle(
                            fontSize: 11.5, color: scheme.onSurfaceVariant)),
                    onTap: () => _importPersonal(g),
                  ),
                ],
              ),
            ),

            // 解散
            if (isOwner) ...[
              const SizedBox(height: 16),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: scheme.error,
                    side: BorderSide(color: scheme.error.withValues(alpha: 0.6)),
                    minimumSize: const Size.fromHeight(44),
                  ),
                  onPressed: () => _dissolve(g),
                  icon: const Icon(Icons.delete_outline_rounded, size: 18),
                  label: const Text('解散群组', style: TextStyle(fontSize: 13.5)),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  static String _dateLabel(DateTime? d) {
    if (d == null) return '-';
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
  }
}

class _ModuleTile extends StatelessWidget {
  const _ModuleTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.value,
    required this.enabled,
    required this.onChanged,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final bool value;
  final bool enabled;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return SwitchListTile(
      dense: true,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 2),
      secondary: Icon(icon, size: 20),
      title: Text(title, style: const TextStyle(fontSize: 13.5)),
      subtitle: Text(subtitle,
          style: TextStyle(
              fontSize: 11.5,
              color: Theme.of(context).colorScheme.onSurfaceVariant)),
      value: value,
      onChanged: enabled ? onChanged : null,
    );
  }
}

/// 搜索用户并生成邀请
class _InviteUserDialog extends StatefulWidget {
  const _InviteUserDialog({required this.groupId});

  final String groupId;

  @override
  State<_InviteUserDialog> createState() => _InviteUserDialogState();
}

class _InviteUserDialogState extends State<_InviteUserDialog> {
  final _keyword = TextEditingController();
  List<GroupUserOption> _users = <GroupUserOption>[];
  bool _searching = false;

  @override
  void initState() {
    super.initState();
    _keyword.addListener(_onChanged);
  }

  @override
  void dispose() {
    _keyword.removeListener(_onChanged);
    _keyword.dispose();
    super.dispose();
  }

  Future<void> _onChanged() async {
    final kw = _keyword.text.trim();
    if (kw.isEmpty) {
      setState(() => _users = <GroupUserOption>[]);
      return;
    }
    setState(() => _searching = true);
    try {
      final list =
          await context.read<LifeProvider>().searchUsers(kw, widget.groupId);
      if (mounted && kw == _keyword.text.trim()) setState(() => _users = list);
    } catch (_) {
      // 搜索失败保留空列表
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  Future<void> _pick(GroupUserOption u) async {
    try {
      final invite = await context.read<LifeProvider>()
          .createInvite(widget.groupId, u.userId);
      if (!mounted) return;
      Navigator.of(context).pop(invite);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('邀请失败：${apiErrorMessage(e)}')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return AlertDialog(
      title: const Text('邀请成员', style: TextStyle(fontSize: 16)),
      contentPadding: const EdgeInsets.fromLTRB(20, 16, 20, 0),
      content: SizedBox(
        width: double.maxFinite,
        height: 340,
        child: Column(
          children: [
            TextField(
              controller: _keyword,
              autofocus: true,
              style: const TextStyle(fontSize: 14),
              decoration: InputDecoration(
                isDense: true,
                border: const OutlineInputBorder(),
                hintText: '输入用户名或姓名搜索',
                suffixIcon: _searching
                    ? const Padding(
                        padding: EdgeInsets.all(10),
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.search_rounded, size: 18),
              ),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: _keyword.text.trim().isEmpty
                  ? Center(
                      child: Text('输入关键词后点击用户生成定向邀请',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                              fontSize: 12.5,
                              color: scheme.onSurfaceVariant)),
                    )
                  : (!_searching && _users.isEmpty)
                      ? Center(
                          child: Text('没有找到可邀请的用户（可能已是成员）',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                  fontSize: 12.5,
                                  color: scheme.onSurfaceVariant)),
                        )
                      : ListView.builder(
                          itemCount: _users.length,
                          itemBuilder: (_, i) {
                            final u = _users[i];
                            return ListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              leading: CircleAvatar(
                                radius: 16,
                                backgroundColor:
                                    scheme.primary.withValues(alpha: 0.12),
                                child: Text(
                                    (u.name.isNotEmpty ? u.name : u.username)
                                        .characters
                                        .first,
                                    style: TextStyle(
                                        fontSize: 13,
                                        color: scheme.primary)),
                              ),
                              title: Text(
                                  u.name.isNotEmpty ? u.name : u.username,
                                  style: const TextStyle(fontSize: 13.5)),
                              subtitle: Text('@${u.username}',
                                  style: TextStyle(
                                      fontSize: 11.5,
                                      color: scheme.onSurfaceVariant)),
                              trailing: const Icon(Icons.add_rounded, size: 18),
                              onTap: () => _pick(u),
                            );
                          },
                        ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('取消')),
      ],
    );
  }
}
