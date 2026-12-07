import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import '../widgets/event_sheet.dart';
import 'life_home_page.dart';

/// 日程页：月历 + 当日议程 + 新建日程（个人 / 共享群组）
class ScheduleTab extends StatefulWidget {
  const ScheduleTab({super.key});

  @override
  State<ScheduleTab> createState() => _ScheduleTabState();
}

class _ScheduleTabState extends State<ScheduleTab>
    with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  /// 月历当前展示的月份
  late DateTime _month;
  late String _selected;

  @override
  void initState() {
    super.initState();
    _month = DateTime.now();
    _selected = _dateKey(DateTime.now());
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<LifeProvider>().loadSchedule();
    });
  }

  String _dateKey(DateTime d) =>
      '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

  void _shiftMonth(int delta) {
    setState(() {
      _month = DateTime(_month.year, _month.month + delta);
      // 选中日跟随到该月 1 号，避免停留在其他月份
      _selected = _dateKey(DateTime(_month.year, _month.month, 1));
    });
  }

  Future<void> _openEvent([ScheduleEvent? event]) async {
    final provider = context.read<LifeProvider>();
    final result = await showModalBottomSheet<EventSheetResult>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => EventSheet(
        event: event,
        initialDate: event?.eventDate ?? _selected,
      ),
    );
    if (result == null || !mounted) return;
    try {
      if (result.delete) {
        await provider.deleteEvent(event!.id);
      } else {
        await provider.saveEvent(
          id: event?.id,
          title: result.title,
          eventDate: result.eventDate,
          startTime: result.startTime,
          endTime: result.endTime,
          note: result.note,
          isPrivate: result.isPrivate,
        );
      }
      if (mounted) {
        setState(() => _selected = result.eventDate);
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(result.delete ? '已删除' : '已保存')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('操作失败：$e')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final life = context.watch<LifeProvider>();
    final byDate = life.eventsByDate;
    final dayEvents = byDate[_selected] ?? const <ScheduleEvent>[];
    final shared = life.isShared;
    final moduleOff = shared && !life.moduleEnabled('schedule');

    return Scaffold(
      floatingActionButton: moduleOff
          ? null
          : FloatingActionButton.extended(
              onPressed: () => _openEvent(),
              icon: const Icon(Icons.add_rounded),
              label: Text(shared ? '新建群组日程' : '新建日程'),
            ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 96),
        children: [
          if (moduleOff)
            const ModuleDisabledHint(module: '日程')
          else ...[
          _MonthCalendar(
            month: _month,
            selected: _selected,
            eventsByDate: byDate,
            onPrev: () => _shiftMonth(-1),
            onNext: () => _shiftMonth(1),
            onSelect: (key) => setState(() => _selected = key),
          ),
          const SizedBox(height: 14),
          _AgendaCard(
            dateKey: _selected,
            events: dayEvents,
            loading: life.scheduleLoading,
            showOwner: shared,
            onEdit: _openEvent,
          ),
          ],
        ],
      ),
    );
  }
}

/// 自绘月历（无第三方依赖；日期格内圆点标记日程）
class _MonthCalendar extends StatelessWidget {
  const _MonthCalendar({
    required this.month,
    required this.selected,
    required this.eventsByDate,
    required this.onPrev,
    required this.onNext,
    required this.onSelect,
  });

  final DateTime month;
  final String selected;
  final Map<String, List<ScheduleEvent>> eventsByDate;
  final VoidCallback onPrev;
  final VoidCallback onNext;
  final void Function(String) onSelect;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final first = DateTime(month.year, month.month, 1);
    // 周一为一周起始（国内日历惯例）
    final leading = first.weekday - 1;
    final daysInMonth = DateTime(month.year, month.month + 1, 0).day;
    final today = _keyOf(DateTime.now());
    const weekdays = ['一', '二', '三', '四', '五', '六', '日'];

    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(10, 12, 10, 12),
        child: Column(
          children: [
            Row(
              children: [
                IconButton(
                  visualDensity: VisualDensity.compact,
                  onPressed: onPrev,
                  icon: const Icon(Icons.chevron_left_rounded, size: 22),
                ),
                Expanded(
                  child: Text(
                    '${month.year}年${month.month}月',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                        fontSize: 14, fontWeight: FontWeight.w600),
                  ),
                ),
                IconButton(
                  visualDensity: VisualDensity.compact,
                  onPressed: onNext,
                  icon: const Icon(Icons.chevron_right_rounded, size: 22),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Row(
              children: [
                for (final w in weekdays)
                  Expanded(
                    child: Center(
                      child: Text(w,
                          style: TextStyle(
                              fontSize: 11.5,
                              color: scheme.onSurfaceVariant)),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 2),
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: 42,
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 7,
                mainAxisExtent: 48,
              ),
              itemBuilder: (_, i) {
                final dayNum = i - leading + 1;
                if (dayNum < 1 || dayNum > daysInMonth) {
                  return const SizedBox.shrink();
                }
                final key = _keyOf(DateTime(month.year, month.month, dayNum));
                final dayEvents = eventsByDate[key] ?? const [];
                final isSelected = key == selected;
                final isToday = key == today;
                return InkWell(
                  borderRadius: BorderRadius.circular(10),
                  onTap: () => onSelect(key),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Container(
                        width: 28,
                        height: 28,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: isSelected
                              ? scheme.primary
                              : (isToday
                                  ? scheme.primary.withValues(alpha: 0.12)
                                  : Colors.transparent),
                        ),
                        child: Text(
                          '$dayNum',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight:
                                isSelected || isToday ? FontWeight.w600 : null,
                            color: isSelected
                                ? scheme.onPrimary
                                : scheme.onSurface,
                          ),
                        ),
                      ),
                      const SizedBox(height: 2),
                      SizedBox(
                        height: 4,
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            for (final _ in dayEvents.take(3))
                              Container(
                                width: 4,
                                height: 4,
                                margin: const EdgeInsets.symmetric(horizontal: 1),
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  color: scheme.primary,
                                ),
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
          ],
        ),
      ),
    );
  }

  String _keyOf(DateTime d) =>
      '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}

/// 当日议程卡
class _AgendaCard extends StatelessWidget {
  const _AgendaCard({
    required this.dateKey,
    required this.events,
    required this.loading,
    required this.onEdit,
    this.showOwner = false,
  });

  final String dateKey;
  final List<ScheduleEvent> events;
  final bool loading;
  final void Function(ScheduleEvent) onEdit;
  final bool showOwner;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final d = DateTime.tryParse(dateKey);
    const weekdays = ['一', '二', '三', '四', '五', '六', '日'];
    final title = d == null
        ? dateKey
        : '${d.month}月${d.day}日 周${weekdays[d.weekday - 1]}';
    final today = _todayKey();

    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(title,
                    style: const TextStyle(
                        fontSize: 14, fontWeight: FontWeight.w600)),
                const SizedBox(width: 8),
                if (dateKey == today)
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                    decoration: BoxDecoration(
                      color: scheme.primary.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text('今天',
                        style: TextStyle(
                            fontSize: 11,
                            color: scheme.primary,
                            fontWeight: FontWeight.w600)),
                  ),
                const Spacer(),
                Text('${events.length} 项',
                    style: TextStyle(
                        fontSize: 11.5, color: scheme.onSurfaceVariant)),
              ],
            ),
            const SizedBox(height: 8),
            if (loading && events.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 20),
                child: Center(child: CircularProgressIndicator(strokeWidth: 2.2)),
              )
            else if (events.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 18),
                child: Center(
                  child: Text('这天没有安排',
                      style: TextStyle(
                          fontSize: 12.5, color: scheme.onSurfaceVariant)),
                ),
              )
            else
              ...events.map((e) => Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(10),
                      onTap: () => onEdit(e),
                      child: Container(
                        padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                        decoration: BoxDecoration(
                          color: scheme.onSurface.withValues(alpha: 0.03),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            SizedBox(
                              width: 62,
                              child: Text(e.timeLabel,
                                  style: TextStyle(
                                      fontSize: 11.5,
                                      color: scheme.onSurfaceVariant)),
                            ),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Flexible(
                                        child: Text(e.title,
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                            style: const TextStyle(
                                                fontSize: 13.5,
                                                fontWeight: FontWeight.w500)),
                                      ),
                                      if (e.isPrivate) ...[
                                        const SizedBox(width: 6),
                                        Container(
                                          padding: const EdgeInsets.symmetric(
                                              horizontal: 6, vertical: 1),
                                          decoration: BoxDecoration(
                                            color: scheme.tertiary
                                                .withValues(alpha: 0.12),
                                            borderRadius:
                                                BorderRadius.circular(999),
                                          ),
                                          child: Text('隐秘',
                                              style: TextStyle(
                                                  fontSize: 10,
                                                  fontWeight: FontWeight.w600,
                                                  color: scheme.tertiary)),
                                        ),
                                      ],
                                    ],
                                  ),
                                  if ((e.ownerName ?? '').isNotEmpty && showOwner)
                                    Padding(
                                      padding: const EdgeInsets.only(top: 2),
                                      child: Text('@${e.ownerName}',
                                          style: TextStyle(
                                              fontSize: 11,
                                              color: scheme.onSurfaceVariant)),
                                    ),
                                  if (e.note.isNotEmpty)
                                    Padding(
                                      padding: const EdgeInsets.only(top: 2),
                                      child: Text(e.note,
                                          maxLines: 2,
                                          overflow: TextOverflow.ellipsis,
                                          style: TextStyle(
                                              fontSize: 11.5,
                                              color: scheme
                                                  .onSurfaceVariant)),
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  )),
          ],
        ),
      ),
    );
  }

  String _todayKey() {
    final d = DateTime.now();
    return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
  }
}
