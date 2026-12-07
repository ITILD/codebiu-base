// 生活三件套类型（对应后端 module_life/do/life.py）
//
// 设计约定（与主流应用一致）：
// - 博客：个人创作 + 可发布到公开广场（isPublic = 已发布）
// - 日程/记账：默认纯个人数据；写入群组(groupId)后按群组模块开关共享
// - 隐秘(isPrivate)：仅本人可见，不进入公开广场、不进入群组、不参与群组统计
// - 共享群组：群主开启 blog/schedule/account 模块开关后，成员写入该群组的数据互相可见

/// 共享群组
class LifeGroup {
  LifeGroup({
    required this.id,
    required this.name,
    required this.ownerUserId,
    required this.myRole,
    required this.memberCount,
    required this.modules,
    this.createdAt,
    this.updatedAt,
  });

  final String id;
  String name;
  final String ownerUserId;

  /// owner=群主 / member=成员
  final String myRole;
  final int memberCount;

  /// 已开启的共享模块：blog / schedule / account
  List<String> modules;
  final DateTime? createdAt;
  final DateTime? updatedAt;

  bool get isOwner => myRole == 'owner';
  bool get hasBlog => modules.contains('blog');
  bool get hasSchedule => modules.contains('schedule');
  bool get hasAccount => modules.contains('account');

  static List<String> _modules(dynamic v) =>
      v is List ? v.map((e) => e.toString()).toList() : const [];

  factory LifeGroup.fromJson(Map<String, dynamic> json) => LifeGroup(
        id: json['id']?.toString() ?? '',
        name: json['name']?.toString() ?? '',
        ownerUserId: json['owner_user_id']?.toString() ?? '',
        myRole: json['my_role']?.toString() ?? 'member',
        memberCount: (json['member_count'] as num?)?.toInt() ?? 0,
        modules: _modules(json['modules']),
        createdAt: DateTime.tryParse(json['created_at']?.toString() ?? ''),
        updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? ''),
      );

  String get moduleLabel {
    const names = {'blog': '博客', 'schedule': '日程', 'account': '记账'};
    return modules.map((m) => names[m] ?? m).join(' · ');
  }
}

/// 群组成员
class LifeGroupMember {
  LifeGroupMember({
    required this.userId,
    required this.name,
    required this.role,
    this.joinedAt,
  });

  final String userId;
  final String name;
  final String role;
  final DateTime? joinedAt;

  bool get isOwner => role == 'owner';

  factory LifeGroupMember.fromJson(Map<String, dynamic> json) =>
      LifeGroupMember(
        userId: json['user_id']?.toString() ?? '',
        name: json['name']?.toString() ?? '',
        role: json['role']?.toString() ?? 'member',
        joinedAt: DateTime.tryParse(json['joined_at']?.toString() ?? ''),
      );
}

/// 群组邀请（生成后返回邀请链接）
class GroupInvite {
  GroupInvite({
    required this.token,
    required this.joinPath,
    required this.groupId,
    required this.groupName,
    required this.inviterName,
    required this.inviteeName,
    required this.memberCount,
    required this.modules,
    this.expiresAt,
  });

  final String token;
  final String joinPath;
  final String groupId;
  final String groupName;
  final String inviterName;
  final String inviteeName;
  final int memberCount;
  final List<String> modules;
  final DateTime? expiresAt;

  factory GroupInvite.fromJson(Map<String, dynamic> json) {
    final invitee = json['invitee'];
    return GroupInvite(
      token: json['token']?.toString() ?? '',
      joinPath: json['join_path']?.toString() ?? '',
      groupId: json['group_id']?.toString() ?? '',
      groupName: json['group_name']?.toString() ?? '',
      inviterName: json['inviter_name']?.toString() ?? '',
      inviteeName: invitee is Map
          ? (invitee['name'] ?? invitee['username'] ?? '').toString()
          : '',
      memberCount: (json['member_count'] as num?)?.toInt() ?? 0,
      modules: LifeGroup._modules(json['modules']),
      expiresAt: DateTime.tryParse(json['expires_at']?.toString() ?? ''),
    );
  }
}

/// 邀请预览（/life/group/invite/{token}）
class InvitePreview {
  InvitePreview({
    required this.token,
    required this.groupId,
    required this.groupName,
    required this.inviterName,
    required this.inviteeName,
    required this.memberCount,
    required this.modules,
    required this.status,
    required this.expired,
    required this.alreadyMember,
    required this.isInvitee,
    required this.canJoin,
    required this.message,
    this.expiresAt,
  });

  final String token;
  final String groupId;
  final String groupName;
  final String inviterName;
  final String inviteeName;
  final int memberCount;
  final List<String> modules;
  final String status;
  final bool expired;
  final bool alreadyMember;
  final bool isInvitee;
  final bool canJoin;
  final String message;
  final DateTime? expiresAt;

  factory InvitePreview.fromJson(Map<String, dynamic> json) => InvitePreview(
        token: json['token']?.toString() ?? '',
        groupId: json['group_id']?.toString() ?? '',
        groupName: json['group_name']?.toString() ?? '',
        inviterName: json['inviter_name']?.toString() ?? '',
        inviteeName: json['invitee_name']?.toString() ?? '',
        memberCount: (json['member_count'] as num?)?.toInt() ?? 0,
        modules: LifeGroup._modules(json['modules']),
        status: json['status']?.toString() ?? 'pending',
        expired: json['expired'] as bool? ?? false,
        alreadyMember: json['already_member'] as bool? ?? false,
        isInvitee: json['is_invitee'] as bool? ?? false,
        canJoin: json['can_join'] as bool? ?? false,
        message: json['message']?.toString() ?? '',
        expiresAt: DateTime.tryParse(json['expires_at']?.toString() ?? ''),
      );
}

/// 用户搜索结果（邀请成员时选择）
class GroupUserOption {
  GroupUserOption({
    required this.userId,
    required this.username,
    required this.name,
  });

  final String userId;
  final String username;
  final String name;

  factory GroupUserOption.fromJson(Map<String, dynamic> json) => GroupUserOption(
        userId: json['user_id']?.toString() ?? '',
        username: json['username']?.toString() ?? '',
        name: (json['name'] ?? json['nickname'] ?? '').toString(),
      );
}

/// 博客文章
class BlogPost {
  BlogPost({
    required this.id,
    required this.title,
    required this.summary,
    required this.contentMd,
    required this.tags,
    required this.isPublic,
    this.isPrivate = false,
    this.groupId,
    this.ownerName,
    this.updatedAt,
  });

  final String id;
  final String title;
  final String summary;
  final String contentMd;
  final List<String> tags;
  final bool isPublic;

  /// 隐秘：仅本人可见
  final bool isPrivate;

  /// 所属共享群组
  final String? groupId;

  /// 作者名（共享/公开场景展示）
  final String? ownerName;
  final DateTime? updatedAt;

  factory BlogPost.fromJson(Map<String, dynamic> json) => BlogPost(
        id: json['id']?.toString() ?? '',
        title: json['title']?.toString() ?? '',
        summary: json['summary']?.toString() ?? '',
        contentMd: json['content_md']?.toString() ?? '',
        tags: (json['tags'] is List)
            ? (json['tags'] as List).map((e) => e.toString()).toList()
            : const [],
        isPublic: json['is_public'] as bool? ?? false,
        isPrivate: json['is_private'] as bool? ?? false,
        groupId: _opt(json['group_id']),
        ownerName: _opt(json['owner_name']),
        updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? ''),
      );

  static String? _opt(dynamic v) {
    final s = v?.toString();
    return (s == null || s.isEmpty || s == 'null') ? null : s;
  }

  String get dateLabel {
    final d = updatedAt;
    if (d == null) return '';
    return '${d.month}月${d.day}日';
  }
}

/// 日程事件
class ScheduleEvent {
  ScheduleEvent({
    required this.id,
    required this.title,
    required this.note,
    required this.eventDate,
    this.startTime,
    this.endTime,
    this.isPrivate = false,
    this.groupId,
    this.ownerName,
  });

  final String id;
  final String title;
  final String note;
  final String eventDate; // YYYY-MM-DD
  final String? startTime; // HH:MM
  final String? endTime;
  final bool isPrivate;
  final String? groupId;
  final String? ownerName;

  factory ScheduleEvent.fromJson(Map<String, dynamic> json) => ScheduleEvent(
        id: json['id']?.toString() ?? '',
        title: json['title']?.toString() ?? '',
        note: json['note']?.toString() ?? '',
        eventDate: json['event_date']?.toString() ?? '',
        startTime: _opt(json['start_time']),
        endTime: _opt(json['end_time']),
        isPrivate: json['is_private'] as bool? ?? false,
        groupId: _opt(json['group_id']),
        ownerName: _opt(json['owner_name']),
      );

  static String? _opt(dynamic v) {
    final s = v?.toString();
    return (s == null || s.isEmpty || s == 'null') ? null : s;
  }

  String get timeLabel {
    if (startTime == null) return '全天';
    if (endTime == null) return startTime!;
    return '$startTime - $endTime';
  }
}

/// 记账流水
class AccountRecord {
  AccountRecord({
    required this.id,
    required this.kind,
    required this.category,
    required this.amount,
    required this.note,
    required this.occurredDate,
    this.isPrivate = false,
    this.groupId,
    this.ownerName,
  });

  final String id;
  final String kind; // income / expense
  final String category;
  final double amount;
  final String note;
  final String occurredDate; // YYYY-MM-DD
  final bool isPrivate;
  final String? groupId;
  final String? ownerName;

  bool get isIncome => kind == 'income';

  factory AccountRecord.fromJson(Map<String, dynamic> json) => AccountRecord(
        id: json['id']?.toString() ?? '',
        kind: json['kind']?.toString() ?? 'expense',
        category: json['category']?.toString() ?? '其他',
        amount: (json['amount'] as num?)?.toDouble() ?? 0,
        note: json['note']?.toString() ?? '',
        occurredDate: json['occurred_date']?.toString() ?? '',
        isPrivate: json['is_private'] as bool? ?? false,
        groupId: _opt(json['group_id']),
        ownerName: _opt(json['owner_name']),
      );

  static String? _opt(dynamic v) {
    final s = v?.toString();
    return (s == null || s.isEmpty || s == 'null') ? null : s;
  }
}

/// 群组成员月度收支（共享记账）
class MemberSummary {
  MemberSummary({
    required this.userId,
    required this.name,
    required this.income,
    required this.expense,
    required this.balance,
  });

  final String userId;
  final String name;
  final double income;
  final double expense;
  final double balance;

  factory MemberSummary.fromJson(Map<String, dynamic> json) => MemberSummary(
        userId: json['user_id']?.toString() ?? '',
        name: json['name']?.toString() ?? '',
        income: (json['income'] as num?)?.toDouble() ?? 0,
        expense: (json['expense'] as num?)?.toDouble() ?? 0,
        balance: (json['balance'] as num?)?.toDouble() ?? 0,
      );
}

/// 记账月度汇总
class AccountSummary {
  AccountSummary({
    required this.month,
    required this.income,
    required this.expense,
    required this.balance,
    required this.categories,
    this.groupId,
    this.byMember = const [],
  });

  final String month;
  final double income;
  final double expense;
  final double balance;
  final List<CategoryAmount> categories;
  final String? groupId;

  /// 群组模式下按成员汇总
  final List<MemberSummary> byMember;

  factory AccountSummary.fromJson(Map<String, dynamic> json) => AccountSummary(
        month: json['month']?.toString() ?? '',
        income: (json['income'] as num?)?.toDouble() ?? 0,
        expense: (json['expense'] as num?)?.toDouble() ?? 0,
        balance: (json['balance'] as num?)?.toDouble() ?? 0,
        categories: (json['categories'] is List)
            ? (json['categories'] as List)
                .whereType<Map>()
                .map((e) => CategoryAmount.fromJson(e.cast<String, dynamic>()))
                .toList()
            : const [],
        groupId: _opt(json['group_id']),
        byMember: (json['by_member'] is List)
            ? (json['by_member'] as List)
                .whereType<Map>()
                .map((e) => MemberSummary.fromJson(e.cast<String, dynamic>()))
                .toList()
            : const [],
      );

  static String? _opt(dynamic v) {
    final s = v?.toString();
    return (s == null || s.isEmpty || s == 'null') ? null : s;
  }

  /// 支出分类（后端键无前缀）
  List<CategoryAmount> get expenseCategories =>
      categories.where((c) => !c.category.startsWith('收 · ')).toList();

  /// 收入分类（剥离后端 "收 · " 前缀）
  List<CategoryAmount> get incomeCategories => categories
      .where((c) => c.category.startsWith('收 · '))
      .map((c) => CategoryAmount(
          category: c.category.replaceFirst('收 · ', ''), amount: c.amount))
      .toList();
}

/// 分类金额
class CategoryAmount {
  CategoryAmount({required this.category, required this.amount});

  final String category;
  final double amount;

  factory CategoryAmount.fromJson(Map<String, dynamic> json) => CategoryAmount(
        category: json['category']?.toString() ?? '',
        amount: (json['amount'] as num?)?.toDouble() ?? 0,
      );
}

/// 起名参考体系（/life/baby-name/reference-catalog）
class BabyNameReference {
  const BabyNameReference({
    required this.key,
    required this.label,
    required this.icon,
    required this.desc,
    this.strict = false,
  });

  final String key;
  final String label;
  final String icon;
  final String desc;
  final bool strict;

  factory BabyNameReference.fromJson(Map<String, dynamic> json) =>
      BabyNameReference(
        key: json['key']?.toString() ?? '',
        label: json['label']?.toString() ?? '',
        icon: json['icon']?.toString() ?? '',
        desc: json['desc']?.toString() ?? '',
        strict: json['strict'] as bool? ?? false,
      );
}

/// 类别配色（与 Web 端保持同一调色板）
const Map<String, int> kCategoryColors = {
  '餐饮': 0xFFE8A33D,
  '交通': 0xFF4A90D9,
  '购物': 0xFFD9695B,
  '娱乐': 0xFF9B7BD4,
  '居住': 0xFF6FAA7E,
  '医疗': 0xFF5BC0C8,
  '学习': 0xFFC8923A,
  '人情': 0xFFD484A0,
  '工资': 0xFF3F9E6E,
  '理财': 0xFF7A9E3F,
  '副业': 0xFF3F8E9E,
  '其他': 0xFF9AA3AD,
};

int categoryColor(String category) =>
    kCategoryColors[category] ?? kCategoryColors['其他']!;
