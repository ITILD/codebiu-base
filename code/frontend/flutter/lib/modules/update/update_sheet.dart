import 'dart:io' show Platform;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'update_provider.dart';

/// 应用更新弹层（底部弹出的 Material 3 sheet）
///
/// 状态驱动：available → downloading → ready → installing；
/// iOS 不下载，直接打开 itms-services 安装清单。
Future<void> showAppUpdateSheet(BuildContext context) async {
  final provider = context.read<UpdateProvider>();
  await showModalBottomSheet<void>(
    context: context,
    isDismissible: !(provider.release?.force ?? false),
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) => ChangeNotifierProvider.value(
      value: provider,
      child: const _UpdateSheet(),
    ),
  );
}

class _UpdateSheet extends StatelessWidget {
  const _UpdateSheet();

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final p = context.watch<UpdateProvider>();
    final release = p.release;

    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(Icons.system_update_alt_rounded,
                  color: scheme.primary, size: 22),
              const SizedBox(width: 8),
              Text('发现新版本',
                  style: TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w700)),
              const Spacer(),
              if (release != null)
                Text(release.label,
                    style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: scheme.primary)),
            ],
          ),
          const SizedBox(height: 12),
          if (release != null && release.notes.isNotEmpty)
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: scheme.onSurface.withValues(alpha: 0.03),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final n in release.notes)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('· ',
                              style: TextStyle(
                                  fontSize: 13, color: scheme.onSurfaceVariant)),
                          Expanded(
                            child: Text(n,
                                style: TextStyle(
                                    fontSize: 13,
                                    height: 1.5,
                                    color: scheme.onSurface)),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          const SizedBox(height: 16),
          _buildAction(context, p, scheme),
          if (p.error != null) ...[
            const SizedBox(height: 10),
            Text(p.error!,
                style: TextStyle(fontSize: 12, color: scheme.error)),
          ],
          if (Platform.isAndroid && p.status != UpdateStatus.ready) ...[
            const SizedBox(height: 8),
            Text('安装时需在系统弹窗中允许"安装未知应用"',
                style: TextStyle(
                    fontSize: 11.5,
                    color: scheme.onSurfaceVariant.withValues(alpha: 0.8))),
          ],
        ],
      ),
    );
  }

  Widget _buildAction(
      BuildContext context, UpdateProvider p, ColorScheme scheme) {
    switch (p.status) {
      case UpdateStatus.downloading:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(999),
              child: LinearProgressIndicator(value: p.progress, minHeight: 6),
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Text('${(p.progress * 100).toStringAsFixed(0)}%',
                    style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w600,
                        color: scheme.primary)),
                const Spacer(),
                TextButton(
                  onPressed: () {
                    p.cancelDownload();
                    Navigator.of(context).pop();
                  },
                  child: const Text('取消'),
                ),
              ],
            ),
          ],
        );
      case UpdateStatus.ready:
        return FilledButton.icon(
          onPressed: p.install,
          style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(46)),
          icon: const Icon(Icons.install_mobile_rounded, size: 20),
          label: const Text('立即安装'),
        );
      case UpdateStatus.installing:
        return FilledButton.icon(
          onPressed: null,
          icon: const SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2)),
          label: const Text('正在调起安装…'),
        );
      case UpdateStatus.failed:
        return Row(
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('关闭'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton(
                onPressed: p.startUpdate,
                child: const Text('重试'),
              ),
            ),
          ],
        );
      case UpdateStatus.available:
      case UpdateStatus.checking:
      case UpdateStatus.upToDate:
      case UpdateStatus.idle:
        return Row(
          children: [
            if (!(p.release?.force ?? false)) ...[
              Expanded(
                child: OutlinedButton(
                  onPressed: () {
                    p.dismiss();
                    Navigator.of(context).pop();
                  },
                  child: const Text('稍后'),
                ),
              ),
              const SizedBox(width: 10),
            ],
            Expanded(
              child: FilledButton(
                onPressed: p.startUpdate,
                style: FilledButton.styleFrom(
                    minimumSize: const Size.fromHeight(46)),
                child: Text(Platform.isIOS ? '安装更新' : '立即更新'),
              ),
            ),
          ],
        );
    }
  }
}
