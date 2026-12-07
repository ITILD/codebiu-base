import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import 'blog_editor_page.dart';

/// 文章阅读页：正文展示 + 发布/撤回/编辑/删除（仅自己的文章可操作）
class BlogDetailPage extends StatelessWidget {
  const BlogDetailPage({super.key, required this.post, required this.editable});

  final BlogPost post;
  final bool editable;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: const Text('文章'),
        actions: [
          if (editable) ...[
            if (editable && !post.isPrivate)
              IconButton(
                tooltip: post.isPublic ? '撤回为草稿' : '发布',
                onPressed: () async {
                  await context.read<LifeProvider>().togglePublish(post);
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                      content:
                          Text(post.isPublic ? '已撤回为草稿' : '已发布到公开广场')));
                  Navigator.of(context).pop();
                },
                icon: Icon(
                    post.isPublic
                        ? Icons.unpublished_outlined
                        : Icons.publish_rounded,
                    size: 20),
              ),
            IconButton(
              tooltip: '编辑',
              onPressed: () => Navigator.of(context).pushReplacement(
                  MaterialPageRoute<void>(
                      builder: (_) => BlogEditorPage(post: post))),
              icon: const Icon(Icons.edit_outlined, size: 20),
            ),
            IconButton(
              tooltip: '删除',
              onPressed: () => _confirmDelete(context),
              icon: Icon(Icons.delete_outline_rounded,
                  size: 20, color: scheme.error),
            ),
          ],
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
        children: [
          Row(
            children: [
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: post.isPrivate
                      ? scheme.tertiary.withValues(alpha: 0.12)
                      : (post.groupId != null
                          ? scheme.secondary.withValues(alpha: 0.12)
                          : (post.isPublic
                              ? scheme.primary.withValues(alpha: 0.1)
                              : scheme.onSurface.withValues(alpha: 0.05))),
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  post.isPrivate
                      ? '隐秘'
                      : (post.groupId != null
                          ? '共享'
                          : (post.isPublic ? '已发布' : '草稿')),
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: post.isPrivate
                        ? scheme.tertiary
                        : (post.groupId != null
                            ? scheme.secondary
                            : (post.isPublic
                                ? scheme.primary
                                : scheme.onSurfaceVariant)),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Text(post.dateLabel,
                  style: TextStyle(
                      fontSize: 12, color: scheme.onSurfaceVariant)),
              const Spacer(),
              if ((post.ownerName ?? '').isNotEmpty &&
                  (post.groupId != null || post.isPublic))
                Row(
                  children: [
                    Icon(Icons.person_outline_rounded,
                        size: 13, color: scheme.onSurfaceVariant),
                    const SizedBox(width: 3),
                    Text(post.ownerName!,
                        style: TextStyle(
                            fontSize: 12, color: scheme.onSurfaceVariant)),
                  ],
                ),
            ],
          ),
          const SizedBox(height: 12),
          Text(post.title,
              style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w700,
                  height: 1.35)),
          if (post.tags.isNotEmpty) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                for (final t in post.tags)
                  Text('# $t',
                      style: TextStyle(
                          fontSize: 12,
                          color: scheme.primary.withValues(alpha: 0.8))),
              ],
            ),
          ],
          const Divider(height: 32),
          // 正文（保留换行的纯文本渲染；基线不引入 Markdown 渲染依赖）
          SelectableText(
            post.contentMd.isEmpty ? '（暂无正文）' : post.contentMd,
            style: TextStyle(
                fontSize: 15, height: 1.85, color: scheme.onSurface),
          ),
        ],
      ),
    );
  }

  Future<void> _confirmDelete(BuildContext context) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('删除文章'),
        content: Text('确定删除「${post.title}」吗？'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('取消')),
          FilledButton(
            style: FilledButton.styleFrom(
                backgroundColor: Theme.of(ctx).colorScheme.error),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('删除'),
          ),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    await context.read<LifeProvider>().deletePost(post.id);
    if (!context.mounted) return;
    Navigator.of(context).pop();
  }
}
