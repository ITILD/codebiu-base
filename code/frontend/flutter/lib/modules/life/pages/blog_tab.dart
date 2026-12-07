import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import 'blog_detail_page.dart';
import 'blog_editor_page.dart';
import 'life_home_page.dart';

/// 博客页：个人文章 / 公开广场（只读）/ 共享群组（按群组共享）
///
/// 范围切换与群组选择由 LifeHomePage 顶部统一控制；本页只按 LifeProvider.scope 渲染。
class BlogTab extends StatefulWidget {
  const BlogTab({super.key});

  @override
  State<BlogTab> createState() => _BlogTabState();
}

class _BlogTabState extends State<BlogTab> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<LifeProvider>().loadBlog();
    });
  }

  Future<void> _openEditor([BlogPost? post]) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => BlogEditorPage(post: post)));
  }

  Future<void> _openDetail(BlogPost post, {required bool editable}) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => BlogDetailPage(post: post, editable: editable)));
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final scheme = Theme.of(context).colorScheme;
    final life = context.watch<LifeProvider>();
    final posts = life.posts;
    final scope = life.scope;
    final isPublic = scope == 'public';
    final isShared = life.isShared;
    final moduleOff = isShared && !life.moduleEnabled('blog');

    return Scaffold(
      floatingActionButton: isPublic || moduleOff
          ? null
          : FloatingActionButton.extended(
              onPressed: () => _openEditor(),
              icon: const Icon(Icons.edit_outlined),
              label: Text(isShared ? '写文章到群组' : '写文章'),
            ),
      body: RefreshIndicator(
        onRefresh: () => context.read<LifeProvider>().loadBlog(),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 96),
          children: [
            if (isShared && life.activeGroup != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Text(
                  '当前群组：${life.activeGroup!.name} · 成员的文章互相可见',
                  style: TextStyle(
                      fontSize: 12, color: scheme.onSurfaceVariant),
                ),
              ),
            if (moduleOff)
              const ModuleDisabledHint(module: '博客')
            else if (life.blogLoading && posts.isEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 48),
                child: Center(child: CircularProgressIndicator(strokeWidth: 2.4)),
              )
            else if (posts.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 40),
                child: Column(
                  children: [
                    Icon(Icons.article_outlined,
                        size: 44,
                        color: scheme.onSurfaceVariant.withValues(alpha: 0.5)),
                    const SizedBox(height: 10),
                    Text(
                        isPublic
                            ? '广场还没有公开文章'
                            : (isShared
                                ? '群组里还没有文章，写一篇吧'
                                : '还没有文章，写一篇吧'),
                        style: TextStyle(
                            fontSize: 13, color: scheme.onSurfaceVariant)),
                  ],
                ),
              )
            else
              ...posts.map((p) => _PostCard(
                    post: p,
                    showOwner: isPublic || isShared,
                    onTap: () => _openDetail(p, editable: !isPublic),
                  )),
          ],
        ),
      ),
    );
  }
}

class _PostCard extends StatelessWidget {
  const _PostCard({
    required this.post,
    required this.onTap,
    this.showOwner = false,
  });

  final BlogPost post;
  final VoidCallback onTap;
  final bool showOwner;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final owner = post.ownerName ?? '';
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  _StatusChip(
                    label: post.isPrivate
                        ? '隐秘'
                        : (post.groupId != null ? '共享' : (post.isPublic ? '已发布' : '草稿')),
                    color: post.isPrivate
                        ? scheme.tertiary
                        : (post.groupId != null
                            ? scheme.secondary
                            : (post.isPublic
                                ? scheme.primary
                                : scheme.onSurfaceVariant)),
                    filled: post.isPublic || post.isPrivate,
                  ),
                  if (showOwner && owner.isNotEmpty) ...[
                    const SizedBox(width: 8),
                    Icon(Icons.person_outline_rounded,
                        size: 13, color: scheme.onSurfaceVariant),
                    const SizedBox(width: 3),
                    Expanded(
                      child: Text(owner,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                              fontSize: 11.5,
                              color: scheme.onSurfaceVariant)),
                    ),
                  ] else
                    const Spacer(),
                  Text(post.dateLabel,
                      style: TextStyle(
                          fontSize: 11.5, color: scheme.onSurfaceVariant)),
                ],
              ),
              const SizedBox(height: 8),
              Text(post.title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                      fontSize: 15.5, fontWeight: FontWeight.w600, height: 1.35)),
              if (post.summary.isNotEmpty) ...[
                const SizedBox(height: 4),
                Text(post.summary,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                        fontSize: 12.5,
                        color: scheme.onSurfaceVariant,
                        height: 1.45)),
              ],
              if (post.tags.isNotEmpty) ...[
                const SizedBox(height: 8),
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  children: [
                    for (final t in post.tags.take(4))
                      Text('# $t',
                          style: TextStyle(
                              fontSize: 11,
                              color: scheme.primary.withValues(alpha: 0.8))),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip(
      {required this.label, required this.color, required this.filled});

  final String label;
  final Color color;
  final bool filled;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
      decoration: BoxDecoration(
        color: filled ? color.withValues(alpha: 0.12) : scheme.onSurface.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 10.5,
          fontWeight: FontWeight.w600,
          color: filled ? color : scheme.onSurfaceVariant,
        ),
      ),
    );
  }
}
