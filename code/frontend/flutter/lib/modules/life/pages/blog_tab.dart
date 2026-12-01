import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import 'blog_detail_page.dart';
import 'blog_editor_page.dart';

/// 博客页：我的文章（草稿/已发布） + 公开广场（只读）
class BlogTab extends StatefulWidget {
  const BlogTab({super.key});

  @override
  State<BlogTab> createState() => _BlogTabState();
}

class _BlogTabState extends State<BlogTab> with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  bool _square = false; // false=我的文章, true=公开广场

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<LifeProvider>().loadBlog();
    });
  }

  void _switchScope(bool square) {
    setState(() => _square = square);
    context.read<LifeProvider>().loadBlog(scope: square ? 'public' : 'mine');
  }

  Future<void> _openEditor([BlogPost? post]) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => BlogEditorPage(post: post)));
  }

  Future<void> _openDetail(BlogPost post) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => BlogDetailPage(post: post, editable: !_square)));
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final scheme = Theme.of(context).colorScheme;
    final life = context.watch<LifeProvider>();
    final posts = life.posts;

    return Scaffold(
      floatingActionButton: _square
          ? null
          : FloatingActionButton.extended(
              onPressed: () => _openEditor(),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('写文章'),
            ),
      body: RefreshIndicator(
        onRefresh: () =>
            context.read<LifeProvider>().loadBlog(scope: _square ? 'public' : 'mine'),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 96),
          children: [
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: false, label: Text('我的文章')),
                ButtonSegment(value: true, label: Text('公开广场')),
              ],
              selected: {_square},
              showSelectedIcon: false,
              onSelectionChanged: (s) => _switchScope(s.first),
            ),
            const SizedBox(height: 12),
            if (life.blogLoading && posts.isEmpty)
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
                    Text(_square ? '广场还没有公开文章' : '还没有文章，写一篇吧',
                        style: TextStyle(
                            fontSize: 13, color: scheme.onSurfaceVariant)),
                  ],
                ),
              )
            else
              ...posts.map((p) => _PostCard(
                    post: p,
                    onTap: () => _openDetail(p),
                  )),
          ],
        ),
      ),
    );
  }
}

class _PostCard extends StatelessWidget {
  const _PostCard({required this.post, required this.onTap});

  final BlogPost post;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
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
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                    decoration: BoxDecoration(
                      color: post.isPublic
                          ? scheme.primary.withValues(alpha: 0.1)
                          : scheme.onSurface.withValues(alpha: 0.05),
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      post.isPublic ? '已发布' : '草稿',
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w600,
                        color: post.isPublic
                            ? scheme.primary
                            : scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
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
