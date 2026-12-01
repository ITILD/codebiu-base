import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';
import 'package:url_launcher/url_launcher.dart';

import 'update_models.dart';

/// 应用内更新服务：拉取发布清单 / 下载 APK(校验 SHA-256) / 调起安装
///
/// 分发约定（与 5-服务器管理/build-app.sh 一致）：
///   清单: <前端同源>/download/app/latest.json
///   Android: 下载 apk → 校验 → 系统安装器(REQUEST_INSTALL_PACKAGES)
///   iOS: 打开 itms-services manifest(仅支持 Ad Hoc / 企业签名, App Store 版走商店更新)
///
/// 使用独立 Dio：安装包与清单均为公开静态资源，不经过业务鉴权拦截器。
class UpdateService {
  UpdateService()
      : _dio = Dio(BaseOptions(
          connectTimeout: const Duration(seconds: 10),
          receiveTimeout: const Duration(minutes: 10),
        ));

  final Dio _dio;

  /// 拉取发布清单（禁用缓存，避免拿到旧版本）
  Future<AppRelease> fetchRelease(String manifestUrl) async {
    final resp = await _dio.get(
      manifestUrl,
      options: Options(
        responseType: ResponseType.json,
        headers: {'Cache-Control': 'no-cache'},
      ),
    );
    final data = resp.data;
    if (data is! Map) {
      throw const FormatException('发布清单格式错误');
    }
    return AppRelease.fromJson(data.cast<String, dynamic>());
  }

  /// 下载 APK 到临时目录并校验 SHA-256
  ///
  /// [onProgress] 回调 (已接收字节, 总字节)
  Future<String> downloadApk(
    String url, {
    required String expectedSha256,
    required void Function(int received, int total) onProgress,
    CancelToken? cancelToken,
  }) async {
    final dir = await getTemporaryDirectory();
    final name = Uri.parse(url).pathSegments.last;
    final file = File('${dir.path}/$name');
    if (await file.exists()) await file.delete();

    await _dio.download(
      url,
      file.path,
      cancelToken: cancelToken,
      onReceiveProgress: onProgress,
    );

    if (expectedSha256.isNotEmpty) {
      final digest = await sha256.bind(file.openRead()).first;
      if (digest.toString().toLowerCase() != expectedSha256.toLowerCase()) {
        await file.delete();
        throw const FormatException('安装包校验失败(SHA-256 不匹配)');
      }
    }
    return file.path;
  }

  /// 调起系统安装器（Android 8+ 用户需在系统弹窗中允许"安装未知应用"）
  Future<void> installApk(String path) async {
    final result = await OpenFilex.open(path,
        type: 'application/vnd.android.package-archive');
    if (result.type != ResultType.done) {
      throw StateError('无法调起安装器: ${result.message}');
    }
  }

  /// iOS：通过 itms-services 打开 manifest，系统弹出安装确认
  Future<void> openIosManifest(String manifestUrl) async {
    final uri = Uri.parse(
        'itms-services://?action=download-manifest&url=${Uri.encodeComponent(manifestUrl)}');
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok) throw StateError('无法打开 iOS 安装清单');
  }
}
