import 'package:flutter/material.dart';

import '../types/life.dart';

/// 新建/编辑日程 底部弹层（个人 / 群组共享；隐秘内容仅本人可见）
class EventSheet extends StatefulWidget {
  const EventSheet({super.key, this.event, required this.initialDate});

  final ScheduleEvent? event;
  final String initialDate; // YYYY-MM-DD

  @override
  State<EventSheet> createState() => _EventSheetState();
}

/// 弹层返回的结果
class EventSheetResult {
  EventSheetResult({
    required this.title,
    required this.eventDate,
    this.startTime,
    this.endTime,
    this.note = '',
    this.isPrivate = false,
    this.delete = false,
  });

  final String title;
  final String eventDate;
  final String? startTime;
  final String? endTime;
  final String note;
  final bool isPrivate;
  final bool delete;
}

class _EventSheetState extends State<EventSheet> {
  late final TextEditingController _title;
  late final TextEditingController _note;
  late String _date;
  String? _start;
  String? _end;
  late bool _isPrivate;

  bool get _isEdit => widget.event != null;

  @override
  void initState() {
    super.initState();
    final e = widget.event;
    _title = TextEditingController(text: e?.title ?? '');
    _note = TextEditingController(text: e?.note ?? '');
    _date = widget.initialDate;
    _start = e?.startTime;
    _end = e?.endTime;
    _isPrivate = e?.isPrivate ?? false;
  }

  @override
  void dispose() {
    _title.dispose();
    _note.dispose();
    super.dispose();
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

  Future<void> _pickTime({required bool isStart}) async {
    final raw = isStart ? _start : _end;
    TimeOfDay initial = const TimeOfDay(hour: 9, minute: 0);
    if (raw != null) {
      final parts = raw.split(':');
      if (parts.length == 2) {
        final h = int.tryParse(parts[0]);
        final m = int.tryParse(parts[1]);
        if (h != null && m != null) initial = TimeOfDay(hour: h, minute: m);
      }
    }
    final picked = await showTimePicker(context: context, initialTime: initial);
    if (picked == null || !mounted) return;
    final label =
        '${picked.hour.toString().padLeft(2, '0')}:${picked.minute.toString().padLeft(2, '0')}';
    setState(() {
      if (isStart) {
        _start = label;
      } else {
        _end = label;
      }
    });
  }

  void _submit({bool delete = false}) {
    if (delete) {
      Navigator.of(context).pop(EventSheetResult(
          title: '', eventDate: _date, delete: true));
      return;
    }
    final title = _title.text.trim();
    if (title.isEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请填写标题')));
      return;
    }
    if (_start != null && _end != null && _end!.compareTo(_start!) <= 0) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('结束时间需晚于开始时间')));
      return;
    }
    Navigator.of(context).pop(EventSheetResult(
      title: title,
      eventDate: _date,
      startTime: _start,
      endTime: _end,
      note: _note.text.trim(),
      isPrivate: _isPrivate,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return Padding(
      padding: EdgeInsets.only(
          bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(_isEdit ? '编辑日程' : '新建日程',
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 14),
            OutlinedButton.icon(
              onPressed: _pickDate,
              icon: const Icon(Icons.calendar_today_rounded, size: 16),
              label: Text(_date, style: const TextStyle(fontSize: 13)),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _title,
              autofocus: !_isEdit,
              decoration: const InputDecoration(
                labelText: '标题',
                hintText: '如: 周会 / 交报告',
                isDense: true,
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => _pickTime(isStart: true),
                    child: Text(_start ?? '开始时间',
                        style: TextStyle(
                            fontSize: 13,
                            color: _start == null
                                ? scheme.onSurfaceVariant
                                : null)),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  child: Text('至', style: TextStyle(color: scheme.onSurfaceVariant)),
                ),
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => _pickTime(isStart: false),
                    child: Text(_end ?? '结束时间',
                        style: TextStyle(
                            fontSize: 13,
                            color: _end == null
                                ? scheme.onSurfaceVariant
                                : null)),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _note,
              maxLines: 3,
              decoration: const InputDecoration(
                labelText: '备注(可选)',
                isDense: true,
                border: OutlineInputBorder(),
              ),
            ),
            SwitchListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: const Text('隐秘', style: TextStyle(fontSize: 13)),
              subtitle: Text('仅自己可见，不进入群组共享',
                  style: TextStyle(
                      fontSize: 11.5, color: scheme.onSurfaceVariant)),
              value: _isPrivate,
              onChanged: (v) => setState(() => _isPrivate = v),
            ),
            const SizedBox(height: 12),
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
                    child: const Text('保存'),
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
