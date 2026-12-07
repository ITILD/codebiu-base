import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../api/agent_service.dart';
import '../providers/agent_provider.dart';

/// 提示词库：我的 / 公开 两个范围，支持搜索、复制、新建、编辑、删除
class PromptList extends StatefulWidget {
  const PromptList({super.key});

  @override
  State<PromptList> createState() => _PromptListState();
}

class _PromptListState extends State<PromptList> {
  final _keyword = TextEditingController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        final p = context.read<AgentProvider>();
        if (p.prompts.isEmpty && !p.promptsLoading) p.loadPrompts();
      }
    });
  }

  @override
  void dispose() {
    _keyword.dispose();
    super.dispose();
  }

  void _toast(String msg) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _edit([AgentPrompt? prompt]) async {
    final name = TextEditingController(text: prompt?.name ?? '');
    final desc = TextEditingController(text: prompt?.description ?? '');
    final content = TextEditingController(text: prompt?.content ?? '');
    var isPublic = prompt?.isPublic ?? false;

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.only(
              left: 20, right: 20,
              bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(prompt == null ? '新建提示词' : '编辑提示词',
                    style: Theme.of(ctx)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w700)),
                const SizedBox(height: 14),
                TextField(
                  controller: name,
                  decoration: const InputDecoration(
                      labelText: '名称 *', hintText: '例如：周报整理助手'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: desc,
                  decoration: const InputDecoration(labelText: '描述'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: content,
                  minLines: 5,
                  maxLines: 10,
                  decoration: const InputDecoration(
                    labelText: '提示词正文 *',
                    hintText: '设定角色、任务、输出格式…',
                    alignLabelWithHint: true,
                  ),
                ),
                const SizedBox(height: 8),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('公开（所有人可见可引用）',
                      style: TextStyle(fontSize: 13)),
                  value: isPublic,
                  onChanged: (v) => setSheet(() => isPublic = v),
                ),
                const SizedBox(height: 8),
                FilledButton(
                  onPressed: (name.text.trim().isEmpty ||
                          content.text.trim().isEmpty)
                      ? null
                      : () => Navigator.of(ctx).pop(true),
                  child: Text(prompt == null ? '创建' : '保存'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (ok != true || !mounted) return;
    final data = AgentPrompt(
      id: prompt?.id ?? '',
      name: name.text.trim(),
      description: desc.text.trim(),
      content: content.text,
      isPublic: isPublic,
    );
    final err = await context.read<AgentProvider>().savePrompt(data);
    if (mounted) _toast(err ?? (prompt == null ? '提示词已创建' : '已保存'));
  }

  Future<void> _delete(AgentPrompt p) async {
    final scheme = Theme.of(context).colorScheme;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('删除提示词'),
        content: Text('将删除「${p.name}」。'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('取消')),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: scheme.error,
                minimumSize: const Size(64, 36)),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('删除'),
          ),
        ],
      ),
    );
    if (ok == true && mounted) {
      final err = await context.read<AgentProvider>().deletePrompt(p.id);
      if (mounted) _toast(err ?? '已删除');
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final provider = context.watch<AgentProvider>();

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 14, 6),
          child: Row(
            children: [
              Expanded(
                child: SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'mine', label: Text('我的')),
                    ButtonSegment(value: 'public', label: Text('公开')),
                  ],
                  selected: {provider.promptScope},
                  showSelectedIcon: false,
                  onSelectionChanged: (s) =>
                      context.read<AgentProvider>().loadPrompts(scope: s.first),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton.tonalIcon(
                style: FilledButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    minimumSize: const Size(0, 40)),
                onPressed: () => _edit(),
                icon: const Icon(Icons.add_rounded, size: 16),
                label: const Text('新建', style: TextStyle(fontSize: 12.5)),
              ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(14, 0, 14, 6),
          child: TextField(
            controller: _keyword,
            style: const TextStyle(fontSize: 13),
            decoration: InputDecoration(
              isDense: true,
              prefixIcon: const Icon(Icons.search_rounded, size: 18),
              hintText: '搜索名称 / 描述 / 正文',
              border: const OutlineInputBorder(),
              suffixIcon: _keyword.text.isEmpty
                  ? null
                  : IconButton(
                      icon: const Icon(Icons.clear_rounded, size: 16),
                      onPressed: () {
                        _keyword.clear();
                        context.read<AgentProvider>().loadPrompts(keyword: '');
                      },
                    ),
            ),
            onChanged: (v) =>
                context.read<AgentProvider>().loadPrompts(keyword: v.trim()),
            textInputAction: TextInputAction.search,
          ),
        ),
        Expanded(
          child: provider.promptsLoading && provider.prompts.isEmpty
              ? const Center(
                  child: CircularProgressIndicator(strokeWidth: 2.4))
              : provider.promptsError != null && provider.prompts.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.cloud_off_rounded,
                              size: 40, color: scheme.onSurfaceVariant),
                          const SizedBox(height: 10),
                          Text(provider.promptsError!,
                              style: TextStyle(
                                  fontSize: 13,
                                  color: scheme.onSurfaceVariant)),
                          const SizedBox(height: 12),
                          OutlinedButton.icon(
                            onPressed: () =>
                                context.read<AgentProvider>().loadPrompts(),
                            icon: const Icon(Icons.refresh_rounded, size: 16),
                            label: const Text('重试',
                                style: TextStyle(fontSize: 13)),
                          ),
                        ],
                      ),
                    )
                  : provider.prompts.isEmpty
                      ? Center(
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(Icons.tips_and_updates_outlined,
                                  size: 42, color: scheme.onSurfaceVariant),
                              const SizedBox(height: 12),
                              const Text('暂无提示词',
                                  style: TextStyle(fontSize: 13.5)),
                              const SizedBox(height: 6),
                              Text(provider.promptScope == 'mine'
                                  ? '把常用指令沉淀为模板，对话时一键复制'
                                  : '公开广场还没有提示词',
                                  style: TextStyle(
                                      fontSize: 12,
                                      color: scheme.onSurfaceVariant)),
                            ],
                          ),
                        )
                      : RefreshIndicator(
                          onRefresh: () =>
                              context.read<AgentProvider>().loadPrompts(),
                          child: ListView.separated(
                            padding: const EdgeInsets.fromLTRB(14, 4, 14, 24),
                            itemCount: provider.prompts.length,
                            separatorBuilder: (_, _) =>
                                const SizedBox(height: 8),
                            itemBuilder: (_, i) => _PromptCard(
                              prompt: provider.prompts[i],
                              onEdit: provider.prompts[i].isBuiltin
                                  ? null
                                  : () => _edit(provider.prompts[i]),
                              onDelete: provider.prompts[i].isBuiltin
                                  ? null
                                  : () => _delete(provider.prompts[i]),
                              onCopy: () {
                                Clipboard.setData(ClipboardData(
                                    text: provider.prompts[i].content));
                                _toast('提示词已复制');
                              },
                            ),
                          ),
                        ),
        ),
      ],
    );
  }
}

class _PromptCard extends StatelessWidget {
  const _PromptCard({
    required this.prompt,
    required this.onCopy,
    this.onEdit,
    this.onDelete,
  });

  final AgentPrompt prompt;
  final VoidCallback onCopy;
  final VoidCallback? onEdit;
  final VoidCallback? onDelete;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 8, 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(prompt.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 14, fontWeight: FontWeight.w600)),
                ),
                if (prompt.isBuiltin)
                  _chip(scheme, '内置', scheme.onSurfaceVariant)
                else if (prompt.isPublic)
                  _chip(scheme, '公开', scheme.primary),
              ],
            ),
            if (prompt.description.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 3),
                child: Text(prompt.description,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                        fontSize: 12, color: scheme.onSurfaceVariant)),
              ),
            const SizedBox(height: 6),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: scheme.onSurface.withValues(alpha: 0.03),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(prompt.content,
                  maxLines: 4,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                      fontSize: 12, height: 1.55, color: scheme.onSurface)),
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton.icon(
                  style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                  onPressed: onCopy,
                  icon: const Icon(Icons.copy_rounded, size: 15),
                  label: const Text('复制', style: TextStyle(fontSize: 12)),
                ),
                if (onEdit != null)
                  TextButton.icon(
                    style: TextButton.styleFrom(
                        visualDensity: VisualDensity.compact,
                        foregroundColor: scheme.onSurfaceVariant),
                    onPressed: onEdit,
                    icon: const Icon(Icons.edit_outlined, size: 15),
                    label: const Text('编辑', style: TextStyle(fontSize: 12)),
                  ),
                if (onDelete != null)
                  TextButton.icon(
                    style: TextButton.styleFrom(
                        visualDensity: VisualDensity.compact,
                        foregroundColor: scheme.error),
                    onPressed: onDelete,
                    icon: const Icon(Icons.delete_outline_rounded, size: 15),
                    label: const Text('删除', style: TextStyle(fontSize: 12)),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _chip(ColorScheme scheme, String text, Color color) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1.5),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.1),
          borderRadius: BorderRadius.circular(5),
        ),
        child: Text(text,
            style: TextStyle(
                fontSize: 10.5, color: color, fontWeight: FontWeight.w600)),
      );
}
