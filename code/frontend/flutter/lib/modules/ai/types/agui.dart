/// AG-UI 协议(Agent User Interaction Protocol)事件与本项目业务扩展类型
///
/// 与 Web 端 `common/types/agui.ts`、后端 `module_ai/utils/llm/stream/agui.py`
/// 逐字段一致：每条 SSE data 为 camelCase JSON(可选字段缺省时省略)，以大写 type 判别。
/// 规范：https://docs.ag-ui.com/concepts/events
library;

import 'dart:convert';

/// 标准事件类型(本项目实际消费的子集)
class AguiEventType {
  static const runStarted = 'RUN_STARTED';
  static const runFinished = 'RUN_FINISHED';
  static const runError = 'RUN_ERROR';
  static const stepStarted = 'STEP_STARTED';
  static const stepFinished = 'STEP_FINISHED';
  static const textMessageStart = 'TEXT_MESSAGE_START';
  static const textMessageContent = 'TEXT_MESSAGE_CONTENT';
  static const textMessageEnd = 'TEXT_MESSAGE_END';
  static const toolCallStart = 'TOOL_CALL_START';
  static const toolCallArgs = 'TOOL_CALL_ARGS';
  static const toolCallEnd = 'TOOL_CALL_END';
  static const toolCallResult = 'TOOL_CALL_RESULT';
  static const stateSnapshot = 'STATE_SNAPSHOT';
  static const custom = 'CUSTOM';
  static const reasoningMessageContent = 'REASONING_MESSAGE_CONTENT';
}

/// CUSTOM 事件名约定(与后端 agui.py 的 CUSTOM_NAME_* 一致)
class AguiCustomName {
  /// RAG 进度提示 { message, node }
  static const status = 'rag.status';

  /// 意图分析结构化结论
  static const intentResult = 'rag.intent_result';

  /// 用户交互请求卡片(InteractionSpec)
  static const interaction = 'rag.interaction';

  /// 执行模式决策结论(模式即 Agent)
  static const modeDecision = 'rag.mode_decision';

  /// 五拍协议任务清单更新(全量替换)
  static const planUpdate = 'agent.plan_update';

  /// 五拍协议单项验收裁决
  static const verdict = 'agent.verdict';

  /// 技能熔断提示(本次执行已摘除该技能)
  static const skillMasked = 'agent.skill_masked';
}

/// 过程区块分类(与 Web StreamEventType 一致)
class StreamEventType {
  static const llmThinking = 'llm_thinking';
  static const agentThinking = 'agent_thinking';
  static const agentThinkingConclusion = 'agent_thinking_conclusion';
  static const toolCall = 'tool_call';
  static const status = 'status';
  static const interaction = 'interaction';
  static const modeDecision = 'mode_decision';
  static const skillMasked = 'skill_masked';
  static const agentPlan = 'agent_plan';
  static const error = 'error';

  static String label(String? type) => _labels[type] ?? '过程';
  static const _labels = <String, String>{
    llmThinking: '推理过程',
    agentThinking: '意图分析',
    agentThinkingConclusion: '分析结论',
    toolCall: '知识检索',
    status: '进度',
    interaction: '交互请求',
    modeDecision: '模式决策',
    skillMasked: '技能熔断',
    agentPlan: '任务清单',
    error: '错误信息',
  };
}

/// 一条 AG-UI 事件(平铺字段，按 type 取用)
class AguiEvent {
  const AguiEvent({
    required this.type,
    this.delta,
    this.messageId,
    this.toolCallId,
    this.toolCallName,
    this.content,
    this.name,
    this.value,
    this.message,
    this.stepName,
    this.snapshot,
    this.result,
  });

  final String type;
  final String? delta;
  final String? messageId;
  final String? toolCallId;
  final String? toolCallName;

  /// TOOL_CALL_RESULT 的 content(string | 多模态数组)
  final dynamic content;
  final String? name;
  final Map<String, dynamic>? value;
  final String? message;
  final String? stepName;
  final Map<String, dynamic>? snapshot;
  final Map<String, dynamic>? result;

  static Map<String, dynamic>? _map(dynamic v) =>
      v is Map ? v.cast<String, dynamic>() : null;

  factory AguiEvent.fromJson(Map<String, dynamic> json) => AguiEvent(
        type: json['type']?.toString() ?? '',
        delta: json['delta']?.toString(),
        messageId: json['messageId']?.toString(),
        toolCallId: json['toolCallId']?.toString(),
        toolCallName: json['toolCallName']?.toString(),
        content: json['content'],
        name: json['name']?.toString(),
        value: _map(json['value']),
        message: json['message']?.toString(),
        stepName: json['stepName']?.toString(),
        snapshot: _map(json['snapshot']),
        result: _map(json['result']),
      );
}

// ==================== 用户交互(澄清 / 知识缺口补充) ====================

/// 交互类型：clarify=信息不足澄清，knowledge_gap=检索零命中补充
class InteractionSpec {
  InteractionSpec({
    required this.interactionId,
    required this.kind,
    required this.title,
    required this.question,
    this.options = const [],
    this.multiple = false,
    this.allowText = false,
    this.textPlaceholder,
    this.context,
  });

  final String interactionId;
  final String kind;
  final String title;
  final String question;
  final List<InteractionOption> options;
  final bool multiple;
  final bool allowText;
  final String? textPlaceholder;
  final Map<String, dynamic>? context;

  bool get isKnowledgeGap => kind == 'knowledge_gap';

  factory InteractionSpec.fromJson(Map<String, dynamic> json) {
    final opts = (json['options'] as List?) ?? const [];
    return InteractionSpec(
      interactionId: json['interaction_id']?.toString() ?? '',
      kind: json['kind']?.toString() ?? 'clarify',
      title: json['title']?.toString() ?? '',
      question: json['question']?.toString() ?? '',
      options: opts
          .whereType<Map>()
          .map((e) => InteractionOption.fromJson(e.cast<String, dynamic>()))
          .toList(),
      multiple: json['multiple'] as bool? ?? false,
      allowText: json['allow_text'] as bool? ?? false,
      textPlaceholder: _opt(json['text_placeholder']),
      context: json['context'] is Map
          ? (json['context'] as Map).cast<String, dynamic>()
          : null,
    );
  }

  static String? _opt(dynamic v) {
    final s = v?.toString();
    return (s == null || s.isEmpty) ? null : s;
  }
}

class InteractionOption {
  const InteractionOption({
    required this.label,
    required this.value,
    this.description,
  });

  final String label;
  final String value;
  final String? description;

  factory InteractionOption.fromJson(Map<String, dynamic> json) =>
      InteractionOption(
        label: json['label']?.toString() ?? '',
        value: json['value']?.toString() ?? json['label']?.toString() ?? '',
        description: json['description']?.toString(),
      );
}

/// 交互响应动作：submit / skip / supplement / answer_directly / rephrase
class InteractionResponsePayload {
  const InteractionResponsePayload({
    required this.interactionId,
    required this.action,
    this.value,
  });

  final String interactionId;
  final String action;
  final String? value;

  Map<String, dynamic> toJson() => {
        'interaction_id': interactionId,
        'action': action,
        if (value != null) 'value': value,
      };
}

/// 消息内交互卡片快照(渲染 + 已响应状态)
class MessageInteraction {
  MessageInteraction({
    required this.spec,
    this.responded = false,
    this.response,
  });

  final InteractionSpec spec;
  bool responded;
  InteractionResponsePayload? response;
}

/// 交互响应在用户侧的展示文案(与 Web 端 / 后端可读兜底一致)
String interactionDisplayText(InteractionResponsePayload payload) {
  final v = payload.value ?? '';
  if (v.isNotEmpty) return v;
  switch (payload.action) {
    case 'skip':
      return '（跳过补充，请基于现有信息回答）';
    case 'answer_directly':
      return '（无需知识库，请直接用你的知识回答我的上一个问题）';
    case 'rephrase':
      return '请基于知识库重新检索并回答我之前的问题';
    default:
      return '（补充信息）';
  }
}

// ==================== 过程区块 ====================

/// 消息内容区块(进度 / 思考 / 检索 / 结论 / 任务清单)
class MessageBlock {
  MessageBlock({
    required this.id,
    required this.nodeName,
    required this.streamEventType,
    this.content = '',
    this.data,
  });

  final String id;
  final String nodeName;
  final String streamEventType;
  String content;
  Map<String, dynamic>? data;

  /// 区块中文标签
  String get label => StreamEventType.label(streamEventType);

  Map<String, dynamic> toJson() => {
        'id': id,
        'node_name': nodeName,
        'type': 'process',
        'content': content,
        'stream_event_type': streamEventType,
        if (data != null) 'data': data,
      };

  factory MessageBlock.fromJson(Map<String, dynamic> json) => MessageBlock(
        id: json['id']?.toString() ?? '',
        nodeName: json['node_name']?.toString() ?? '',
        streamEventType: json['stream_event_type']?.toString() ?? '',
        content: json['content']?.toString() ?? '',
        data: json['data'] is Map
            ? (json['data'] as Map).cast<String, dynamic>()
            : null,
      );

  /// 检索块中的知识库引用(TOOL_CALL_RESULT.results)
  List<Map<String, dynamic>> get references {
    final results = data?['results'];
    if (results is! List) return const [];
    return results.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
  }

  /// 检索块中的联网引用(TOOL_CALL_RESULT.web_results)
  List<Map<String, dynamic>> get webResults {
    final results = data?['web_results'];
    if (results is! List) return const [];
    return results.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
  }
}

/// 任务清单项(五拍协议 Item 快照投影，snake_case 字段)
class AgentPlanItem {
  AgentPlanItem({
    required this.id,
    required this.goal,
    this.status = 'pending',
    this.attempts = 0,
    this.lastReason,
    this.verdictPassed,
    this.verdictReason,
  });

  final String id;
  final String goal;
  String status;
  int attempts;
  String? lastReason;
  bool? verdictPassed;
  String? verdictReason;

  bool get done => status == 'done';
  bool get awaitingHuman => status == 'awaiting_human';

  factory AgentPlanItem.fromJson(Map<String, dynamic> json) => AgentPlanItem(
        id: json['id']?.toString() ?? json['item_id']?.toString() ?? '',
        goal: json['goal']?.toString() ?? '',
        status: json['status']?.toString() ?? 'pending',
        attempts: (json['attempts'] as num?)?.toInt() ?? 0,
        lastReason: json['last_reason']?.toString(),
        verdictPassed: json['verdict_passed'] as bool?,
        verdictReason: json['verdict_reason']?.toString(),
      );

  static List<AgentPlanItem> listFrom(dynamic v) {
    if (v is! List) return const [];
    return v
        .whereType<Map>()
        .map((e) => AgentPlanItem.fromJson(e.cast<String, dynamic>()))
        .toList();
  }
}

/// 意图分析节点的 reasoning 沿用「意图分析」标签(对齐 Web 观感)
const _kIntentStep = 'intent_analysis';

/// 单次 run 的 AG-UI 事件聚合器(无状态依赖)
///
/// 映射规则(对标 Web useAguiMessages.ts 的 AguiMessageAggregator)：
/// - TEXT_MESSAGE_CONTENT        → content(正文)
/// - CUSTOM rag.status           → status 进度块
/// - REASONING_MESSAGE_CONTENT   → 思考块(按当前步骤区分 agent/llm thinking)
/// - CUSTOM rag.intent_result    → 分析结论块
/// - TOOL_CALL_START/ARGS/RESULT → 检索块(RESULT 结构化 results 写入 data)
/// - CUSTOM rag.interaction      → 交互卡片(interactions)
/// - CUSTOM agent.plan_update/verdict → 任务清单单例块
/// - RUN_ERROR                   → error + 错误块
class AguiMessageAggregator {
  String content = '';
  final List<MessageBlock> blocks = <MessageBlock>[];
  final List<MessageInteraction> interactions = <MessageInteraction>[];
  String currentStep = '';
  String error = '';

  int _seq = 0;
  final Map<String, MessageBlock> _toolBlocks = <String, MessageBlock>{};
  MessageBlock? _planBlock;

  /// 是否有可见输出(用于过滤空消息)
  bool get hasVisibleOutput =>
      content.isNotEmpty ||
      error.isNotEmpty ||
      interactions.isNotEmpty ||
      blocks.any((b) => b.content.isNotEmpty);

  void applyEvent(AguiEvent event) {
    switch (event.type) {
      case AguiEventType.stepStarted:
        currentStep = event.stepName ?? '';
        break;
      case AguiEventType.textMessageContent:
        content += event.delta ?? '';
        break;
      case AguiEventType.reasoningMessageContent:
        appendBlock(
          currentStep == _kIntentStep
              ? StreamEventType.agentThinking
              : StreamEventType.llmThinking,
          currentStep.isNotEmpty ? currentStep : 'reasoning',
          event.delta ?? '',
        );
        break;
      case AguiEventType.toolCallStart:
        final id = event.toolCallId ?? '';
        _toolBlocks[id] =
            appendBlock(StreamEventType.toolCall, event.toolCallName ?? '', '');
        break;
      case AguiEventType.toolCallArgs:
        final block = _toolBlocks[event.toolCallId];
        if (block != null) block.content += event.delta ?? '';
        break;
      case AguiEventType.toolCallEnd:
        break;
      case AguiEventType.toolCallResult:
        final block = _toolBlocks[event.toolCallId];
        if (block != null && event.content is String) {
          try {
            final decoded = _decode(event.content as String);
            if (decoded is Map) {
              block.data = decoded.cast<String, dynamic>();
            }
          } catch (_) {
            block.data = null;
          }
        }
        break;
      case AguiEventType.custom:
        _applyCustom(event.name ?? '', event.value ?? const <String, dynamic>{});
        break;
      case AguiEventType.runError:
        error = event.message ?? '执行失败';
        appendBlock(StreamEventType.error, '', error);
        break;
      default:
        // RUN_STARTED/FINISHED、文本开合、状态快照等不产生内容
        break;
    }
  }

  void _applyCustom(String name, Map<String, dynamic> value) {
    if (name == AguiCustomName.status) {
      appendBlock(
        StreamEventType.status,
        value['node']?.toString() ?? '',
        value['message']?.toString() ?? '',
      );
    } else if (name == AguiCustomName.intentResult) {
      appendBlock(
        StreamEventType.agentThinkingConclusion,
        currentStep.isNotEmpty ? currentStep : _kIntentStep,
        value['conclusion']?.toString() ?? '',
        data: value,
      );
    } else if (name == AguiCustomName.interaction) {
      final spec = InteractionSpec.fromJson(value);
      if (spec.interactionId.isNotEmpty) {
        interactions.add(MessageInteraction(spec: spec));
      }
    } else if (name == AguiCustomName.modeDecision) {
      final reason = value['reason']?.toString() ?? '';
      if (reason.isNotEmpty) {
        appendBlock(StreamEventType.modeDecision, currentStep, reason,
            data: value);
      }
    } else if (name == AguiCustomName.planUpdate) {
      // 任务清单：单例块，全量替换 data；run_id 供断线兜底
      final items = AgentPlanItem.listFrom(value['items']);
      _planBlock ??= appendBlock(
          StreamEventType.agentPlan, '', '',
          data: <String, dynamic>{});
      final data = _planBlock!.data ?? <String, dynamic>{};
      data['items'] = items;
      data['run_id'] =
          value['run_id']?.toString() ?? data['run_id']?.toString() ?? '';
      _planBlock!.data = data;
      _planBlock!.content = '任务清单 ${items.length} 项';
    } else if (name == AguiCustomName.verdict) {
      // 单项验收：就地更新清单块(清单是唯一事实的投影)
      final items = AgentPlanItem.listFrom(_planBlock?.data?['items']);
      if (items.isEmpty) return;
      final itemId = value['item_id']?.toString() ?? '';
      for (final it in items) {
        if (it.id != itemId) continue;
        final passed = value['passed'] == true;
        it.status = passed ? 'done' : 'pending';
        it.verdictPassed = passed;
        it.verdictReason = value['reason']?.toString() ?? '';
        it.attempts = (value['attempts'] as num?)?.toInt() ?? it.attempts;
        if (!passed) it.lastReason = value['reason']?.toString() ?? '';
      }
      final data = _planBlock!.data ?? <String, dynamic>{};
      data['items'] = items.map(_planItemToJson).toList();
      if (value['run_id'] != null) {
        data['run_id'] = value['run_id'].toString();
      }
      _planBlock!.data = data;
    } else if (name == AguiCustomName.skillMasked) {
      final key = value['skill_key']?.toString() ?? '';
      final reason = value['reason']?.toString() ?? '';
      appendBlock(
        StreamEventType.skillMasked,
        currentStep,
        '$key${reason.isNotEmpty ? '（$reason）' : ''}',
        data: value,
      );
    }
  }

  static Map<String, dynamic> _planItemToJson(AgentPlanItem it) => {
        'id': it.id,
        'goal': it.goal,
        'status': it.status,
        'attempts': it.attempts,
        'last_reason': it.lastReason,
        'verdict_passed': it.verdictPassed,
        'verdict_reason': it.verdictReason,
      };

  dynamic _decode(String raw) {
    try {
      return jsonDecode(raw);
    } catch (_) {
      return null;
    }
  }

  /// 追加过程区块：与上一块同(事件类型+节点)时连续合并，否则新开块
  MessageBlock appendBlock(
    String streamEventType,
    String nodeName,
    String content, {
    Map<String, dynamic>? data,
  }) {
    if (blocks.isNotEmpty) {
      final last = blocks.last;
      if (last.streamEventType == streamEventType &&
          last.nodeName == nodeName) {
        last.content += content;
        if (data != null) last.data = data;
        return last;
      }
    }
    final block = MessageBlock(
      id: 'agui-${_seq++}',
      nodeName: nodeName,
      streamEventType: streamEventType,
      content: content,
      data: data,
    );
    blocks.add(block);
    return block;
  }
}
