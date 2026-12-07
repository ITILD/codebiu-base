import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../life/providers/life_provider.dart';
import '../../life/types/life.dart';

/// 宝宝起名信息收集向导（对话页空态；与 Web BabyNameForm.vue 三步流程一致）
///
/// 提交前先由后端代码严格推算命理数据（/life/baby-name/chart），
/// 再连同需求拼成普通文本消息发给 `baby_name_agent`。
class BabyNameForm extends StatefulWidget {
  const BabyNameForm({
    super.key,
    required this.onSubmit,
    this.onClose,
  });

  final ValueChanged<String> onSubmit;
  final VoidCallback? onClose;

  @override
  State<BabyNameForm> createState() => _BabyNameFormState();
}

/// 时辰 → 代表时刻(24 小时制；子时 23:00 按传统归次日子时，后端已处理)
const _kShichen = <(String, String)>[
  ('子时 23:00-00:59', '23:00'),
  ('丑时 01:00-02:59', '01:00'),
  ('寅时 03:00-04:59', '03:00'),
  ('卯时 05:00-06:59', '05:00'),
  ('辰时 07:00-08:59', '07:00'),
  ('巳时 09:00-10:59', '09:00'),
  ('午时 11:00-12:59', '12:00'),
  ('未时 13:00-14:59', '13:00'),
  ('申时 15:00-16:59', '15:00'),
  ('酉时 17:00-18:59', '17:00'),
  ('戌时 19:00-20:59', '19:00'),
  ('亥时 21:00-22:59', '21:00'),
];

/// 目录接口不可用时的兜底(与后端 folklore 同源，保证表单始终可提交)
const _kFallbackCatalog = <BabyNameReference>[
  BabyNameReference(
      key: 'wuxing',
      label: '五行八字',
      icon: '☯',
      desc: '生辰干支四柱推算五行强弱与喜用神'),
  BabyNameReference(
      key: 'sancai',
      label: '三才五格',
      icon: '☰',
      desc: '康熙笔画五格数理与三才配置'),
  BabyNameReference(
      key: 'zodiac',
      label: '生肖',
      icon: '🧧',
      desc: '按立春分界推算生肖与宜用字形'),
  BabyNameReference(
      key: 'constellation',
      label: '星座',
      icon: '✦',
      desc: '公历日期严格划分十二星座'),
  BabyNameReference(
      key: 'tarot', label: '塔罗牌', icon: '🃏', desc: '生命灵数推算生命塔罗牌寓意'),
  BabyNameReference(
      key: 'buddhism', label: '佛教', icon: '☸', desc: '按生肖取本命佛与禅意用字'),
  BabyNameReference(
      key: 'taoism', label: '道教', icon: '☯', desc: '按年柱取本命太岁与道家意趣'),
  BabyNameReference(
      key: 'christian', label: '基督', icon: '✝', desc: '按出生季节取圣经意象'),
];

class _BabyNameFormState extends State<BabyNameForm> {
  static const _steps = ['基本信息', '偏好设置', '确认发送'];
  static const _stepPrompts = [
    '先告诉我宝宝的基本信息吧，带 * 的为必填。',
    '想看哪些民俗参考？我会用后端代码严格推算，再由 AI 负责起名与解读。',
    '确认一下信息，没问题就开始起名。',
  ];

  int _step = 0;
  final _surname = TextEditingController();
  final _extra = TextEditingController();
  String _gender = '女';
  String _birthDate = '';
  String _birthTime = 'none';
  String _nameLength = 'double';
  final Set<String> _refs = {'wuxing', 'zodiac', 'sancai', 'constellation'};
  int _count = 20;
  bool _wantNickname = false;
  List<BabyNameReference> _catalog = _kFallbackCatalog;
  bool _computing = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      try {
        final list = await context.read<LifeProvider>().babyNameCatalog();
        if (list.isNotEmpty && mounted) setState(() => _catalog = list);
      } catch (_) {
        // 接口不可用时保留兜底目录，不阻断起名
      }
    });
  }

  @override
  void dispose() {
    _surname.dispose();
    _extra.dispose();
    super.dispose();
  }

  bool get _canNext => _surname.text.trim().isNotEmpty && _birthDate.isNotEmpty;
  bool get _allSelected => _catalog.every((r) => _refs.contains(r.key));

  String get _timeLabel => _birthTime == 'none'
      ? '不确定(时柱按午时估算)'
      : (_kShichen.firstWhere((t) => t.$2 == _birthTime, orElse: () => ('', '')).$1);

  String get _lengthLabel => switch (_nameLength) {
        'single' => '单字名',
        'double' => '双字名',
        _ => '不限',
      };

  List<String> get _selectedRefLabels => _catalog
      .where((r) => _refs.contains(r.key))
      .map((r) => r.label)
      .toList();

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final initial = DateTime.tryParse(_birthDate) ?? DateTime(now.year, now.month, 1);
    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(1990),
      lastDate: now,
    );
    if (picked == null || !mounted) return;
    setState(() => _birthDate =
        '${picked.year}-${picked.month.toString().padLeft(2, '0')}-${picked.day.toString().padLeft(2, '0')}');
  }

  /// 严格推算：先由后端代码算出命理数据，再连同需求一起发给智能体
  Future<void> _submit() async {
    if (!_canNext || _computing) return;
    setState(() => _computing = true);
    final provider = context.read<LifeProvider>();
    final surname = _surname.text.trim();
    final birthTime = _birthTime == 'none' ? '' : _birthTime;
    final refs = _refs.isNotEmpty
        ? _refs.toList()
        : const ['wuxing', 'zodiac', 'sancai', 'constellation'];
    var chartText = '';
    try {
      final result = await provider.computeBabyNameChart(
        surname: surname,
        gender: _gender,
        birthDate: _birthDate,
        birthTime: birthTime,
        references: refs,
      );
      chartText = result;
    } catch (_) {
      // 推算接口失败时降级：由智能体调用同一套 Skill 取数(仍非模型猜测)
    }
    if (!mounted) return;
    setState(() => _computing = false);

    final lines = <String>[
      '请帮我给宝宝起名，信息如下：',
      '- 姓氏：$surname',
      '- 性别：$_gender',
      '- 公历出生日期：$_birthDate',
      '- 出生时间：${birthTime.isEmpty ? '不确定，可按午时估算' : '$_timeLabel（$birthTime）'}',
      '- 名字字数：$_lengthLabel',
      '- 候选数量：$_count 个',
      '- 民俗参考：${_selectedRefLabels.join('、')}',
      '- 同步推荐小名：${_wantNickname ? '需要（5 个）' : '不需要'}',
    ];
    if (_extra.text.trim().isNotEmpty) lines.add('- 补充要求：${_extra.text.trim()}');
    if (chartText.isNotEmpty) {
      lines.addAll([
        '',
        '【代码严格推算结果（后端规则引擎计算，请直接采用，勿自行推算或改写）】',
        chartText,
      ]);
    }
    widget.onSubmit(lines.join('\n'));
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.fromLTRB(14, 6, 14, 14),
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: scheme.outlineVariant.withValues(alpha: 0.7)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Icon(Icons.auto_awesome_rounded, size: 16, color: scheme.primary),
              const SizedBox(width: 6),
              const Expanded(
                child: Text('宝宝起名助手',
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700)),
              ),
              if (widget.onClose != null)
                IconButton(
                  visualDensity: VisualDensity.compact,
                  tooltip: '收起',
                  onPressed: widget.onClose,
                  icon: Icon(Icons.close_rounded,
                      size: 17, color: scheme.onSurfaceVariant),
                ),
            ],
          ),
          const SizedBox(height: 4),
          Text(_stepPrompts[_step],
              style: TextStyle(
                  fontSize: 12.5, height: 1.5, color: scheme.onSurfaceVariant)),
          const SizedBox(height: 12),
          // 步骤指示
          Row(
            children: [
              for (var i = 0; i < _steps.length; i++) ...[
                if (i > 0)
                  Expanded(
                    child: Container(
                      height: 2,
                      margin: const EdgeInsets.symmetric(horizontal: 6),
                      color: i <= _step
                          ? scheme.primary
                          : scheme.outlineVariant.withValues(alpha: 0.5),
                    ),
                  ),
                _StepDot(index: i + 1, label: _steps[i], active: i == _step),
              ],
            ],
          ),
          const SizedBox(height: 14),
          if (_step == 0) _stepBasic(scheme),
          if (_step == 1) _stepPreference(scheme),
          if (_step == 2) _stepConfirm(scheme),
          const SizedBox(height: 14),
          Row(
            children: [
              if (_step > 0)
                OutlinedButton(
                  onPressed: _computing ? null : () => setState(() => _step--),
                  child: const Text('上一步', style: TextStyle(fontSize: 13)),
                ),
              const Spacer(),
              if (_step < _steps.length - 1)
                FilledButton(
                  onPressed: _canNext
                      ? () => setState(() => _step++)
                      : null,
                  child: const Text('下一步', style: TextStyle(fontSize: 13)),
                )
              else
                FilledButton.icon(
                  onPressed: !_canNext || _computing ? null : _submit,
                  icon: _computing
                      ? const SizedBox(
                          width: 14,
                          height: 14,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.auto_fix_high_rounded, size: 16),
                  label: Text(_computing ? '推算中…' : '开始起名',
                      style: const TextStyle(fontSize: 13)),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _stepBasic(ColorScheme scheme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('姓氏 *', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        TextField(
          controller: _surname,
          maxLength: 2,
          style: const TextStyle(fontSize: 14),
          decoration: const InputDecoration(
            isDense: true,
            border: OutlineInputBorder(),
            hintText: '如：李 / 欧阳',
            counterText: '',
          ),
          onChanged: (_) => setState(() {}),
        ),
        const SizedBox(height: 12),
        const Text('性别', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(value: '男', label: Text('男孩')),
            ButtonSegment(value: '女', label: Text('女孩')),
          ],
          selected: {_gender},
          showSelectedIcon: false,
          onSelectionChanged: (s) => setState(() => _gender = s.first),
        ),
        const SizedBox(height: 12),
        const Text('出生日期 *（公历）',
            style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        OutlinedButton.icon(
          onPressed: _pickDate,
          icon: const Icon(Icons.calendar_today_rounded, size: 16),
          label: Text(_birthDate.isEmpty ? '选择日期' : _birthDate,
              style: const TextStyle(fontSize: 13)),
        ),
        const SizedBox(height: 12),
        const Text('出生时间', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        DropdownButtonFormField<String>(
          initialValue: _birthTime,
          isDense: true,
          decoration: const InputDecoration(
              isDense: true, border: OutlineInputBorder()),
          style: TextStyle(fontSize: 13, color: scheme.onSurface),
          items: [
            const DropdownMenuItem(value: 'none', child: Text('不确定(按午时估算)')),
            for (final (label, value) in _kShichen)
              DropdownMenuItem(value: value, child: Text(label)),
          ],
          onChanged: (v) => setState(() => _birthTime = v ?? 'none'),
        ),
      ],
    );
  }

  Widget _stepPreference(ColorScheme scheme) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('名字字数', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(value: 'single', label: Text('单字名')),
            ButtonSegment(value: 'double', label: Text('双字名')),
            ButtonSegment(value: 'any', label: Text('不限')),
          ],
          selected: {_nameLength},
          showSelectedIcon: false,
          onSelectionChanged: (s) => setState(() => _nameLength = s.first),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            const Expanded(
              child: Text('民俗参考', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            ),
            TextButton(
              style: TextButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  minimumSize: const Size(0, 30)),
              onPressed: () => setState(() {
                if (_allSelected) {
                  _refs.clear();
                } else {
                  _refs
                    ..clear()
                    ..addAll(_catalog.map((r) => r.key));
                }
              }),
              child: Text(_allSelected ? '清空' : '全选',
                  style: const TextStyle(fontSize: 12)),
            ),
          ],
        ),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final r in _catalog)
              FilterChip(
                label: Text('${r.icon} ${r.label}',
                    style: const TextStyle(fontSize: 12)),
                selected: _refs.contains(r.key),
                onSelected: (v) => setState(() {
                  v ? _refs.add(r.key) : _refs.remove(r.key);
                }),
                visualDensity: VisualDensity.compact,
              ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            const Expanded(
              child: Text('候选数量', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            ),
            SegmentedButton<int>(
              segments: const [
                ButtonSegment(value: 5, label: Text('5')),
                ButtonSegment(value: 10, label: Text('10')),
                ButtonSegment(value: 20, label: Text('20')),
              ],
              selected: {_count},
              showSelectedIcon: false,
              onSelectionChanged: (s) => setState(() => _count = s.first),
            ),
          ],
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: const Text('同步推荐小名（5 个）', style: TextStyle(fontSize: 12.5)),
          value: _wantNickname,
          onChanged: (v) => setState(() => _wantNickname = v),
        ),
      ],
    );
  }

  Widget _stepConfirm(ColorScheme scheme) {
    final rows = <(String, String)>[
      ('姓氏', _surname.text.trim()),
      ('性别', _gender),
      ('出生日期', _birthDate),
      ('出生时间', _timeLabel),
      ('名字字数', _lengthLabel),
      ('候选数量', '$_count 个'),
      ('民俗参考', _selectedRefLabels.join('、')),
      ('同步小名', _wantNickname ? '需要(5 个)' : '不需要'),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(
            color: scheme.onSurface.withValues(alpha: 0.03),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Column(
            children: [
              for (var i = 0; i < rows.length; i++) ...[
                if (i > 0) const Divider(height: 12),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      width: 70,
                      child: Text(rows[i].$1,
                          style: TextStyle(
                              fontSize: 12,
                              color: scheme.onSurfaceVariant)),
                    ),
                    Expanded(
                      child: Text(rows[i].$2,
                          style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w500)),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 10),
        TextField(
          controller: _extra,
          maxLines: 2,
          style: const TextStyle(fontSize: 13),
          decoration: const InputDecoration(
            isDense: true,
            border: OutlineInputBorder(),
            hintText: '补充要求（可选）：避开的字、期望的寓意、辈分字…',
            hintStyle: TextStyle(fontSize: 12.5),
          ),
        ),
      ],
    );
  }
}

class _StepDot extends StatelessWidget {
  const _StepDot(
      {required this.index, required this.label, required this.active});

  final int index;
  final String label;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 20,
          height: 20,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: active ? scheme.primary : scheme.onSurface.withValues(alpha: 0.08),
            shape: BoxShape.circle,
          ),
          child: Text('$index',
              style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: active ? scheme.onPrimary : scheme.onSurfaceVariant)),
        ),
        const SizedBox(width: 4),
        Text(label,
            style: TextStyle(
                fontSize: 11.5,
                fontWeight: active ? FontWeight.w600 : FontWeight.w400,
                color: active ? scheme.onSurface : scheme.onSurfaceVariant)),
      ],
    );
  }
}
