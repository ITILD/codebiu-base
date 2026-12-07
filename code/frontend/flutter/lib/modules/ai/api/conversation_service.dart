import 'dart:async';
import 'dart:convert';

import 'package:dio/dio.dart';

import '../../../common/services/api_error.dart';
import '../types/agui.dart';
import '../types/chat_message.dart';
import '../types/conversation.dart';

/// 对话服务（前缀 /rag/conversations，全部需 Bearer）
///
/// 在线对话走服务端会话：消息历史持久化在服务端，聊天接口统一输出 AG-UI 协议事件流
/// （问答 `POST /rag/rag-chat/{id}/chat` / 自定义智能体 `POST /agent/chat/{id}/chat`）。
class ConversationService {
  ConversationService(this._dio);

  final Dio _dio;

  /// 我的对话列表（scope: all=全部 / rag=问答 / agent=智能体）
  Future<List<Conversation>> list({String scope = 'all'}) async {
    final resp = await _dio.get('/rag/conversations/my', queryParameters: {
      'page': 1,
      'size': 100,
      'scope': scope,
    });
    final data = resp.data;
    final items = data is Map ? data['items'] : null;
    if (items is! List) return const [];
    return items
        .whereType<Map>()
        .map((e) => Conversation.fromServer(e.cast<String, dynamic>()))
        .toList();
  }

  Future<Conversation> create({
    required String title,
    String? agentId,
    List<String> projectIds = const [],
  }) async {
    final resp = await _dio.post('/rag/conversations', data: {
      'title': title,
      'agent_id': ?agentId,
      'project_ids': projectIds,
    });
    final data = resp.data;
    // 后端返回新建会话 ID（裸字符串）；兼容返回完整对象的实现
    if (data is String && data.isNotEmpty) {
      return Conversation(
        id: data,
        title: title,
        agentId: agentId,
        projectIds: projectIds,
        createdAt: DateTime.now(),
        updatedAt: DateTime.now(),
      );
    }
    if (data is Map) {
      return Conversation.fromServer(data.cast<String, dynamic>());
    }
    return Conversation.local(title: title);
  }

  /// 更新对话（标题 / 绑定智能体）
  Future<void> update(String id, {String? title, String? agentId}) async {
    await _dio.put('/rag/conversations/$id', data: {
      'title': ?title,
      'agent_id': ?agentId,
    });
  }

  Future<void> delete(String id) async {
    await _dio.delete('/rag/conversations/$id');
  }

  /// 对话消息历史（接口默认最新在前，这里反转为时间正序；blocks 归一化）
  Future<List<ChatMessage>> messages(String id) async {
    final resp = await _dio.get('/rag/conversations/$id/messages',
        queryParameters: {'page': 1, 'size': 200, 'order': 'desc'});
    final data = resp.data;
    final items = data is Map ? data['items'] : null;
    if (items is! List) return const [];
    final list = items
        .whereType<Map>()
        .map((m) => ChatMessage.fromServer(m.cast<String, dynamic>()))
        .toList();
    return list.reversed.toList();
  }

  /// AG-UI 流式聊天：逐事件返回；[agent] 为 true 时走智能体编排入口
  Stream<AguiEvent> stream({
    required String conversationId,
    required Map<String, dynamic> body,
    bool agent = false,
    CancelToken? cancelToken,
  }) async* {
    final path = agent
        ? '/agent/chat/$conversationId/chat'
        : '/rag/rag-chat/$conversationId/chat';
    final response = await _dio.post<ResponseBody>(
      path,
      data: body,
      cancelToken: cancelToken,
      options: Options(
        responseType: ResponseType.stream,
        headers: {Headers.acceptHeader: 'text/event-stream'},
        receiveTimeout: null,
      ),
    );
    final streamBody = response.data;
    if (streamBody == null) throw AiChatException('服务器未返回内容');

    var buffer = '';
    await for (final chunk in streamBody.stream) {
      buffer += utf8.decode(chunk, allowMalformed: true);
      int idx;
      while ((idx = buffer.indexOf('\n')) >= 0) {
        final line = buffer.substring(0, idx).trimRight();
        buffer = buffer.substring(idx + 1);
        final event = _parseLine(line);
        if (event != null) yield event;
      }
    }
    final rest = buffer.trim();
    if (rest.isNotEmpty) {
      final event = _parseLine(rest);
      if (event != null) yield event;
    }
  }

  /// 解析单条 SSE `data:` 行（AG-UI 为 camelCase JSON）
  AguiEvent? _parseLine(String line) {
    if (!line.startsWith('data:')) return null;
    final payload = line.substring(5).trim();
    if (payload.isEmpty || payload == '[DONE]') return null;
    dynamic json;
    try {
      json = jsonDecode(payload);
    } catch (_) {
      return null;
    }
    if (json is! Map) return null;
    return AguiEvent.fromJson(json.cast<String, dynamic>());
  }
}
