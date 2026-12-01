/// 全局常量
class AppConstants {
  AppConstants._();

  /// 默认后端地址（线上：nginx 反代 /base_server/ → server:6666）
  static const String defaultBaseUrl = 'https://shiyeji.vip/base_server';

  /// 桌面端内容最大宽度：保持手机页面观感
  static const double phoneMaxWidth = 460;
}
