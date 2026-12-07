import 'agui.dart';

/// 聊天消息
enum ChatRole { user, assistant, system }

class ChatMessage {
  ChatMessage({
    required this.role,
    required this.content,
    this.streaming = false,
    this.error,
    this.blocks = const [],
    this.interactions = const [],
    String? id,
    DateTime? time,
  })  : id = id ?? 'local-${DateTime.now().microsecondsSinceEpoch}',
        time = time ?? DateTime.now();

  final String id;
  final ChatRole role;
  String content;
  bool streaming;
  String? error;

  /// 助手消息的过程区块(思考 / 检索 / 任务清单等)
  List<MessageBlock> blocks;

  /// 交互卡片(澄清 / 知识缺口补充)
  List<MessageInteraction> interactions;
  final DateTime time;

  bool get isError => error != null;
  bool get isAssistant => role == ChatRole.assistant;

  /// 是否有可见输出(正文 / 错误 / 交互卡 / 非空过程块)
  bool get hasVisibleOutput =>
      content.isNotEmpty ||
      error != null ||
      interactions.isNotEmpty ||
      blocks.any((b) => b.content.isNotEmpty);

  /// 是否存在待响应的交互卡片
  bool get hasPendingInteraction =>
      isAssistant && interactions.any((i) => !i.responded);

  /// 知识库引用(检索块 results 合并)
  List<Map<String, dynamic>> get references {
    final out = <Map<String, dynamic>>[];
    for (final b in blocks) {
      out.addAll(b.references);
    }
    return out;
  }

  /// 联网引用(检索块 web_results 合并)
  List<Map<String, dynamic>> get webResults {
    final out = <Map<String, dynamic>>[];
    for (final b in blocks) {
      out.addAll(b.webResults);
    }
    return out;
  }

  /// 从 AG-UI 聚合器同步(流式过程中反复调用)
  void applyAggregator(AguiMessageAggregator agg) {
    content = agg.content;
    error = agg.error.isEmpty ? null : agg.error;
    blocks = List<MessageBlock>.from(agg.blocks);
    interactions = List<MessageInteraction>.from(agg.interactions);
  }

  /// 历史消息归一化：blocks 补齐 id/type；interaction 块重建为只读卡片
  factory ChatMessage.fromServer(Map<String, dynamic> json) {
    final msg = ChatMessage(
      id: json['id']?.toString() ?? '',
      role: json['role'] == 'user'
          ? ChatRole.user
          : (json['role'] == 'system' ? ChatRole.system : ChatRole.assistant),
      content: json['content']?.toString() ?? '',
      time: DateTime.tryParse(json['created_at']?.toString() ?? ''),
    );
    final raw = json['blocks'];
    if (raw is List) {
      final blocks = <MessageBlock>[];
      final interactions = <MessageInteraction>[];
      var i = 0;
      for (final item in raw.whereType<Map>()) {
        final b = item.cast<String, dynamic>();
        final type = b['stream_event_type']?.toString() ?? '';
        if (type == StreamEventType.interaction && b['data'] is Map) {
          interactions.add(MessageInteraction(
            spec: InteractionSpec.fromJson(
                (b['data'] as Map).cast<String, dynamic>()),
            responded: true,
          ));
          continue;
        }
        if ((b['content']?.toString() ?? '').isEmpty &&
            b['data'] == null) {
          i++;
          continue;
        }
        final block = MessageBlock.fromJson(b);
        if (block.id.isEmpty) {
          blocks.add(MessageBlock(
            id: 'hist-${msg.id}-$i',
            nodeName: block.nodeName,
            streamEventType: block.streamEventType,
            content: block.content,
            data: block.data,
          ));
        } else {
          blocks.add(block);
        }
        i++;
      }
      msg.blocks = blocks;
      msg.interactions = interactions;
    }
    return msg;
  }
}
