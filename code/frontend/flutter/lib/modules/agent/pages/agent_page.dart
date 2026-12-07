import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/agent_service.dart';
import '../providers/agent_provider.dart';
import 'prompt_list.dart';

/// 智能体编排：智能体（列表 / 新建 / 编辑 / 去对话）+ 提示词库
///
/// 「去对话」以 `Navigator.pop(agentId)` 返回给调用方（对话页），由其新建并锁定该智能体。
class AgentPage extends StatefulWidget {
  const AgentPage({super.key});

  @override
  State<AgentPage> createState() => _AgentPageState();
}

class _AgentPageState extends State<AgentPage>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 2, vsync: this);

  @override
  void initState() {
    super.initState();
    _tabs.addListener(() {
      // 首次切到提示词库页签时懒加载
      if (mounted && _tabs.index == 1) {
        final p = context.read<AgentProvider>();
        if (p.prompts.isEmpty && !p.promptsLoading) p.loadPrompts();
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<AgentProvider>().load();
    });
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  void _toast(String msg) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(msg)));
  }

  /// 内置对话智能体的默认运行参数（与 Web 端一致）
  static Map<String, dynamic> _defaultRunParams(String id) => id == 'builtin_thinking'
      ? {'think_level': 'low', 'search_rounds': 2, 'max_loops': 4}
      : {'think_level': 'off', 'search_rounds': 1, 'max_loops': 2};

  static String _runModeKey(String id) => id == 'builtin_thinking' ? 'thinking' : 'fast';

  Future<void> _editSheet([AgentInfo? agent]) async {
    final name = TextEditingController(text: agent?.name ?? '');
    final desc = TextEditingController(text: agent?.description ?? '');
    final prompt = TextEditingController(text: agent?.defaultPrompt ?? '');
    final skills = <String>{...?agent?.skills};
    final projectIds = <String>{...?agent?.defaultProjectIds};
    var isPublic = agent?.isPublic ?? false;
    final provider = context.read<AgentProvider>();

    // 内置对话智能体的运行参数（思考档位 / 检索轮次 / 最大轮次）
    final runParams = Map<String, dynamic>.from(
        agent?.chatModes[_runModeKey(agent.id)] as Map? ?? _defaultRunParams(agent?.id ?? ''));
    final runModeKey = _runModeKey(agent?.id ?? '');

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) {
          final scheme = Theme.of(ctx).colorScheme;
          final isBuiltinChat = agent?.isBuiltinChat ?? false;
          return Padding(
            padding: EdgeInsets.only(
                left: 20, right: 20,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(agent == null ? '新建智能体' : '编辑智能体',
                      style: Theme.of(ctx)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 14),
                  TextField(
                    controller: name,
                    decoration: const InputDecoration(
                        labelText: '名称 *', hintText: '例如：翻译助手'),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: desc,
                    decoration: const InputDecoration(labelText: '描述'),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: prompt,
                    maxLines: 4,
                    minLines: 3,
                    decoration: const InputDecoration(
                      labelText: '系统提示词',
                      hintText: '设定助手的角色与回答风格',
                      alignLabelWithHint: true,
                    ),
                  ),
                  const SizedBox(height: 12),
                  // 知识库：选了 RAG 问答技能后生效
                  if (provider.projects.isNotEmpty) ...[
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('默认知识库（配合「知识库问答」技能）',
                          style: TextStyle(
                              fontSize: 12.5,
                              color: scheme.onSurfaceVariant)),
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final p in provider.projects)
                          FilterChip(
                            label: Text(p.name,
                                style: const TextStyle(fontSize: 12)),
                            selected: projectIds.contains(p.id),
                            onSelected: (v) => setSheet(() {
                              v ? projectIds.add(p.id) : projectIds.remove(p.id);
                            }),
                          ),
                      ],
                    ),
                    const SizedBox(height: 6),
                  ],
                  if (provider.skills.isNotEmpty) ...[
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('技能',
                          style: TextStyle(
                              fontSize: 12.5,
                              color: scheme.onSurfaceVariant)),
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final s in provider.skills)
                          FilterChip(
                            label: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(s.name,
                                    style: const TextStyle(fontSize: 12)),
                                if (_natureLabel(s.nature) != null) ...[
                                  const SizedBox(width: 5),
                                  _natureBadge(s.nature, scheme),
                                ],
                              ],
                            ),
                            selected: skills.contains(s.key),
                            onSelected: s.agentCallable
                                ? (v) => setSheet(() {
                                      v ? skills.add(s.key) : skills.remove(s.key);
                                    })
                                : null,
                          ),
                        // 存量旧短名（不含 "."）等注册表外的已存值：原样回显，可移除
                        for (final v in skills
                            .where((v) =>
                                !provider.skills.any((s) => s.key == v))
                            .toList())
                          InputChip(
                            label: Text(v, style: const TextStyle(fontSize: 12)),
                            onDeleted: () =>
                                setSheet(() => skills.remove(v)),
                          ),
                      ],
                    ),
                    const SizedBox(height: 6),
                  ],
                  SwitchListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: const Text('公开（所有人可用）',
                        style: TextStyle(fontSize: 13)),
                    value: isPublic,
                    onChanged: (v) => setSheet(() => isPublic = v),
                  ),
                  // 运行参数（仅内置对话智能体）
                  if (isBuiltinChat) ...[
                    const Divider(height: 24),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('运行参数（$runModeKey 档位）',
                          style: const TextStyle(
                              fontSize: 13, fontWeight: FontWeight.w600)),
                    ),
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('思考档位',
                          style: TextStyle(
                              fontSize: 12.5,
                              color: scheme.onSurfaceVariant)),
                    ),
                    const SizedBox(height: 6),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'off', label: Text('关闭')),
                        ButtonSegment(value: 'low', label: Text('低')),
                        ButtonSegment(value: 'high', label: Text('高')),
                      ],
                      selected: {runParams['think_level']?.toString() ?? 'off'},
                      showSelectedIcon: false,
                      onSelectionChanged: (s) =>
                          setSheet(() => runParams['think_level'] = s.first),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: _NumberField(
                            label: '检索轮次',
                            value: (runParams['search_rounds'] as num?)?.toInt() ?? 1,
                            min: 1,
                            max: 5,
                            onChanged: (v) =>
                                setSheet(() => runParams['search_rounds'] = v),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: _NumberField(
                            label: '最大轮次',
                            value: (runParams['max_loops'] as num?)?.toInt() ?? 2,
                            min: 1,
                            max: 10,
                            onChanged: (v) =>
                                setSheet(() => runParams['max_loops'] = v),
                          ),
                        ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: name.text.trim().isEmpty
                        ? null
                        : () => Navigator.of(ctx).pop(true),
                    child: Text(agent == null ? '创建' : '保存'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );

    if (ok != true) return;
    // 内置对话智能体：运行参数按档位写回 chat_modes，其余档位保持不变
    final chatModes = Map<String, dynamic>.from(agent?.chatModes ?? const {});
    if (agent != null && agent.isBuiltinChat) {
      chatModes[runModeKey] = {
        ...(chatModes[runModeKey] as Map? ?? const {}),
        ...runParams,
      };
    }
    final data = AgentInfo(
      id: agent?.id ?? '',
      name: name.text.trim(),
      description: desc.text.trim(),
      defaultPrompt: prompt.text.trim(),
      defaultProjectIds: projectIds.toList(),
      skills: skills.toList(),
      isPublic: isPublic,
      isBuiltin: agent?.isBuiltin ?? false,
      ownerUserId: agent?.ownerUserId,
      chatModes: chatModes,
    );
    final err = agent == null
        ? await provider.create(data)
        : await provider.update(agent.id, data);
    if (mounted) _toast(err ?? (agent == null ? '智能体已创建' : '已保存'));
  }

  Future<void> _confirmDelete(AgentInfo a) async {
    final scheme = Theme.of(context).colorScheme;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('删除智能体'),
        content: Text('将删除「${a.name}」。'),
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
      final err = await context.read<AgentProvider>().delete(a.id);
      if (mounted) _toast(err ?? '已删除');
    }
  }

  /// 去对话：返回智能体 ID 给对话页
  void _goChat(AgentInfo a) => Navigator.of(context).pop(a.id);

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AgentProvider>();

    return Scaffold(
      appBar: AppBar(
        title: const Text('智能体编排'),
        bottom: TabBar(
          controller: _tabs,
          tabs: const [
            Tab(text: '智能体'),
            Tab(text: '提示词库'),
          ],
        ),
      ),
      floatingActionButton: _tabs.index == 0
          ? FloatingActionButton.extended(
              heroTag: 'agent_create',
              onPressed: () => _editSheet(),
              icon: const Icon(Icons.add_rounded, size: 20),
              label: const Text('新建', style: TextStyle(fontSize: 13)),
            )
          : null,
      body: TabBarView(
        controller: _tabs,
        children: [
          _agentList(context, provider),
          const PromptList(),
        ],
      ),
    );
  }

  Widget _agentList(BuildContext context, AgentProvider provider) {
    final scheme = Theme.of(context).colorScheme;
    if (provider.loading && provider.agents.isEmpty) {
      return const Center(child: CircularProgressIndicator(strokeWidth: 2.4));
    }
    if (provider.error != null && provider.agents.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.cloud_off_rounded,
                size: 40, color: scheme.onSurfaceVariant),
            const SizedBox(height: 10),
            Text(provider.error!,
                style: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant)),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: () => context.read<AgentProvider>().load(),
              icon: const Icon(Icons.refresh_rounded, size: 16),
              label: const Text('重试', style: TextStyle(fontSize: 13)),
            ),
          ],
        ),
      );
    }
    if (provider.agents.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.auto_awesome_rounded,
                size: 42, color: scheme.onSurfaceVariant),
            const SizedBox(height: 12),
            const Text('还没有智能体', style: TextStyle(fontSize: 13.5)),
            const SizedBox(height: 6),
            Text('点击右下角创建你的专属助手',
                style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: () => context.read<AgentProvider>().load(),
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 96),
        itemCount: provider.agents.length,
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (_, i) {
          final a = provider.agents[i];
          return Card(
            child: Column(
              children: [
                ListTile(
                  leading: Container(
                    width: 38,
                    height: 38,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: scheme.primary.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(Icons.auto_awesome_rounded,
                        size: 19, color: scheme.primary),
                  ),
                  title: Row(
                    children: [
                      Flexible(
                        child: Text(a.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                                fontSize: 14.5, fontWeight: FontWeight.w600)),
                      ),
                      if (a.agentKind == 'job') ...[
                        const SizedBox(width: 6),
                        _tag(scheme, '任务', scheme.tertiary),
                      ],
                      if (a.isBuiltin) ...[
                        const SizedBox(width: 6),
                        _tag(scheme, '内置', scheme.onSurfaceVariant),
                      ] else if (a.isPublic) ...[
                        const SizedBox(width: 6),
                        _tag(scheme, '公开', scheme.primary),
                      ],
                    ],
                  ),
                  subtitle: Padding(
                    padding: const EdgeInsets.only(top: 3),
                    child: Text(
                      a.skills.isEmpty
                          ? (a.description ?? '—')
                          : '技能：${a.skills.map(provider.skillLabel).join(' / ')}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 11.5, color: scheme.onSurfaceVariant),
                    ),
                  ),
                  onTap: a.isBuiltin ? null : () => _editSheet(a),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 8, 8),
                  child: Row(
                    children: [
                      if (a.defaultProjectIds.isNotEmpty)
                        Expanded(
                          child: Text(
                              '知识库：${a.defaultProjectIds.map(provider.projectLabel).join('、')}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                  fontSize: 11,
                                  color: scheme.onSurfaceVariant)),
                        )
                      else
                        const Spacer(),
                      if (!a.isBuiltin)
                        TextButton.icon(
                          style: TextButton.styleFrom(
                              visualDensity: VisualDensity.compact,
                              foregroundColor: scheme.onSurfaceVariant),
                          onPressed: () => _editSheet(a),
                          icon: const Icon(Icons.edit_outlined, size: 15),
                          label: const Text('编辑', style: TextStyle(fontSize: 12)),
                        ),
                      if (!a.isBuiltin)
                        TextButton.icon(
                          style: TextButton.styleFrom(
                              visualDensity: VisualDensity.compact,
                              foregroundColor: scheme.error),
                          onPressed: () => _confirmDelete(a),
                          icon: const Icon(Icons.delete_outline_rounded, size: 15),
                          label: const Text('删除', style: TextStyle(fontSize: 12)),
                        ),
                      const Spacer(),
                      if (a.canChat)
                        FilledButton.tonalIcon(
                          style: FilledButton.styleFrom(
                              visualDensity: VisualDensity.compact,
                              minimumSize: const Size(0, 34)),
                          onPressed: () => _goChat(a),
                          icon: const Icon(Icons.chat_rounded, size: 15),
                          label:
                              const Text('去对话', style: TextStyle(fontSize: 12.5)),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _tag(ColorScheme scheme, String text, Color color) {
    return Container(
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

  /// 技能实现性质徽标文案：static=规则 / ai=模型 / hybrid=混合
  String? _natureLabel(String nature) => switch (nature) {
        'static' => '规则',
        'ai' => '模型',
        'hybrid' => '混合',
        _ => null,
      };

  Widget _natureBadge(String nature, ColorScheme scheme) {
    final label = _natureLabel(nature);
    if (label == null) return const SizedBox.shrink();
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
      decoration: BoxDecoration(
        color: scheme.onSurfaceVariant.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text(label,
          style: TextStyle(
              fontSize: 9.5,
              color: scheme.onSurfaceVariant,
              fontWeight: FontWeight.w600)),
    );
  }
}

/// 步进数值输入（检索轮次 / 最大轮次）
class _NumberField extends StatelessWidget {
  const _NumberField({
    required this.label,
    required this.value,
    required this.min,
    required this.max,
    required this.onChanged,
  });

  final String label;
  final int value;
  final int min;
  final int max;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) {
    return InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        isDense: true,
        border: const OutlineInputBorder(),
        contentPadding: const EdgeInsets.fromLTRB(12, 6, 4, 6),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text('$value', style: const TextStyle(fontSize: 14)),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                visualDensity: VisualDensity.compact,
                iconSize: 16,
                onPressed: value <= min ? null : () => onChanged(value - 1),
                icon: const Icon(Icons.remove_rounded),
              ),
              IconButton(
                visualDensity: VisualDensity.compact,
                iconSize: 16,
                onPressed: value >= max ? null : () => onChanged(value + 1),
                icon: const Icon(Icons.add_rounded),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
