import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:package_info_plus/package_info_plus.dart';

import '../../common/app_core.dart';
import 'update_models.dart';

/// 应用内更新状态机
enum UpdateStatus {
  idle, // 未开始
  checking, // 检查中
  upToDate, // 已是最新
  available, // 有新版本(待用户决定)
  downloading, // 下载中
  ready, // 下载完成, 待安装
  installing, // 安装中
  failed, // 失败(网络/校验/安装)
}

/// 应用更新状态管理
///
/// 清单地址 = 当前后端 baseUrl 的同源路径 `/download/app/latest.json`
/// （由 nginx 静态目录提供, 见 deveops/运维脚本/2-主服务/nginx*.conf）。
class UpdateProvider extends ChangeNotifier {
  UpdateProvider(this.core);

  final AppCore core;

  UpdateStatus status = UpdateStatus.idle;
  AppRelease? release;
  PackageInfo? packageInfo;
  String? error;

  int receivedBytes = 0;
  int totalBytes = 0;
  String? apkPath;

  CancelToken? _cancelToken;
  bool _prompted = false; // 静默检查时同一新版本只弹一次

  String get manifestUrl {
    final base = Uri.tryParse(core.settings.baseUrl);
    final origin = base != null && base.hasScheme && base.host.isNotEmpty
        ? base.origin
        : core.settings.baseUrl;
    return '$origin/download/app/latest.json';
  }

  double get progress =>
      totalBytes > 0 ? (receivedBytes / totalBytes).clamp(0.0, 1.0) : 0.0;

  /// 新版本判定：版本号严格更新；版本号相同则比较构建号
  bool get hasUpdate {
    final r = release;
    final p = packageInfo;
    if (r == null || p == null) return false;
    if (isNewerVersion(r.version, p.version)) return true;
    if (r.version == p.version && r.build.isNotEmpty) {
      final remoteBuild = int.tryParse(r.build);
      final localBuild = int.tryParse(p.buildNumber);
      if (remoteBuild != null && localBuild != null && remoteBuild > localBuild) {
        return true;
      }
    }
    return false;
  }

  /// 检查更新；返回是否有新版本（静默模式下失败不报错，仅记录日志）
  Future<bool> check({bool silent = false}) async {
    if (status == UpdateStatus.checking) return hasUpdate;
    status = UpdateStatus.checking;
    error = null;
    _notify();

    try {
      packageInfo ??= await PackageInfo.fromPlatform();
      release = await core.update.fetchRelease(manifestUrl);
      status = hasUpdate ? UpdateStatus.available : UpdateStatus.upToDate;
    } catch (e) {
      status = UpdateStatus.failed;
      error = '检查更新失败：$e';
      if (silent) debugPrint('[update] 静默检查失败: $e');
    }
    _notify();
    return hasUpdate;
  }

  /// 开始更新：Android 下载 APK；iOS 直接打开安装清单
  Future<void> startUpdate() async {
    final r = release;
    if (r == null) return;

    if (defaultTargetPlatform == TargetPlatform.iOS) {
      final manifest = r.ios?.manifestUrl;
      if (manifest == null || manifest.isEmpty) {
        status = UpdateStatus.failed;
        error = '该版本未提供 iOS 安装清单';
        _notify();
        return;
      }
      status = UpdateStatus.installing;
      _notify();
      try {
        await core.update.openIosManifest(manifest);
      } catch (e) {
        status = UpdateStatus.failed;
        error = '打开 iOS 安装清单失败：$e';
      }
      _notify();
      return;
    }

    final android = r.android;
    if (android == null) {
      status = UpdateStatus.failed;
      error = '该版本未提供 Android 安装包';
      _notify();
      return;
    }

    status = UpdateStatus.downloading;
    receivedBytes = 0;
    totalBytes = android.size;
    apkPath = null;
    _cancelToken = CancelToken();
    _notify();

    try {
      apkPath = await core.update.downloadApk(
        android.url,
        expectedSha256: android.sha256,
        cancelToken: _cancelToken,
        onProgress: (received, total) {
          receivedBytes = received;
          if (total > 0) totalBytes = total;
          _notify();
        },
      );
      status = UpdateStatus.ready;
    } catch (e) {
      status = UpdateStatus.failed;
      error = '下载失败：$e';
    }
    _notify();
  }

  /// 调起系统安装器（下载完成后）
  Future<void> install() async {
    final path = apkPath;
    if (path == null) return;
    status = UpdateStatus.installing;
    _notify();
    try {
      await core.update.installApk(path);
      // 安装器接管后应用通常会被系统重启; 不在此回退状态
    } catch (e) {
      status = UpdateStatus.failed;
      error = '安装失败：$e';
    }
    _notify();
  }

  /// 取消下载（用户点"稍后"时）
  void cancelDownload() {
    _cancelToken?.cancel('user cancelled');
    if (status == UpdateStatus.downloading) {
      status = UpdateStatus.available;
      _notify();
    }
  }

  /// 关闭弹层回到待更新状态
  void dismiss() {
    cancelDownload();
    status = release != null && hasUpdate
        ? UpdateStatus.available
        : UpdateStatus.idle;
    _notify();
  }

  /// 标记该版本已提示过（避免每次启动重复弹窗，用户可在设置里手动检查）
  void markPrompted() => _prompted = true;

  bool get prompted => _prompted;

  void _notify() {
    if (hasListeners) notifyListeners();
  }
}
