import 'package:flutter/foundation.dart';

import '../../../common/app_core.dart';
import '../types/life.dart';

/// 生活三件套状态管理（博客 / 日程 / 记账）
///
/// 三个子域相互独立，各自维护加载态；写操作完成后局部刷新对应列表。
class LifeProvider extends ChangeNotifier {
  LifeProvider(this.core);

  final AppCore core;

  // ---------- 博客 ----------
  List<BlogPost> posts = [];
  bool blogLoading = false;

  Future<void> loadBlog({String scope = 'mine', String? keyword}) async {
    blogLoading = true;
    notifyListeners();
    try {
      posts = await core.life.blogPosts(scope: scope, keyword: keyword);
    } finally {
      blogLoading = false;
      notifyListeners();
    }
  }

  Future<void> savePost({
    String? id,
    required String title,
    String summary = '',
    String contentMd = '',
    List<String> tags = const [],
    bool isPublic = false,
  }) async {
    if (id == null) {
      await core.life.createPost(
        title: title,
        summary: summary,
        contentMd: contentMd,
        tags: tags,
        isPublic: isPublic,
      );
    } else {
      await core.life.updatePost(id, {
        'title': title,
        'summary': summary,
        'content_md': contentMd,
        'tags': tags,
        'is_public': isPublic,
      });
    }
    await loadBlog();
  }

  Future<void> togglePublish(BlogPost post) async {
    await core.life.updatePost(post.id, {'is_public': !post.isPublic});
    await loadBlog();
  }

  Future<void> deletePost(String id) async {
    await core.life.deletePost(id);
    await loadBlog();
  }

  // ---------- 日程 ----------
  List<ScheduleEvent> events = [];
  bool scheduleLoading = false;

  /// 日期 → 当日事件（全天在前，其余按开始时间排序）
  Map<String, List<ScheduleEvent>> get eventsByDate {
    final map = <String, List<ScheduleEvent>>{};
    for (final e in events) {
      map.putIfAbsent(e.eventDate, () => []).add(e);
    }
    for (final list in map.values) {
      list.sort((a, b) =>
          (a.startTime ?? '').compareTo(b.startTime ?? ''));
    }
    return map;
  }

  Future<void> loadSchedule() async {
    scheduleLoading = true;
    notifyListeners();
    try {
      events = await core.life.scheduleEvents();
    } finally {
      scheduleLoading = false;
      notifyListeners();
    }
  }

  Future<void> saveEvent({
    String? id,
    required String title,
    required String eventDate,
    String? startTime,
    String? endTime,
    String note = '',
  }) async {
    if (id == null) {
      await core.life.createEvent(
        title: title,
        eventDate: eventDate,
        startTime: startTime,
        endTime: endTime,
        note: note,
      );
    } else {
      await core.life.updateEvent(id, {
        'title': title,
        'event_date': eventDate,
        'start_time': startTime,
        'end_time': endTime,
        'note': note,
      });
    }
    await loadSchedule();
  }

  Future<void> deleteEvent(String id) async {
    await core.life.deleteEvent(id);
    await loadSchedule();
  }

  // ---------- 记账 ----------
  List<AccountRecord> records = [];
  AccountSummary? summary;
  bool ledgerLoading = false;
  DateTime ledgerMonth = DateTime.now();

  String get ledgerMonthKey =>
      '${ledgerMonth.year}-${ledgerMonth.month.toString().padLeft(2, '0')}';

  /// 流水按日分组（后端已按日期倒序）
  List<LedgerDayGroup> get ledgerGroups {
    final groups = <String, LedgerDayGroup>{};
    for (final r in records) {
      final g = groups.putIfAbsent(
          r.occurredDate,
          () => LedgerDayGroup(
              date: r.occurredDate, dayExpense: 0, items: []));
      if (!r.isIncome) g.dayExpense += r.amount;
      g.items.add(r);
    }
    return groups.values.toList();
  }

  Future<void> loadLedger() async {
    ledgerLoading = true;
    notifyListeners();
    try {
      final results = await Future.wait([
        core.life.accountRecords(),
        core.life.accountSummary(ledgerMonthKey),
      ]);
      records = results[0] as List<AccountRecord>;
      summary = results[1] as AccountSummary;
    } finally {
      ledgerLoading = false;
      notifyListeners();
    }
  }

  void changeLedgerMonth(DateTime month) {
    ledgerMonth = month;
    loadLedger();
  }

  Future<void> saveRecord({
    String? id,
    required String kind,
    required String category,
    required double amount,
    required String occurredDate,
    String note = '',
  }) async {
    if (id == null) {
      await core.life.createRecord(
        kind: kind,
        category: category,
        amount: amount,
        occurredDate: occurredDate,
        note: note,
      );
    } else {
      await core.life.updateRecord(id, {
        'kind': kind,
        'category': category,
        'amount': amount,
        'occurred_date': occurredDate,
        'note': note,
      });
    }
    await loadLedger();
  }

  Future<void> deleteRecord(String id) async {
    await core.life.deleteRecord(id);
    await loadLedger();
  }
}

/// 记账按日分组
class LedgerDayGroup {
  LedgerDayGroup({required this.date, required this.dayExpense, required this.items});

  final String date;
  double dayExpense;
  final List<AccountRecord> items;
}
