import 'package:flutter/foundation.dart';

import '../../../common/app_core.dart';
import '../types/life.dart';

/// 数据范围：个人 / 公开广场（仅博客）/ 共享群组
const kLifeScopes = <String>['mine', 'public', 'shared'];

/// 生活三件套状态管理（博客 / 日程 / 记账 + 共享群组）
///
/// 三个子域相互独立，各自维护加载态；写操作完成后局部刷新对应列表。
/// 共享空间由 [activeGroup] 决定：读取带 group_id，写入默认落到当前群组；
/// 「隐秘」内容(is_private)始终只属于个人，不进入群组与公开广场。
class LifeProvider extends ChangeNotifier {
  LifeProvider(this.core);

  final AppCore core;

  // ---------- 群组 / 范围 ----------
  List<LifeGroup> groups = <LifeGroup>[];
  LifeGroup? activeGroup;
  String scope = 'mine';
  bool groupsLoading = false;

  /// 当前是否处于共享空间
  bool get isShared => scope == 'shared' && activeGroup != null;

  /// 当前群组 ID（非共享空间为 null → 个人数据）
  String? get groupId => isShared ? activeGroup!.id : null;

  /// 群主是否开启了某模块共享（非共享空间视为开启）
  bool moduleEnabled(String key) =>
      !isShared || activeGroup!.modules.contains(key);

  /// 切换范围；进入共享空间但未选群组时自动选第一个
  void setScope(String value) {
    if (scope == value) return;
    scope = value;
    if (scope == 'shared' && activeGroup == null && groups.isNotEmpty) {
      activeGroup = groups.first;
    }
    notifyListeners();
    _reloadAll();
  }

  void selectGroup(LifeGroup? group) {
    activeGroup = group;
    if (group != null && scope != 'shared') scope = 'shared';
    notifyListeners();
    _reloadAll();
  }

  Future<void> loadGroups() async {
    groupsLoading = true;
    notifyListeners();
    try {
      groups = await core.life.groups();
      if (activeGroup != null &&
          !groups.any((g) => g.id == activeGroup!.id)) {
        activeGroup = null;
        if (scope == 'shared') scope = 'mine';
      }
      if (scope == 'shared' && activeGroup == null && groups.isNotEmpty) {
        activeGroup = groups.first;
      }
    } finally {
      groupsLoading = false;
      notifyListeners();
    }
  }

  Future<LifeGroup> createGroup(String name, List<String> modules) async {
    final g = await core.life.createGroup(name: name, modules: modules);
    groups.insert(0, g);
    activeGroup = g;
    scope = 'shared';
    notifyListeners();
    return g;
  }

  Future<void> renameGroup(String id, String name) async {
    final g = await core.life.renameGroup(id, name);
    _replace(g);
  }

  Future<void> updateGroupSharing(String id, List<String> modules) async {
    final g = await core.life.updateGroupSharing(id, modules);
    _replace(g);
    if (activeGroup?.id == id) await _reloadAll();
  }

  Future<void> dissolveGroup(String id) async {
    await core.life.dissolveGroup(id);
    groups.removeWhere((g) => g.id == id);
    if (activeGroup?.id == id) {
      activeGroup = null;
      scope = 'mine';
      await _reloadAll();
    }
    notifyListeners();
  }

  Future<List<LifeGroupMember>> members(String groupId) =>
      core.life.members(groupId);

  Future<void> removeMember(String groupId, String userId) =>
      core.life.removeMember(groupId, userId);

  Future<List<GroupUserOption>> searchUsers(String keyword, String groupId) =>
      core.life.searchUsers(keyword: keyword, groupId: groupId);

  Future<GroupInvite> createInvite(String groupId, String userId) =>
      core.life.createInvite(groupId, userId: userId);

  Future<InvitePreview> previewInvite(String token) =>
      core.life.previewInvite(token);

  /// 接受邀请 → 群组（成功后选中该群组）
  Future<LifeGroup> acceptInvite(String token) async {
    final g = await core.life.acceptInvite(token);
    _replace(g);
    activeGroup = g;
    scope = 'shared';
    notifyListeners();
    return g;
  }

  Future<void> declineInvite(String token) =>
      core.life.declineInvite(token);

  /// 合并个人数据到群组（隐秘内容不合并），返回 counts
  Future<Map<String, dynamic>> importPersonal(String groupId) async {
    final res = await core.life.importPersonal(groupId);
    await loadGroups();
    await _reloadAll();
    return res;
  }

  void _replace(LifeGroup g) {
    final idx = groups.indexWhere((e) => e.id == g.id);
    if (idx >= 0) {
      groups[idx] = g;
    } else {
      groups.add(g);
    }
    if (activeGroup?.id == g.id) activeGroup = g;
    notifyListeners();
  }

  Future<void> _reloadAll() => Future.wait<dynamic>(
      [loadBlog(), loadSchedule(), loadLedger()]);

  // ---------- 博客 ----------
  List<BlogPost> posts = <BlogPost>[];
  bool blogLoading = false;
  String blogKeyword = '';

  Future<void> loadBlog({String? scope, String? keyword}) async {
    blogLoading = true;
    this.scope = scope ?? this.scope;
    blogKeyword = keyword ?? blogKeyword;
    notifyListeners();
    try {
      posts = await core.life.blogPosts(
        scope: this.scope == 'shared' ? 'shared' : this.scope,
        keyword: blogKeyword,
        groupId: this.scope == 'shared' ? groupId : null,
      );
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
    bool isPrivate = false,
  }) async {
    // 共享空间内的文章落到当前群组；隐秘内容强制回到个人
    final gid = isPrivate ? null : groupId;
    if (id == null) {
      await core.life.createPost(
        title: title,
        summary: summary,
        contentMd: contentMd,
        tags: tags,
        isPublic: isPublic && !isPrivate,
        isPrivate: isPrivate,
        groupId: gid,
      );
    } else {
      await core.life.updatePost(id, {
        'title': title,
        'summary': summary,
        'content_md': contentMd,
        'tags': tags,
        'is_public': isPublic && !isPrivate,
        'is_private': isPrivate,
        'group_id': gid,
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
  List<ScheduleEvent> events = <ScheduleEvent>[];
  bool scheduleLoading = false;

  /// 日期 → 当日事件（全天在前，其余按开始时间排序）
  Map<String, List<ScheduleEvent>> get eventsByDate {
    final map = <String, List<ScheduleEvent>>{};
    for (final e in events) {
      map.putIfAbsent(e.eventDate, () => <ScheduleEvent>[]).add(e);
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
      events = await core.life.scheduleEvents(groupId: groupId);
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
    bool isPrivate = false,
  }) async {
    final gid = isPrivate ? null : groupId;
    if (id == null) {
      await core.life.createEvent(
        title: title,
        eventDate: eventDate,
        startTime: startTime,
        endTime: endTime,
        note: note,
        isPrivate: isPrivate,
        groupId: gid,
      );
    } else {
      await core.life.updateEvent(id, {
        'title': title,
        'event_date': eventDate,
        'start_time': startTime,
        'end_time': endTime,
        'note': note,
        'is_private': isPrivate,
        'group_id': gid,
      });
    }
    await loadSchedule();
  }

  Future<void> deleteEvent(String id) async {
    await core.life.deleteEvent(id);
    await loadSchedule();
  }

  // ---------- 记账 ----------
  List<AccountRecord> records = <AccountRecord>[];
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
              date: r.occurredDate, dayExpense: 0, items: <AccountRecord>[]));
      if (!r.isIncome) g.dayExpense += r.amount;
      g.items.add(r);
    }
    return groups.values.toList();
  }

  Future<void> loadLedger() async {
    ledgerLoading = true;
    notifyListeners();
    try {
      final results = await Future.wait<dynamic>([
        core.life.accountRecords(groupId: groupId),
        core.life.accountSummary(ledgerMonthKey, groupId: groupId),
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
    bool isPrivate = false,
  }) async {
    final gid = isPrivate ? null : groupId;
    if (id == null) {
      await core.life.createRecord(
        kind: kind,
        category: category,
        amount: amount,
        occurredDate: occurredDate,
        note: note,
        isPrivate: isPrivate,
        groupId: gid,
      );
    } else {
      await core.life.updateRecord(id, {
        'kind': kind,
        'category': category,
        'amount': amount,
        'occurred_date': occurredDate,
        'note': note,
        'is_private': isPrivate,
        'group_id': gid,
      });
    }
    await loadLedger();
  }

  Future<void> deleteRecord(String id) async {
    await core.life.deleteRecord(id);
    await loadLedger();
  }

  // ---------- 宝宝起名 ----------

  Future<List<BabyNameReference>> babyNameCatalog() =>
      core.life.babyNameReferenceCatalog();

  Future<String> computeBabyNameChart({
    required String surname,
    required String gender,
    required String birthDate,
    String birthTime = '',
    List<String> references = const [],
  }) =>
      core.life.computeBabyNameChart(
        surname: surname,
        gender: gender,
        birthDate: birthDate,
        birthTime: birthTime,
        references: references,
      );
}

/// 记账按日分组
class LedgerDayGroup {
  LedgerDayGroup({required this.date, required this.dayExpense, required this.items});

  final String date;
  double dayExpense;
  final List<AccountRecord> items;
}
