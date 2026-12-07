/// 全局常量
class AppConstants {
  AppConstants._();

  /// 默认后端地址（线上：nginx 反代 /base_server/ → server:6666）
  static const String defaultBaseUrl = 'https://shiyeji.vip/base_server';

  /// 桌面布局断点：窗口宽度达到该值后使用「侧栏 + 宽内容区」布局
  static const double desktopBreakpoint = 900;

  /// 桌面端对话内容最大宽度（保证长行可读）
  static const double desktopContentMaxWidth = 860;

  /// 桌面端左侧栏宽度
  static const double desktopSidebarWidth = 288;
}
