import 'package:dio/dio.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../modules/agent/api/agent_service.dart';
import '../modules/ai/api/ai_service.dart';
import '../modules/ai/api/conversation_service.dart';
import '../modules/authorization/api/auth_service.dart';
import '../modules/authorization/session.dart';
import '../modules/life/api/life_service.dart';
import '../modules/rag/api/rag_service.dart';
import '../modules/update/update_service.dart';
import 'services/api_error.dart';
import 'services/auth_interceptor.dart';
import 'settings.dart';

/// 应用核心（组合根）：统一持有 Dio / 设置 / 会话 / 各业务 Service
/// 说明：只有本文件允许同时依赖多个业务模块的 api 层，用于装配服务。
class AppCore {
  AppCore._({
    required this.prefs,
    required this.settings,
    required this.session,
  });

  final SharedPreferences prefs;
  final AppSettings settings;
  final SessionStore session;

  /// 主 Dio：带鉴权拦截器(Bearer 注入 / 401 刷新重试)
  late final Dio dio;

  /// 裸 Dio：无拦截器。令牌刷新与 401 重试必须走它——
  /// QueuedInterceptor 的 error 队列是单槽串行的，在 onError 内再用主 Dio 发请求，
  /// 其响应会排在当前错误处理之后，互相等待导致永久挂起(切换服务器/令牌失效时卡在启动页)。
  late final Dio rawDio;
  late final AuthService auth;
  late final AiService ai;
  late final ConversationService conversation;
  late final RagService rag;
  late final AgentService agent;
  late final LifeService life;
  late final UpdateService update;

  static Future<AppCore> create() async {
    final prefs = await SharedPreferences.getInstance();
    final settings = AppSettings(prefs)..load();
    final core = AppCore._(
      prefs: prefs,
      settings: settings,
      session: SessionStore(prefs)..load(),
    );
    core._init();
    return core;
  }

  void _init() {
    final base = BaseOptions(
      baseUrl: settings.baseUrl,
      connectTimeout: const Duration(seconds: 10),
      sendTimeout: const Duration(seconds: 20),
      receiveTimeout: const Duration(seconds: 60),
    );
    rawDio = Dio(base);
    dio = Dio(base)
      ..interceptors.add(AuthInterceptor(this));
    auth = AuthService(dio, session, rawDio);
    ai = AiService(dio);
    conversation = ConversationService(dio);
    rag = RagService(dio);
    agent = AgentService(dio);
    life = LifeService(dio);
    // 应用更新走独立 Dio(公开静态资源, 不经鉴权拦截器)
    update = UpdateService();
  }

  /// 修改服务器地址（设置页）
  void updateBaseUrl(String url) {
    settings.setBaseUrl(url);
    dio.options.baseUrl = url;
    rawDio.options.baseUrl = url;
  }

  /// 将异常转为可读提示
  String errText(Object e) => apiErrorMessage(e);
}
