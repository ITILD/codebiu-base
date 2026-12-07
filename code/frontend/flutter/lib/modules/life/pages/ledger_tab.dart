import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import '../widgets/record_sheet.dart';
import 'life_home_page.dart';

/// 记账页：月度概览 + 成员分摊(群组) + 支出分类 + 按日流水 + 悬浮记一笔
class LedgerTab extends StatefulWidget {
  const LedgerTab({super.key});

  @override
  State<LedgerTab> createState() => _LedgerTabState();
}

class _LedgerTabState extends State<LedgerTab>
    with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<LifeProvider>().loadLedger();
    });
  }

  Future<void> _refresh() => context.read<LifeProvider>().loadLedger();

  Future<void> _openRecord([AccountRecord? record]) async {
    final provider = context.read<LifeProvider>();
    final result = await showModalBottomSheet<RecordSheetResult>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => RecordSheet(record: record),
    );
    if (result == null || !mounted) return;
    try {
      if (result.delete) {
        await provider.deleteRecord(record!.id);
      } else {
        await provider.saveRecord(
          id: record?.id,
          kind: result.kind,
          category: result.category,
          amount: result.amount,
          occurredDate: result.occurredDate,
          note: result.note,
          isPrivate: result.isPrivate,
        );
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(result.delete ? '已删除' : '已记账')));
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
    final scheme = Theme.of(context).colorScheme;
    final life = context.watch<LifeProvider>();
    final summary = life.summary;
    final shared = life.isShared;
    final moduleOff = shared && !life.moduleEnabled('account');

    return Scaffold(
      floatingActionButton: moduleOff
          ? null
          : FloatingActionButton.extended(
              onPressed: () => _openRecord(),
              icon: const Icon(Icons.add_rounded),
              label: Text(shared ? '记一笔到群组' : '记一笔'),
            ),
      body: RefreshIndicator(
        onRefresh: _refresh,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 96),
          children: [
            if (moduleOff)
              const ModuleDisabledHint(module: '记账')
            else ...[
            _MonthOverview(
              month: life.ledgerMonth,
              summary: summary,
              groupName: shared ? life.activeGroup?.name : null,
              onPrev: () => life.changeLedgerMonth(
                  DateTime(life.ledgerMonth.year, life.ledgerMonth.month - 1)),
              onNext: () => life.changeLedgerMonth(
                  DateTime(life.ledgerMonth.year, life.ledgerMonth.month + 1)),
            ),
            const SizedBox(height: 12),
            if ((summary?.byMember ?? const []).length > 1) ...[
              _MemberBreakdown(summary: summary!),
              const SizedBox(height: 12),
            ],
            if ((summary?.expenseCategories ?? const []).isNotEmpty) ...[
              _CategoryBreakdown(summary: summary!),
              const SizedBox(height: 12),
            ],
            if (life.ledgerLoading && life.records.isEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 48),
                child: Center(child: CircularProgressIndicator(strokeWidth: 2.4)),
              )
            else if (life.ledgerGroups.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 40),
                child: Column(
                  children: [
                    Icon(Icons.receipt_long_outlined,
                        size: 44, color: scheme.onSurfaceVariant.withValues(alpha: 0.5)),
                    const SizedBox(height: 10),
                    Text('这个月还没有记录',
                        style: TextStyle(
                            fontSize: 13, color: scheme.onSurfaceVariant)),
                    const SizedBox(height: 4),
                    Text('点右下角「记一笔」开始',
                        style: TextStyle(
                            fontSize: 11.5,
                            color: scheme.onSurfaceVariant.withValues(alpha: 0.7))),
                  ],
                ),
              )
            else
              ...life.ledgerGroups.map((g) => _LedgerDaySection(
                    group: g,
                    showOwner: shared,
                    onTap: _openRecord,
                  )),
            ],
          ],
        ),
      ),
    );
  }
}

/// 月度概览卡：月份切换 + 结余/收入/支出（群组模式标注群组名）
class _MonthOverview extends StatelessWidget {
  const _MonthOverview({
    required this.month,
    required this.summary,
    required this.onPrev,
    required this.onNext,
    this.groupName,
  });

  final DateTime month;
  final AccountSummary? summary;
  final VoidCallback onPrev;
  final VoidCallback onNext;
  final String? groupName;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final income = summary?.income ?? 0;
    final expense = summary?.expense ?? 0;
    final balance = summary?.balance ?? 0;

    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                _arrowButton(Icons.chevron_left_rounded, onPrev),
                Expanded(
                  child: Text(
                    '${month.year}年${month.month}月',
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                        fontSize: 14, fontWeight: FontWeight.w600),
                  ),
                ),
                _arrowButton(Icons.chevron_right_rounded, onNext),
              ],
            ),
            if (groupName != null)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Row(
                  children: [
                    Icon(Icons.groups_rounded,
                        size: 13, color: scheme.primary),
                    const SizedBox(width: 4),
                    Text('$groupName · 群组共享账目',
                        style: TextStyle(
                            fontSize: 11.5, color: scheme.primary)),
                  ],
                ),
              ),
            const SizedBox(height: 10),
            Text(groupName == null ? '本月结余' : '群组本月结余',
                style: TextStyle(
                    fontSize: 12, color: scheme.onSurfaceVariant)),
            const SizedBox(height: 2),
            Text(
              '¥${balance.toStringAsFixed(2)}',
              style: TextStyle(
                fontSize: 32,
                fontWeight: FontWeight.w700,
                color: balance >= 0 ? scheme.primary : scheme.error,
                letterSpacing: -0.5,
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                _stat('收入', '+¥${income.toStringAsFixed(2)}', scheme.primary),
                const SizedBox(width: 24),
                _stat('支出', '-¥${expense.toStringAsFixed(2)}', scheme.error),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _arrowButton(IconData icon, VoidCallback onTap) {
    return IconButton(
      visualDensity: VisualDensity.compact,
      onPressed: onTap,
      icon: Icon(icon, size: 22),
    );
  }

  Widget _stat(String label, String value, Color color) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label,
            style: TextStyle(fontSize: 11.5, color: color.withValues(alpha: 0.8))),
        Text(value,
            style: TextStyle(
                fontSize: 14, fontWeight: FontWeight.w600, color: color)),
      ],
    );
  }
}

/// 群组成员分摊（共享记账：每位成员的收入 / 支出 / 结余）
class _MemberBreakdown extends StatelessWidget {
  const _MemberBreakdown({required this.summary});

  final AccountSummary summary;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('成员分摊',
                style: TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w600,
                    color: scheme.onSurface)),
            const SizedBox(height: 6),
            for (final m in summary.byMember)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Row(
                  children: [
                    Icon(Icons.person_outline_rounded,
                        size: 14, color: scheme.onSurfaceVariant),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(m.name.isEmpty ? '成员' : m.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12.5)),
                    ),
                    Text('+${m.income.toStringAsFixed(0)}',
                        style: TextStyle(
                            fontSize: 12,
                            color: scheme.primary,
                            fontWeight: FontWeight.w500)),
                    const SizedBox(width: 10),
                    Text('-${m.expense.toStringAsFixed(0)}',
                        style: TextStyle(
                            fontSize: 12,
                            color: scheme.error,
                            fontWeight: FontWeight.w500)),
                    const SizedBox(width: 10),
                    SizedBox(
                      width: 84,
                      child: Text('结余 ${m.balance.toStringAsFixed(2)}',
                          textAlign: TextAlign.right,
                          style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: scheme.onSurface)),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 支出分类占比（水平进度条）
class _CategoryBreakdown extends StatelessWidget {
  const _CategoryBreakdown({required this.summary});

  final AccountSummary summary;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final cats = summary.expenseCategories;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('支出分类',
                style: TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w600,
                    color: scheme.onSurface)),
            const SizedBox(height: 12),
            ...cats.take(6).map((c) {
              final pct = summary.expense > 0 ? c.amount / summary.expense : 0.0;
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Column(
                  children: [
                    Row(
                      children: [
                        Container(
                          width: 8,
                          height: 8,
                          decoration: BoxDecoration(
                            color: Color(categoryColor(c.category)),
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(c.category,
                            style: TextStyle(
                                fontSize: 12.5, color: scheme.onSurface)),
                        const Spacer(),
                        Text('¥${c.amount.toStringAsFixed(2)}',
                            style: TextStyle(
                                fontSize: 12.5,
                                color: scheme.onSurfaceVariant)),
                      ],
                    ),
                    const SizedBox(height: 5),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(999),
                      child: LinearProgressIndicator(
                        value: pct.clamp(0.0, 1.0),
                        minHeight: 5,
                        backgroundColor:
                            scheme.onSurface.withValues(alpha: 0.06),
                        valueColor: AlwaysStoppedAnimation(
                            Color(categoryColor(c.category))),
                      ),
                    ),
                  ],
                ),
              );
            }),
          ],
        ),
      ),
    );
  }
}

/// 单日流水区块
class _LedgerDaySection extends StatelessWidget {
  const _LedgerDaySection(
      {required this.group, required this.onTap, this.showOwner = false});

  final LedgerDayGroup group;
  final void Function(AccountRecord) onTap;
  final bool showOwner;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 0, 4, 6),
            child: Row(
              children: [
                Text(_dateLabel(group.date),
                    style: const TextStyle(
                        fontSize: 12.5, fontWeight: FontWeight.w600)),
                const Spacer(),
                if (group.dayExpense > 0)
                  Text('支出 ¥${group.dayExpense.toStringAsFixed(2)}',
                      style: TextStyle(
                          fontSize: 11.5, color: scheme.onSurfaceVariant)),
              ],
            ),
          ),
          Card(
            margin: EdgeInsets.zero,
            child: Column(
              children: [
                for (int i = 0; i < group.items.length; i++) ...[
                  if (i > 0)
                    const Divider(height: 1, indent: 52, endIndent: 14),
                  _LedgerTile(
                      record: group.items[i],
                      showOwner: showOwner,
                      onTap: () => onTap(group.items[i])),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _dateLabel(String date) {
    final d = DateTime.tryParse(date);
    if (d == null) return date;
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final that = DateTime(d.year, d.month, d.day);
    final diff = today.difference(that).inDays;
    const weekdays = ['一', '二', '三', '四', '五', '六', '日'];
    if (diff == 0) return '今天 · ${d.month}月${d.day}日';
    if (diff == 1) return '昨天 · ${d.month}月${d.day}日';
    return '${d.month}月${d.day}日 周${weekdays[d.weekday - 1]}';
  }
}

class _LedgerTile extends StatelessWidget {
  const _LedgerTile(
      {required this.record, required this.onTap, this.showOwner = false});

  final AccountRecord record;
  final VoidCallback onTap;
  final bool showOwner;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final owner = record.ownerName ?? '';
    final sub = StringBuffer(record.category);
    if (record.isPrivate) sub.write(' · 隐秘');
    if (showOwner && owner.isNotEmpty) sub.write(' · @$owner');
    return ListTile(
      dense: true,
      onTap: onTap,
      leading: Container(
        width: 10,
        height: 10,
        decoration: BoxDecoration(
          color: Color(categoryColor(record.category)),
          shape: BoxShape.circle,
        ),
      ),
      title: Text(
        record.note.isEmpty ? record.category : record.note,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(fontSize: 13.5),
      ),
      subtitle: Text(sub.toString(),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
              fontSize: 11,
              color: record.isPrivate ? scheme.tertiary : scheme.onSurfaceVariant)),
      trailing: Text(
        '${record.isIncome ? '+' : '-'}${record.amount.toStringAsFixed(2)}',
        style: TextStyle(
          fontSize: 14,
          fontWeight: FontWeight.w600,
          color: record.isIncome ? scheme.primary : scheme.error,
        ),
      ),
    );
  }
}
