// 应用内更新：发布清单模型 + 版本比较（对应 /download/app/latest.json）

/// 移动端发布信息（由 5-服务器管理/build-app.sh 生成并发布到 nginx 静态目录）
class AppRelease {
  AppRelease({
    required this.version,
    required this.build,
    required this.publishedAt,
    required this.notes,
    required this.force,
    this.android,
    this.ios,
  });

  final String version; // x.y.z
  final String build; // 构建号
  final String publishedAt;
  final List<String> notes;
  final bool force; // true=强制更新(不提供"稍后")
  final AndroidArtifact? android;
  final IosArtifact? ios;

  factory AppRelease.fromJson(Map<String, dynamic> json) => AppRelease(
        version: json['version']?.toString() ?? '',
        build: json['build']?.toString() ?? '',
        publishedAt: json['published_at']?.toString() ?? '',
        notes: (json['notes'] is List)
            ? (json['notes'] as List).map((e) => e.toString()).toList()
            : const [],
        force: json['force'] as bool? ?? false,
        android: json['android'] is Map
            ? AndroidArtifact.fromJson(
                (json['android'] as Map).cast<String, dynamic>())
            : null,
        ios: json['ios'] is Map
            ? IosArtifact.fromJson((json['ios'] as Map).cast<String, dynamic>())
            : null,
      );

  /// 版本 + 构建号的展示串
  String get label => build.isEmpty ? version : '$version ($build)';
}

/// Android 安装包
class AndroidArtifact {
  AndroidArtifact({
    required this.url,
    required this.sha256,
    required this.size,
  });

  final String url;
  final String sha256;
  final int size;

  factory AndroidArtifact.fromJson(Map<String, dynamic> json) => AndroidArtifact(
        url: json['url']?.toString() ?? '',
        sha256: json['sha256']?.toString() ?? '',
        size: (json['size'] as num?)?.toInt() ?? 0,
      );
}

/// iOS 安装信息（Ad Hoc / 企业签名: 通过 itms-services + manifest.plist 分发）
class IosArtifact {
  IosArtifact({
    required this.manifestUrl,
    this.url,
    this.sha256,
  });

  final String manifestUrl;
  final String? url; // ipa 直链(网页下载用)
  final String? sha256;

  factory IosArtifact.fromJson(Map<String, dynamic> json) => IosArtifact(
        manifestUrl: json['manifest_url']?.toString() ?? '',
        url: json['url']?.toString(),
        sha256: json['sha256']?.toString(),
      );
}

/// 语义化版本比较（忽略构建号；仅比较 x.y.z 数字段）
///
/// 返回 true 表示 [candidate] 严格新于 [current]。
bool isNewerVersion(String candidate, String current) {
  int? parse(String v) {
    final m = RegExp(r'^(\d+)\.(\d+)\.(\d+)').firstMatch(v.trim());
    if (m == null) return null;
    return int.parse(m.group(1)!) * 1000000 +
        int.parse(m.group(2)!) * 1000 +
        int.parse(m.group(3)!);
  }

  final a = parse(candidate);
  final b = parse(current);
  if (a == null || b == null) return false;
  return a > b;
}
