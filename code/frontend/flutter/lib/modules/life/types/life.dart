// 生活三件套类型（对应后端 module_life/do/life.py）
//
// 设计约定（与主流应用一致）：
// - 博客：个人创作 + 可发布到公开广场（isPublic = 已发布）
// - 日程/记账：纯个人数据，无公开概念

/// 博客文章
class BlogPost {
  BlogPost({
    required this.id,
    required this.title,
    required this.summary,
    required this.contentMd,
    required this.tags,
    required this.isPublic,
    this.updatedAt,
  });

  final String id;
  final String title;
  final String summary;
  final String contentMd;
  final List<String> tags;
  final bool isPublic;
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
        updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? ''),
      );

  String get dateLabel {
    final d = updatedAt;
    if (d == null) return '';
    return '${d.month}月${d.day}日';
  }
}

/// 日程事件（纯个人数据）
class ScheduleEvent {
  ScheduleEvent({
    required this.id,
    required this.title,
    required this.note,
    required this.eventDate,
    this.startTime,
    this.endTime,
  });

  final String id;
  final String title;
  final String note;
  final String eventDate; // YYYY-MM-DD
  final String? startTime; // HH:MM
  final String? endTime;

  factory ScheduleEvent.fromJson(Map<String, dynamic> json) => ScheduleEvent(
        id: json['id']?.toString() ?? '',
        title: json['title']?.toString() ?? '',
        note: json['note']?.toString() ?? '',
        eventDate: json['event_date']?.toString() ?? '',
        startTime: _opt(json['start_time']),
        endTime: _opt(json['end_time']),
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

/// 记账流水（纯个人数据）
class AccountRecord {
  AccountRecord({
    required this.id,
    required this.kind,
    required this.category,
    required this.amount,
    required this.note,
    required this.occurredDate,
  });

  final String id;
  final String kind; // income / expense
  final String category;
  final double amount;
  final String note;
  final String occurredDate; // YYYY-MM-DD

  bool get isIncome => kind == 'income';

  factory AccountRecord.fromJson(Map<String, dynamic> json) => AccountRecord(
        id: json['id']?.toString() ?? '',
        kind: json['kind']?.toString() ?? 'expense',
        category: json['category']?.toString() ?? '其他',
        amount: (json['amount'] as num?)?.toDouble() ?? 0,
        note: json['note']?.toString() ?? '',
        occurredDate: json['occurred_date']?.toString() ?? '',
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
  });

  final String month;
  final double income;
  final double expense;
  final double balance;
  final List<CategoryAmount> categories;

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
      );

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
