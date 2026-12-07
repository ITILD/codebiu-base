import 'package:flutter/material.dart';

import '../types/agui.dart';

/// 交互卡片：澄清(clarify 单选/多选/自由输入) / 知识缺口补充(knowledge_gap 三动作)
///
/// 与 Web 端 InteractiveCard.vue 行为一致：
/// - clarify 提交值 = 所选选项 label + 自由文本以「；」拼接；可跳过(skip)
/// - knowledge_gap 的 supplement / rephrase 必须填写文本；answer_directly 直接续跑
/// - 已响应后折叠为紧凑态，仅展示响应摘要
class InteractionCard extends StatefulWidget {
  const InteractionCard({
    super.key,
    required this.interaction,
    required this.onRespond,
    this.disabled = false,
  });

  final MessageInteraction interaction;
  final ValueChanged<InteractionResponsePayload> onRespond;

  /// 生成中（禁止再次提交）
  final bool disabled;

  @override
  State<InteractionCard> createState() => _InteractionCardState();
}

class _InteractionCardState extends State<InteractionCard> {
  final _text = TextEditingController();
  final Set<String> _selected = <String>{};

  MessageInteraction get _ia => widget.interaction;
  InteractionSpec get _spec => _ia.spec;

  @override
  void initState() {
    super.initState();
    _text.addListener(_changed);
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _text.removeListener(_changed);
    _text.dispose();
    super.dispose();
  }

  List<InteractionOption> get _chosenOptions =>
      _spec.options.where((o) => _selected.contains(o.value)).toList();

  /// clarify 提交值：所选 label + 自由文本以「；」拼接
  String get _clarifyValue {
    final parts = <String>[
      ..._chosenOptions.map((o) => o.label),
      if (_spec.allowText && _text.text.trim().isNotEmpty) _text.text.trim(),
    ];
    return parts.join('；');
  }

  bool get _canSubmitClarify => _clarifyValue.isNotEmpty;

  void _submit(String action, [String? value]) {
    widget.onRespond(InteractionResponsePayload(
      interactionId: _spec.interactionId,
      action: action,
      value: value,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    if (_ia.responded) return _respondedCard(context, scheme);
    final card = Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: scheme.outlineVariant.withValues(alpha: 0.6)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Icon(Icons.help_outline_rounded, size: 16, color: scheme.primary),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  _spec.title.isEmpty
                      ? (_spec.isKnowledgeGap ? '需要补充信息' : '请补充信息')
                      : _spec.title,
                  style: const TextStyle(
                      fontSize: 13.5, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          if (_spec.question.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(_spec.question,
                style: TextStyle(
                    fontSize: 13, height: 1.5, color: scheme.onSurface)),
          ],
          if (_spec.isKnowledgeGap)
            _knowledgeGapBody(scheme)
          else
            ..._clarifyBody(scheme),
        ],
      ),
    );
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: card,
    );
  }

  List<Widget> _clarifyBody(ColorScheme scheme) {
    final multiple = _spec.multiple;
    return [
      if (_spec.options.isNotEmpty) ...[
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final o in _spec.options)
              ChoiceChip(
                label: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(o.label, style: const TextStyle(fontSize: 12.5)),
                    if ((o.description ?? '').isNotEmpty)
                      Text(o.description!,
                          style: TextStyle(
                              fontSize: 10.5, color: scheme.onSurfaceVariant)),
                  ],
                ),
                selected: _selected.contains(o.value),
                onSelected: widget.disabled
                    ? null
                    : (v) => setState(() {
                          if (multiple) {
                            v ? _selected.add(o.value) : _selected.remove(o.value);
                          } else {
                            _selected
                              ..clear()
                              ..add(o.value);
                          }
                        }),
                visualDensity: VisualDensity.compact,
              ),
          ],
        ),
      ],
      if (_spec.allowText) ...[
        const SizedBox(height: 10),
        TextField(
          controller: _text,
          enabled: !widget.disabled,
          minLines: 1,
          maxLines: 3,
          style: const TextStyle(fontSize: 13),
          decoration: InputDecoration(
            isDense: true,
            border: const OutlineInputBorder(),
            hintText: _spec.textPlaceholder ?? '也可以直接输入你的回答…',
            hintStyle: TextStyle(fontSize: 12.5, color: scheme.onSurfaceVariant),
          ),
        ),
      ],
      const SizedBox(height: 10),
      Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          TextButton(
            onPressed: widget.disabled ? null : () => _submit('skip'),
            child: const Text('跳过', style: TextStyle(fontSize: 12.5)),
          ),
          const SizedBox(width: 6),
          FilledButton(
            style: FilledButton.styleFrom(
                minimumSize: const Size(72, 36),
                visualDensity: VisualDensity.compact),
            onPressed: widget.disabled || !_canSubmitClarify
                ? null
                : () => _submit('submit', _clarifyValue),
            child: const Text('提交', style: TextStyle(fontSize: 12.5)),
          ),
        ],
      ),
    ];
  }

  Widget _knowledgeGapBody(ColorScheme scheme) {
    final text = _text.text.trim();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        const SizedBox(height: 10),
        TextField(
          controller: _text,
          enabled: !widget.disabled,
          minLines: 2,
          maxLines: 4,
          style: const TextStyle(fontSize: 13),
          decoration: InputDecoration(
            isDense: true,
            border: const OutlineInputBorder(),
            hintText: _spec.textPlaceholder ?? '补充背景、关键术语或更具体的范围…',
            hintStyle: TextStyle(fontSize: 12.5, color: scheme.onSurfaceVariant),
          ),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          alignment: WrapAlignment.end,
          children: [
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 36),
                  visualDensity: VisualDensity.compact),
              onPressed: widget.disabled || text.isEmpty
                  ? null
                  : () => _submit('supplement', text),
              icon: const Icon(Icons.add_comment_outlined, size: 15),
              label: const Text('补充内容', style: TextStyle(fontSize: 12.5)),
            ),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 36),
                  visualDensity: VisualDensity.compact),
              onPressed: widget.disabled
                  ? null
                  : () => _submit('answer_directly'),
              icon: const Icon(Icons.bolt_outlined, size: 15),
              label: const Text('直接回答', style: TextStyle(fontSize: 12.5)),
            ),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 36),
                  visualDensity: VisualDensity.compact),
              onPressed: widget.disabled || text.isEmpty
                  ? null
                  : () => _submit('rephrase', text),
              icon: const Icon(Icons.manage_search_rounded, size: 15),
              label: const Text('换问法重检', style: TextStyle(fontSize: 12.5)),
            ),
          ],
        ),
      ],
    );
  }

  /// 已响应：折叠为紧凑态
  Widget _respondedCard(BuildContext context, ColorScheme scheme) {
    final response = _ia.response;
    final summary = response == null
        ? '已响应'
        : interactionDisplayText(response);
    return Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: scheme.onSurface.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          Icon(Icons.check_circle_outline_rounded,
              size: 15, color: scheme.onSurfaceVariant),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '${_spec.title.isEmpty ? '交互' : _spec.title}：$summary',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                  fontSize: 12, height: 1.4, color: scheme.onSurfaceVariant),
            ),
          ),
        ],
      ),
    );
  }
}
