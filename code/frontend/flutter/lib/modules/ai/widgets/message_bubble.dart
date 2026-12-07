import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../types/agui.dart';
import '../types/chat_message.dart';
import 'interaction_card.dart';

/// 助手消息气泡：过程区块(折叠) + 正文 + 引用溯源 + 交互卡片
class MessageBubble extends StatefulWidget {
  const MessageBubble({
    super.key,
    required this.message,
    required this.onRespond,
    this.onRetry,
    this.responding = false,
  });

  final ChatMessage message;
  final ValueChanged<InteractionResponsePayload> onRespond;
  final VoidCallback? onRetry;

  /// 生成中：交互卡片禁用
  final bool responding;

  @override
  State<MessageBubble> createState() => _MessageBubbleState();
}

class _MessageBubbleState extends State<MessageBubble> {
  bool _processExpanded = false;

  ChatMessage get m => widget.message;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final hasProcess = m.blocks.isNotEmpty;

    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 340),
        child: Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: GestureDetector(
            onLongPress: () {
              if (m.content.isEmpty) return;
              Clipboard.setData(ClipboardData(text: m.content));
              ScaffoldMessenger.of(context)
                ..hideCurrentSnackBar()
                ..showSnackBar(const SnackBar(content: Text('已复制到剪贴板')));
            },
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 10),
              decoration: BoxDecoration(
                color: scheme.surface,
                borderRadius: BorderRadius.circular(14).copyWith(
                  bottomLeft: const Radius.circular(4),
                ),
                border: Border.all(
                    color: scheme.outlineVariant.withValues(alpha: 0.6)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (hasProcess) ..._processSection(scheme),
                  if (m.content.isNotEmpty) _body(scheme),
                  if (m.content.isEmpty && m.streaming && m.error == null)
                    _thinkingRow(scheme),
                  if (m.interactions.isNotEmpty)
                    for (final ia in m.interactions)
                      InteractionCard(
                        interaction: ia,
                        onRespond: widget.onRespond,
                        disabled: widget.responding,
                      ),
                  if (m.error != null) _errorRow(scheme),
                  if (_references.isNotEmpty) _referencesRow(scheme),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  // ---------------- 过程区块 ----------------

  List<Widget> _processSection(ColorScheme scheme) {
    final thinkingCount =
        m.blocks.where((b) => b.streamEventType.contains('thinking')).length;
    final title = thinkingCount > 0 ? '已深度思考（推理过程）' : '执行过程';
    return [
      InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: () => setState(() => _processExpanded = !_processExpanded),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.psychology_alt_rounded,
                  size: 15, color: scheme.onSurfaceVariant),
              const SizedBox(width: 6),
              Text(title,
                  style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: scheme.onSurfaceVariant)),
              const SizedBox(width: 2),
              Text('${m.blocks.length} 步',
                  style: TextStyle(
                      fontSize: 11, color: scheme.onSurfaceVariant)),
              Icon(
                _processExpanded
                    ? Icons.keyboard_arrow_up_rounded
                    : Icons.keyboard_arrow_down_rounded,
                size: 16,
                color: scheme.onSurfaceVariant,
              ),
            ],
          ),
        ),
      ),
      if (_processExpanded)
        Container(
          margin: const EdgeInsets.only(top: 4, bottom: 6),
          padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
          decoration: BoxDecoration(
            color: scheme.onSurface.withValues(alpha: 0.03),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final b in m.blocks) _BlockView(block: b),
            ],
          ),
        ),
      if (m.content.isNotEmpty) const Divider(height: 16),
    ];
  }

  // ---------------- 正文 / 状态 ----------------

  Widget _thinkingRow(ColorScheme scheme) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            width: 14,
            height: 14,
            child: CircularProgressIndicator(strokeWidth: 2, color: scheme.primary),
          ),
          const SizedBox(width: 8),
          Text('思考中…',
              style: TextStyle(fontSize: 12.5, color: scheme.onSurfaceVariant)),
        ],
      );

  Widget _body(ColorScheme scheme) {
    final text = m.streaming ? '${m.content}▍' : m.content;
    return SelectableText(
      text,
      style: TextStyle(
          fontSize: 14, height: 1.55, color: scheme.onSurface),
    );
  }

  Widget _errorRow(ColorScheme scheme) => Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.warning_amber_rounded, size: 13, color: scheme.error),
            const SizedBox(width: 4),
            Flexible(
              child: Text(m.error ?? '',
                  style: TextStyle(fontSize: 11.5, color: scheme.error)),
            ),
            if (widget.onRetry != null) ...[
              const SizedBox(width: 8),
              GestureDetector(
                onTap: widget.onRetry,
                child: Text('重试',
                    style: TextStyle(
                        fontSize: 11.5,
                        color: scheme.primary,
                        fontWeight: FontWeight.w600)),
              ),
            ],
          ],
        ),
      );

  // ---------------- 引用溯源 ----------------

  List<Map<String, dynamic>> get _references => [
        ...m.references,
        ...m.webResults,
      ];

  Widget _referencesRow(ColorScheme scheme) {
    final refs = _references;
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Wrap(
        spacing: 6,
        runSpacing: 6,
        children: [
          for (var i = 0; i < refs.length && i < 8; i++)
            _ReferenceChip(index: i + 1, ref: refs[i]),
        ],
      ),
    );
  }
}

/// 过程区块视图：按类型渲染(进度/思考/检索/结论/任务清单/熔断/错误)
class _BlockView extends StatelessWidget {
  const _BlockView({required this.block});

  final MessageBlock block;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final type = block.streamEventType;
    final isError = type == StreamEventType.error;
    final isMasked = type == StreamEventType.skillMasked;
    final color = isError
        ? scheme.error
        : (isMasked ? scheme.tertiary : scheme.onSurfaceVariant);
    if (type == StreamEventType.agentPlan) return _PlanList(block: block);

    final refs = [...block.references, ...block.webResults];
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(
                isError
                    ? Icons.error_outline_rounded
                    : (type == StreamEventType.toolCall
                        ? Icons.manage_search_rounded
                        : (type == StreamEventType.status
                            ? Icons.sync_rounded
                            : Icons.psychology_alt_rounded)),
                size: 13,
                color: color,
              ),
              const SizedBox(width: 5),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${block.label}${block.nodeName.isNotEmpty ? ' · ${block.nodeName}' : ''}',
                      style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.w600,
                          color: color),
                    ),
                    if (block.content.isNotEmpty)
                      Text(
                        block.content.trim(),
                        maxLines: 6,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            fontSize: 11.5,
                            height: 1.5,
                            color: scheme.onSurfaceVariant),
                      ),
                    if (refs.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Wrap(
                          spacing: 6,
                          runSpacing: 4,
                          children: [
                            for (var i = 0; i < refs.length && i < 6; i++)
                              _ReferenceChip(
                                  index: i + 1,
                                  ref: refs[i],
                                  compact: true),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// 任务清单块(五拍协议)
class _PlanList extends StatelessWidget {
  const _PlanList({required this.block});

  final MessageBlock block;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final items = AgentPlanItem.listFrom(block.data?['items']);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.fact_check_outlined,
                  size: 13, color: scheme.primary),
              const SizedBox(width: 5),
              Text(block.content,
                  style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600,
                      color: scheme.onSurfaceVariant)),
            ],
          ),
          const SizedBox(height: 4),
          for (final it in items)
            Padding(
              padding: const EdgeInsets.only(left: 4, bottom: 3),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    it.done
                        ? Icons.check_circle_rounded
                        : (it.awaitingHuman
                            ? Icons.hourglass_top_rounded
                            : Icons.radio_button_unchecked_rounded),
                    size: 13,
                    color: it.done
                        ? scheme.primary
                        : scheme.onSurfaceVariant,
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(it.goal,
                            style: TextStyle(
                                fontSize: 12,
                                height: 1.4,
                                color: it.done
                                    ? scheme.onSurfaceVariant
                                    : scheme.onSurface)),
                        if ((it.lastReason ?? '').isNotEmpty && !it.done)
                          Text(it.lastReason!,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                  fontSize: 11,
                                  height: 1.4,
                                  color: scheme.error)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// 引用溯源胶囊：知识库文档名 / 联网结果标题(可点击打开)
class _ReferenceChip extends StatelessWidget {
  const _ReferenceChip({required this.index, required this.ref, this.compact = false});

  final int index;
  final Map<String, dynamic> ref;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final title = (ref['source'] ?? ref['title'] ?? '').toString();
    final url = (ref['url'] ?? '').toString();
    final label = title.length > 18 ? '${title.substring(0, 18)}…' : title;
    final chip = Container(
      padding: EdgeInsets.symmetric(
          horizontal: compact ? 7 : 8, vertical: compact ? 2.5 : 4),
      decoration: BoxDecoration(
        color: scheme.primary.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: scheme.primary.withValues(alpha: 0.2)),
      ),
      child: Text('[$index] $label',
          style: TextStyle(
              fontSize: compact ? 10.5 : 11,
              color: scheme.primary,
              fontWeight: FontWeight.w500)),
    );
    if (url.isEmpty) return chip;
    return GestureDetector(
      onTap: () => launchUrl(Uri.tryParse(url) ?? Uri(),
          mode: LaunchMode.externalApplication),
      child: chip,
    );
  }
}

/// 用户消息气泡
class UserBubble extends StatelessWidget {
  const UserBubble({super.key, required this.message});

  final ChatMessage message;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Align(
      alignment: Alignment.centerRight,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 320),
        child: Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: GestureDetector(
            onLongPress: () {
              if (message.content.isEmpty) return;
              Clipboard.setData(ClipboardData(text: message.content));
              ScaffoldMessenger.of(context)
                ..hideCurrentSnackBar()
                ..showSnackBar(const SnackBar(content: Text('已复制到剪贴板')));
            },
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 10),
              decoration: BoxDecoration(
                color: scheme.primary,
                borderRadius: BorderRadius.only(
                  topLeft: const Radius.circular(14),
                  topRight: const Radius.circular(14),
                  bottomRight: const Radius.circular(4),
                  bottomLeft: const Radius.circular(14),
                ),
              ),
              child: SelectableText(
                message.content,
                style: TextStyle(
                    fontSize: 14, height: 1.5, color: scheme.onPrimary),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
