/// 服务端对话（/rag/conversations）
///
/// 在线模式下会话与消息都保存在服务端；`isNew` 表示尚未落库的空会话，
/// 首次发送时由 ChatProvider 创建。
class Conversation {
  Conversation({
    required this.id,
    required this.title,
    required this.createdAt,
    required this.updatedAt,
    this.agentId,
    this.projectIds = const [],
    this.messageCount = 0,
  });

  final String id;
  String title;
  final String? agentId;
  final List<String> projectIds;

  /// 列表接口返回的消息数(仅用于展示)
  final int messageCount;
  final DateTime createdAt;
  DateTime updatedAt;

  bool get isNew => id.isEmpty;

  factory Conversation.fromServer(Map<String, dynamic> json) => Conversation(
        id: json['id']?.toString() ?? '',
        title: json['title']?.toString() ?? '新对话',
        agentId: _str(json['agent_id']),
        projectIds: (json['project_ids'] as List?)
                ?.map((e) => e.toString())
                .toList() ??
            const [],
        messageCount: (json['message_count'] as num?)?.toInt() ?? 0,
        createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ??
            DateTime.now(),
        updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? '') ??
            DateTime.now(),
      );

  /// 尚未落库的本地空会话
  factory Conversation.local({required String title}) => Conversation(
        id: '',
        title: title,
        createdAt: DateTime.now(),
        updatedAt: DateTime.now(),
      );

  /// 从首条用户消息提取标题
  static String titleOf(String text) {
    final t = text.replaceAll(RegExp(r'\s+'), ' ').trim();
    return t.length > 18 ? '${t.substring(0, 18)}…' : t;
  }

  static String? _str(dynamic v) {
    final s = v?.toString().trim();
    return (s == null || s.isEmpty || s == 'null') ? null : s;
  }
}
