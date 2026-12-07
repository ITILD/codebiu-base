import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../types/life.dart';

/// 记一笔 / 编辑记录 的底部弹层
///
/// 主流记账应用交互：类型切换 → 大号金额 → 类别宫格 → 日期/备注 → 保存。
class RecordSheet extends StatefulWidget {
  const RecordSheet({super.key, this.record});

  /// 传入则为编辑模式（附带删除入口）
  final AccountRecord? record;

  @override
  State<RecordSheet> createState() => _RecordSheetState();
}

/// 弹层返回的结果
class RecordSheetResult {
  RecordSheetResult({
    required this.kind,
    required this.category,
    required this.amount,
    required this.occurredDate,
    required this.note,
    this.isPrivate = false,
    this.delete = false,
  });

  final String kind;
  final String category;
  final double amount;
  final String occurredDate;
  final String note;
  final bool isPrivate;
  final bool delete;
}

/// 常用类别（与 Web 端同一调色板；收入类别默认归入收入段）
const List<String> _expenseCategories = [
  '餐饮', '交通', '购物', '娱乐', '居住', '医疗', '学习', '人情', '其他',
];
const List<String> _incomeCategories = ['工资', '理财', '副业', '其他'];

class _RecordSheetState extends State<RecordSheet> {
  late final TextEditingController _amount;
  late final TextEditingController _note;
  late String _kind;
  late String _category;
  late String _date;
  late bool _isPrivate;

  bool get _isEdit => widget.record != null;

  @override
  void initState() {
    super.initState();
    final r = widget.record;
    _kind = r?.kind ?? 'expense';
    _category = r?.category ?? '餐饮';
    _date = r?.occurredDate ?? _today();
    _isPrivate = r?.isPrivate ?? false;
    _amount = TextEditingController(
        text: r == null ? '' : r.amount.toStringAsFixed(2));
    _note = TextEditingController(text: r?.note ?? '');
  }

  String _today() {
    final d = DateTime.now();
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
  }

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  List<String> get _categories =>
      _kind == 'income' ? _incomeCategories : _expenseCategories;

  void _switchKind(String kind) {
    setState(() {
      _kind = kind;
      if (!_categories.contains(_category)) _category = _categories.first;
    });
  }

  void _submit({bool delete = false}) {
    if (delete) {
      Navigator.of(context).pop(RecordSheetResult(
        kind: _kind,
        category: _category,
        amount: 0,
        occurredDate: _date,
        note: '',
        delete: true,
      ));
      return;
    }
    final amount = double.tryParse(_amount.text.trim());
    if (amount == null || amount <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('请输入有效金额')));
      return;
    }
    Navigator.of(context).pop(RecordSheetResult(
      kind: _kind,
      category: _category,
      amount: amount,
      occurredDate: _date,
      note: _note.text.trim(),
      isPrivate: _isPrivate,
    ));
  }

  Future<void> _pickDate() async {
    final initial = DateTime.tryParse(_date) ?? DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (picked == null || !mounted) return;
    setState(() => _date =
        '${picked.year}-${picked.month.toString().padLeft(2, '0')}-${picked.day.toString().padLeft(2, '0')}');
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final categories = _categories;

    return Padding(
      padding: EdgeInsets.only(
          bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(_isEdit ? '编辑记录' : '记一笔',
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 14),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'expense', label: Text('支出')),
                ButtonSegment(value: 'income', label: Text('收入')),
              ],
              selected: {_kind},
              onSelectionChanged: (s) => _switchKind(s.first),
              showSelectedIcon: false,
            ),
            const SizedBox(height: 6),
            // 大号金额输入（记账主视觉焦点）
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child: Text('¥',
                      style:
                          TextStyle(fontSize: 26, fontWeight: FontWeight.w600)),
                ),
                Expanded(
                  child: TextField(
                    controller: _amount,
                    autofocus: !_isEdit,
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    inputFormatters: [
                      FilteringTextInputFormatter.allow(RegExp(r'[\d.]')),
                    ],
                    style: const TextStyle(
                        fontSize: 36,
                        fontWeight: FontWeight.w600,
                        letterSpacing: -0.5),
                    decoration: const InputDecoration(
                      hintText: '0.00',
                      border: InputBorder.none,
                      isDense: true,
                    ),
                  ),
                ),
              ],
            ),
            const Divider(height: 24),
            Text('类别',
                style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: scheme.onSurfaceVariant)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final c in categories)
                  ChoiceChip(
                    label: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 7,
                          height: 7,
                          decoration: BoxDecoration(
                            color: Color(categoryColor(c)),
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(c),
                      ],
                    ),
                    selected: _category == c,
                    onSelected: (_) => setState(() => _category = c),
                    visualDensity: VisualDensity.compact,
                  ),
              ],
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _pickDate,
                    icon: const Icon(Icons.calendar_today_rounded, size: 16),
                    label: Text(_date, style: const TextStyle(fontSize: 13)),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextField(
                    controller: _note,
                    decoration: const InputDecoration(
                      hintText: '备注(可选)',
                      isDense: true,
                      border: OutlineInputBorder(),
                    ),
                    style: const TextStyle(fontSize: 13),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            SwitchListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: const Text('隐秘', style: TextStyle(fontSize: 13)),
              subtitle: Text('仅自己可见，不进入群组共享与统计',
                  style: TextStyle(
                      fontSize: 11.5, color: scheme.onSurfaceVariant)),
              value: _isPrivate,
              onChanged: (v) => setState(() => _isPrivate = v),
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                if (_isEdit) ...[
                  OutlinedButton.icon(
                    onPressed: () => _submit(delete: true),
                    style: OutlinedButton.styleFrom(
                        foregroundColor: scheme.error,
                        side: BorderSide(color: scheme.error)),
                    icon: const Icon(Icons.delete_outline_rounded, size: 18),
                    label: const Text('删除'),
                  ),
                  const SizedBox(width: 10),
                ],
                Expanded(
                  child: FilledButton(
                    onPressed: () => _submit(),
                    style: FilledButton.styleFrom(
                        minimumSize: const Size.fromHeight(44)),
                    child: Text(_isEdit ? '保存' : '记一笔'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
