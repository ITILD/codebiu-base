import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../common/services/api_error.dart';
import '../providers/life_provider.dart';
import '../types/life.dart';
import 'life_home_page.dart';

/// 邀请落地页：预览邀请 → 接受 / 拒绝；已是成员直接进入群组
///
/// 对应 Web 端 `/life/join?token=xxx`。客户端内通过「输入邀请链接」或分享链接唤起。
class GroupInvitePage extends StatefulWidget {
  const GroupInvitePage({super.key, required this.token, this.onJoined});

  final String token;

  /// 加入成功后的回调（返回群组 ID）；为空则直接打开生活三件套并定位到该群组
  final ValueChanged<String>? onJoined;

  /// 从粘贴文本中提取邀请令牌：支持完整链接 / `token=xxx` / 纯令牌
  static String? tokenFromText(String text) {
    final t = text.trim();
    if (t.isEmpty) return null;
    final uri = Uri.tryParse(t);
    final fromUri = uri?.queryParameters['token'];
    if (fromUri != null && fromUri.isNotEmpty) return fromUri;
    final m = RegExp(r'[?&]token=([A-Za-z0-9_-]{6,})').firstMatch(t);
    if (m != null) return m.group(1);
    if (RegExp(r'^[A-Za-z0-9_-]{6,}$').hasMatch(t)) return t;
    return null;
  }

  @override
  State<GroupInvitePage> createState() => _GroupInvitePageState();
}

class _GroupInvitePageState extends State<GroupInvitePage> {
  InvitePreview? _preview;
  String? _error;
  bool _loading = true;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final p = await context.read<LifeProvider>().previewInvite(widget.token);
      if (!mounted) return;
      setState(() => _preview = p);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = apiErrorMessage(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _accept() async {
    final p = _preview;
    if (p == null || _busy) return;
    setState(() => _busy = true);
    try {
      final group = await context.read<LifeProvider>().acceptInvite(widget.token);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('已加入「${group.name}」')));
      _enter(group.id);
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('加入失败：${apiErrorMessage(e)}')));
    }
  }

  Future<void> _decline() async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await context.read<LifeProvider>().declineInvite(widget.token);
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('已拒绝邀请')));
      Navigator.of(context).pop();
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('操作失败：${apiErrorMessage(e)}')));
    }
  }

  void _enter(String groupId) {
    final cb = widget.onJoined;
    if (cb != null) {
      cb(groupId);
      Navigator.of(context).pop();
      return;
    }
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute<void>(
          builder: (_) => LifeHomePage(initialGroupId: groupId)),
      (route) => route.isFirst,
    );
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('群组邀请')),
      body: _loading
          ? const Center(child: CircularProgressIndicator(strokeWidth: 2.4))
          : _error != null
              ? _StateView(
                  icon: Icons.link_off_rounded,
                  color: scheme.error,
                  title: '无法打开邀请',
                  desc: _error!,
                  actions: [
                    OutlinedButton(
                        onPressed: _load, child: const Text('重试')),
                    TextButton(
                        onPressed: () => Navigator.of(context).pop(),
                        child: const Text('返回')),
                  ],
                )
              : _buildPreview(context, _preview!),
    );
  }

  Widget _buildPreview(BuildContext context, InvitePreview p) {
    final scheme = Theme.of(context).colorScheme;
    final modules = p.modules
        .map((m) => const {
              'blog': '博客',
              'schedule': '日程',
              'account': '记账',
            }[m] ??
            m)
        .toList();
    final alreadyMember = p.alreadyMember;
    final canJoin = p.canJoin;
    final blocked = !alreadyMember && !canJoin;

    String blockedDesc;
    if (p.expired) {
      blockedDesc = '邀请已过期，请邀请人重新生成';
    } else if (p.status == 'declined') {
      blockedDesc = '你已拒绝过该邀请';
    } else if (p.status == 'revoked') {
      blockedDesc = '邀请已被撤销';
    } else if (p.status == 'accepted') {
      blockedDesc = '邀请已处理';
    } else if (!p.isInvitee) {
      blockedDesc = '该邀请仅限被邀请人 ${p.inviteeName} 使用';
    } else {
      blockedDesc = p.message.isNotEmpty ? p.message : '当前无法加入该群组';
    }

    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        children: [
          const SizedBox(height: 12),
          CircleAvatar(
            radius: 40,
            backgroundColor: scheme.primary.withValues(alpha: 0.12),
            child: Icon(Icons.groups_rounded, size: 40, color: scheme.primary),
          ),
          const SizedBox(height: 16),
          Text(alreadyMember ? '你已是该群组成员' : '邀请你加入群组',
              style: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant)),
          const SizedBox(height: 6),
          Text(p.groupName,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.center,
            children: [
              _InfoChip(icon: Icons.person_rounded, text: '邀请人 ${p.inviterName}'),
              _InfoChip(icon: Icons.groups_rounded, text: '${p.memberCount} 位成员'),
              for (final m in modules) _InfoChip(icon: Icons.check_circle_rounded, text: m),
            ],
          ),
          const SizedBox(height: 22),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: scheme.onSurface.withValues(alpha: 0.03),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _kv('邀请对象', p.inviteeName.isEmpty ? '我' : p.inviteeName),
                const SizedBox(height: 6),
                _kv('共享内容', modules.isEmpty ? '（群主暂未开启共享模块）' : modules.join(' / ')),
                const SizedBox(height: 6),
                _kv('有效期至', _dateLabel(p.expiresAt)),
              ],
            ),
          ),
          const SizedBox(height: 24),
          if (alreadyMember)
            FilledButton.icon(
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(46)),
              onPressed: () => _enter(p.groupId),
              icon: const Icon(Icons.login_rounded, size: 18),
              label: const Text('进入群组', style: TextStyle(fontSize: 14)),
            )
          else if (blocked)
              ...[
                Text(blockedDesc,
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 13, color: scheme.error)),
                const SizedBox(height: 14),
                OutlinedButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: const Text('返回')),
              ]
            else ...[
              FilledButton.icon(
                style: FilledButton.styleFrom(
                    minimumSize: const Size.fromHeight(46)),
                onPressed: _busy ? null : _accept,
                icon: _busy
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.check_rounded, size: 18),
                label: const Text('接受邀请，加入群组', style: TextStyle(fontSize: 14)),
              ),
              const SizedBox(height: 8),
              TextButton(
                onPressed: _busy ? null : _decline,
                child: const Text('拒绝', style: TextStyle(fontSize: 13)),
              ),
            ],
          const SizedBox(height: 16),
          Text(
            '加入后：群主已开启模块的内容对你可见，你新写入该群组的内容也对成员可见；标记为「隐秘」的内容永远只属于自己。',
            textAlign: TextAlign.center,
            style: TextStyle(
                fontSize: 11.5,
                height: 1.6,
                color: scheme.onSurfaceVariant),
          ),
        ],
      ),
    );
  }

  Widget _kv(String k, String v) => Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 64,
            child: Text(k,
                style: TextStyle(
                    fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant)),
          ),
          Expanded(
            child: Text(v,
                style: const TextStyle(
                    fontSize: 12, fontWeight: FontWeight.w500)),
          ),
        ],
      );

  static String _dateLabel(DateTime? d) {
    if (d == null) return '-';
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')} '
        '${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';
  }
}

class _InfoChip extends StatelessWidget {
  const _InfoChip({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: scheme.surface,
        border: Border.all(color: scheme.outlineVariant),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: scheme.primary),
          const SizedBox(width: 4),
          Text(text, style: const TextStyle(fontSize: 12)),
        ],
      ),
    );
  }
}

class _StateView extends StatelessWidget {
  const _StateView({
    required this.icon,
    required this.color,
    required this.title,
    required this.desc,
    required this.actions,
  });

  final IconData icon;
  final Color color;
  final String title;
  final String desc;
  final List<Widget> actions;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 48, color: color),
            const SizedBox(height: 12),
            Text(title,
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(desc,
                textAlign: TextAlign.center,
                style: TextStyle(
                    fontSize: 13,
                    height: 1.5,
                    color: Theme.of(context).colorScheme.onSurfaceVariant)),
            const SizedBox(height: 18),
            ...actions,
          ],
        ),
      ),
    );
  }
}
