import 'dart:async';
import 'dart:math' as math;

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import '../../../common/app_core.dart';
import '../../agent/api/agent_service.dart';
import '../types/agui.dart';
import '../types/chat_message.dart';
import '../types/conversation.dart';
import '../types/model_config.dart';
import '../../../common/settings.dart';
import '../../../common/services/local_assistant.dart';

/// 走 RAG 固定链路的内置对话智能体（其余智能体走 /agent/chat 工具调用链路）
const kChatModeAgentIds = <String>['builtin_fast', 'builtin_thinking'];

/// 内置宝宝起名助手（对话页空态展示信息收集向导）
const kBabyNameAgentId = 'baby_name_agent';

/// AI 对话状态：服务端多会话 + AG-UI 流式（在线）/ 本地离线助手
///
/// 在线模式的会话与消息历史都在服务端（/rag/conversations）；
/// 问答走 `/rag/rag-chat/{id}/chat`（builtin_fast / builtin_thinking），
/// 自定义智能体走 `/agent/chat/{id}/chat`，二者统一输出 AG-UI 事件流。
class ChatProvider extends ChangeNotifier {
  ChatProvider(this._core);

  final AppCore _core;

  List<Conversation> conversations = <Conversation>[];
  Conversation _active = Conversation.local(title: '新对话');
  List<ChatMessage> _messages = <ChatMessage>[];
  bool sending = false;
  bool loadingHistory = false;
  bool conversationsLoading = false;
  String? historyError;

  CancelToken? _cancel;
  bool _stopRequested = false;
  Timer? _notifyTimer;

  /// 智能体列表（/agent/agents）
  List<AgentInfo> agents = <AgentInfo>[];

  /// 当前会话使用的智能体（builtin_fast / builtin_thinking 或锁定的自定义智能体）
  String selectedAgentId = kChatModeAgentIds.first;

  /// 锁定的智能体：从智能体编排「去对话」进入，或打开绑定自定义智能体的历史会话
  String? lockedAgentId;

  /// 联网搜索开关（请求级覆盖，false=不启用）
  bool enableWebSearch = false;

  List<ModelConfig> models = <ModelConfig>[];
  bool modelsLoading = false;
  String? modelsError;

  Conversation get active => _active;
  List<ChatMessage> get messages => _messages;
  bool get hasHistory => conversations.isNotEmpty;
  bool get isLocal => _core.settings.aiMode == AiMode.local;
  bool get isAgentLocked => lockedAgentId != null;
  bool get hasPendingInteraction =>
      _messages.any((m) => m.hasPendingInteraction);
  bool get isBabyNameAgent => selectedAgentId == kBabyNameAgentId;
  bool get isChatModeAgent => kChatModeAgentIds.contains(selectedAgentId);

  AgentInfo? get selectedAgent {
    for (final a in agents) {
      if (a.id == selectedAgentId) return a;
    }
    return null;
  }

  /// 当前生效的模型（本地模式 / 直连模型信息展示）
  ModelConfig? get currentModel {
    final id = _core.settings.modelId;
    for (final m in models) {
      if (m.id == id) return m;
    }
    return null;
  }

  @override
  void dispose() {
    _notifyTimer?.cancel();
    _cancel?.cancel();
    super.dispose();
  }

  /// 流式过程中节流通知（避免逐 token 重建列表）
  void _notifyThrottled() {
    if (_notifyTimer?.isActive ?? false) return;
    _notifyTimer = Timer(const Duration(milliseconds: 60), () {
      if (hasListeners) notifyListeners();
    });
  }

  // ---------------- 初始化 / 会话管理 ----------------

  Future<void> init() async {
    await Future.wait<dynamic>([
      loadModels(),
      loadAgents(),
      loadConversations(),
    ]);
  }

  Future<void> loadConversations() async {
    conversationsLoading = true;
    notifyListeners();
    try {
      conversations = await _core.conversation.list();
      historyError = null;
    } catch (e) {
      historyError = _core.errText(e);
    } finally {
      conversationsLoading = false;
      notifyListeners();
    }
  }

  /// 新建对话（可指定智能体，编排页「去对话」入口）
  void newConversation({String? agentId}) {
    _cancel?.cancel();
    _cancel = null;
    sending = false;
    _active = Conversation.local(title: '新对话');
    _messages = <ChatMessage>[];
    if (agentId != null) {
      lockedAgentId = kChatModeAgentIds.contains(agentId) ? null : agentId;
      selectedAgentId = agentId;
    } else {
      lockedAgentId = null;
      selectedAgentId = 'builtin_fast';
    }
    notifyListeners();
  }

  /// 切换到历史会话并加载消息
  Future<void> switchTo(String id) async {
    if (sending) return;
    for (final c in conversations) {
      if (c.id != id) continue;
      _active = c;
      _messages = <ChatMessage>[];
      historyError = null;
      final agentId = c.agentId;
      if (agentId != null && agentId.isNotEmpty) {
        selectedAgentId = agentId;
        lockedAgentId = kChatModeAgentIds.contains(agentId) ? null : agentId;
      } else {
        lockedAgentId = null;
      }
      notifyListeners();
      loadingHistory = true;
      try {
        _messages = await _core.conversation.messages(id);
      } catch (e) {
        historyError = _core.errText(e);
      } finally {
        loadingHistory = false;
        notifyListeners();
      }
      return;
    }
  }

  /// 删除历史会话（若为当前会话则开启新对话）
  Future<void> removeConversation(String id) async {
    try {
      await _core.conversation.delete(id);
    } catch (e) {
      historyError = _core.errText(e);
      notifyListeners();
      return;
    }
    conversations.removeWhere((c) => c.id == id);
    if (_active.id == id) {
      newConversation();
    } else {
      notifyListeners();
    }
  }

  /// 清空当前对话（设置页入口）：等价删除当前会话并新建
  Future<void> clearConversation() async {
    if (_active.isNew) {
      newConversation();
      return;
    }
    await removeConversation(_active.id);
  }

  // ---------------- 模型 ----------------

  /// 拉取模型配置列表（后端 /ai/model-configs），并确保已选中可用模型
  Future<void> loadModels({bool autoSelect = true}) async {
    modelsLoading = true;
    modelsError = null;
    notifyListeners();
    try {
      models = await _core.ai.chatModels();
      if (autoSelect) _ensureSelection();
    } catch (e) {
      modelsError = _core.errText(e);
    } finally {
      modelsLoading = false;
      notifyListeners();
    }
  }

  void _ensureSelection() {
    final active = models.where((m) => m.isActive).toList();
    if (active.isEmpty) return;
    final currentId = _core.settings.modelId;
    final exists = active.any((m) => m.id == currentId);
    if (!exists) {
      final preferred = active.firstWhere(
        (m) => m.isDefault,
        orElse: () => active.first,
      );
      _core.settings.setModelId(preferred.id);
    }
  }

  void selectModel(String id) {
    _core.settings.setModelId(id);
    notifyListeners();
  }

  void switchMode(AiMode mode) {
    _core.settings.setAiMode(mode);
    notifyListeners();
  }

  // ---------------- 智能体 ----------------

  Future<void> loadAgents() async {
    try {
      agents = await _core.agent.agents();
    } catch (_) {
      // 智能体列表失败不影响普通问答
    }
    notifyListeners();
  }

  /// 选择智能体（仅快速 / 思考；锁定态不可切换）
  void selectAgent(String id) {
    if (isAgentLocked) return;
    if (!kChatModeAgentIds.contains(id)) return;
    selectedAgentId = id;
    _bindAgentIfNeeded();
    notifyListeners();
  }

  /// 解除锁定（仅新建对话时）
  void unlockAgent() {
    if (!isAgentLocked) return;
    lockedAgentId = null;
    selectedAgentId = kChatModeAgentIds.first;
    _bindAgentIfNeeded();
    notifyListeners();
  }

  /// 已落库会话同步绑定智能体
  Future<void> _bindAgentIfNeeded() async {
    if (_active.isNew) return;
    try {
      await _core.conversation.update(_active.id, agentId: selectedAgentId);
      _active = Conversation(
        id: _active.id,
        title: _active.title,
        createdAt: _active.createdAt,
        updatedAt: _active.updatedAt,
        agentId: selectedAgentId,
        projectIds: _active.projectIds,
        messageCount: _active.messageCount,
      );
    } catch (_) {
      // 绑定失败不影响本轮对话
    }
  }

  void toggleWebSearch([bool? value]) {
    enableWebSearch = value ?? !enableWebSearch;
    notifyListeners();
  }

  // ---------------- 发送 ----------------

  /// 发送一条用户消息并生成助手回复
  Future<void> send(String text) =>
      _sendWith(text: text.trim(), interaction: null);

  /// 交互卡片响应回传（伪中断续跑）：标记已响应后以 interaction_response 发起流
  Future<void> respondInteraction(InteractionResponsePayload payload) async {
    if (sending) return;
    var found = false;
    for (final m in _messages) {
      for (final i in m.interactions) {
        if (i.spec.interactionId == payload.interactionId && !i.responded) {
          i.responded = true;
          i.response = payload;
          found = true;
        }
      }
    }
    if (!found) return;
    notifyListeners();
    await _sendWith(text: '', interaction: payload);
  }

  /// 停止生成（中止 SSE 请求，已生成的部分内容保留）
  void stop() {
    if (!sending) return;
    _stopRequested = true;
    _cancel?.cancel();
  }

  Future<void> _sendWith({
    required String text,
    required InteractionResponsePayload? interaction,
  }) async {
    final isInteraction = interaction != null;
    if (sending || (!isInteraction && text.isEmpty)) return;

    // 无会话时自动创建（标题取首条消息；助手模式会话绑定 agent_id）
    if (_active.isNew) {
      try {
        _active = await _core.conversation.create(
          title: Conversation.titleOf(
              isInteraction ? interactionDisplayText(interaction) : text),
          agentId: selectedAgentId,
        );
        conversations.insert(0, _active);
      } catch (e) {
        _appendError(_core.errText(e));
        return;
      }
    }

    _messages.add(ChatMessage(
      role: ChatRole.user,
      content: isInteraction ? interactionDisplayText(interaction) : text,
    ));
    final assistant = ChatMessage(role: ChatRole.assistant, content: '');
    _messages.add(assistant);
    sending = true;
    _stopRequested = false;
    _cancel = CancelToken();
    notifyListeners();

    try {
      if (isLocal) {
        await _replyLocal(assistant, text);
      } else {
        await _replyOnline(assistant, text: text, interaction: interaction);
      }
      assistant.streaming = false;
    } catch (e) {
      assistant.streaming = false;
      if (e is DioException &&
          e.type == DioExceptionType.cancel &&
          _stopRequested) {
        // 用户主动停止：保留已生成内容，不视为错误
        if (!assistant.hasVisibleOutput) {
          assistant.content = '（已停止生成）';
        }
      } else {
        assistant.error = _core.errText(e);
      }
    } finally {
      sending = false;
      _cancel = null;
      _active.updatedAt = DateTime.now();
      notifyListeners();
    }
  }

  /// 生成可读错误占位（会话创建失败等无需重试的场景）
  void _appendError(String message) {
    _messages.add(ChatMessage(
      role: ChatRole.assistant,
      content: '',
      error: message,
    ));
    notifyListeners();
  }

  /// 重试：移除末尾的失败回复并重发上一条用户消息
  Future<void> retryLast() async {
    if (sending || _messages.isEmpty) return;
    while (_messages.isNotEmpty &&
        _messages.last.role == ChatRole.assistant &&
        (_messages.last.isError || !_messages.last.hasVisibleOutput)) {
      _messages.removeLast();
    }
    if (_messages.isEmpty || _messages.last.role != ChatRole.user) return;
    final lastUser = _messages.removeLast();
    notifyListeners();
    await send(lastUser.content);
  }

  Future<void> _replyOnline(
    ChatMessage assistant, {
    required String text,
    required InteractionResponsePayload? interaction,
  }) async {
    final agentId = selectedAgentId;
    final isChatMode = kChatModeAgentIds.contains(agentId);
    final agg = AguiMessageAggregator();
    await for (final event in _core.conversation.stream(
      conversationId: _active.id,
      agent: !isChatMode,
      cancelToken: _cancel,
      body: {
        // 智能体链路的交互响应以可读文本续发
        'message': interaction != null && !isChatMode
            ? interactionDisplayText(interaction)
            : text,
        'agent_id': agentId,
        if (isChatMode) 'enable_websearch': enableWebSearch,
        if (interaction != null)
          'interaction_response': interaction.toJson(),
      },
    )) {
      agg.applyEvent(event);
      assistant.applyAggregator(agg);
      _notifyThrottled();
    }
    if (!agg.hasVisibleOutput) {
      throw Exception('模型未返回内容');
    }
  }

  Future<void> _replyLocal(ChatMessage assistant, String input) async {
    final full = LocalAssistant.reply(input);
    // 打字机效果：文本较长时加大步长，控制总时长约 1~2 秒
    final step = full.length > 80 ? (full.length / 60).ceil().clamp(2, 6) : 1;
    for (var i = 0; i < full.length; i += step) {
      assistant.content = full.substring(0, math.min(i + step, full.length));
      notifyListeners();
      await Future<void>.delayed(const Duration(milliseconds: 24));
    }
    assistant.content = full;
    notifyListeners();
  }
}
