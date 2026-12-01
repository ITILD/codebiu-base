import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/life_provider.dart';
import '../types/life.dart';
import '../../../common/services/api_error.dart';

/// 写文章 / 编辑文章：AppBar 提供「存草稿」与「发布」两个显式动作
class BlogEditorPage extends StatefulWidget {
  const BlogEditorPage({super.key, this.post});

  final BlogPost? post;

  @override
  State<BlogEditorPage> createState() => _BlogEditorPageState();
}

class _BlogEditorPageState extends State<BlogEditorPage> {
  late final TextEditingController _title;
  late final TextEditingController _summary;
  late final TextEditingController _tags;
  late final TextEditingController _content;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final p = widget.post;
    _title = TextEditingController(text: p?.title ?? '');
    _summary = TextEditingController(text: p?.summary ?? '');
    _tags = TextEditingController(text: p?.tags.join(', ') ?? '');
    _content = TextEditingController(text: p?.contentMd ?? '');
  }

  @override
  void dispose() {
    _title.dispose();
    _summary.dispose();
    _tags.dispose();
    _content.dispose();
    super.dispose();
  }

  List<String> _parseTags() => _tags.text
      .split(RegExp(r'[,，]'))
      .map((e) => e.trim())
      .where((e) => e.isNotEmpty)
      .toList();

  Future<void> _save({required bool publish}) async {
    final title = _title.text.trim();
    if (title.isEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请填写标题')));
      return;
    }
    if (_content.text.trim().isEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请填写正文')));
      return;
    }
    setState(() => _saving = true);
    try {
      await context.read<LifeProvider>().savePost(
            id: widget.post?.id,
            title: title,
            summary: _summary.text.trim(),
            contentMd: _content.text,
            tags: _parseTags(),
            isPublic: publish,
          );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(publish ? '已发布到公开广场' : '已存为草稿')));
      Navigator.of(context).pop();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('保存失败：${apiErrorMessage(e)}')));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final published = widget.post?.isPublic ?? false;

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.post == null ? '写文章' : '编辑文章'),
        actions: [
          TextButton(
            onPressed: _saving ? null : () => _save(publish: false),
            child: const Text('存草稿'),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 8),
            child: FilledButton(
              onPressed: _saving ? null : () => _save(publish: true),
              child: Text(published ? '保存并发布' : '发布'),
            ),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
        children: [
          TextField(
            controller: _title,
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
            decoration: const InputDecoration(
              hintText: '标题',
              border: InputBorder.none,
            ),
          ),
          TextField(
            controller: _summary,
            style: const TextStyle(fontSize: 13.5),
            decoration: InputDecoration(
              hintText: '一句话摘要(可选)',
              border: InputBorder.none,
              hintStyle:
                  TextStyle(fontSize: 13.5, color: scheme.onSurfaceVariant),
            ),
          ),
          TextField(
            controller: _tags,
            style: const TextStyle(fontSize: 13),
            decoration: InputDecoration(
              hintText: '标签(逗号分隔)',
              border: InputBorder.none,
              isDense: true,
              hintStyle: TextStyle(fontSize: 13, color: scheme.onSurfaceVariant),
            ),
          ),
          const Divider(height: 24),
          TextField(
            controller: _content,
            maxLines: null,
            minLines: 12,
            keyboardType: TextInputType.multiline,
            style: const TextStyle(fontSize: 14.5, height: 1.75),
            decoration: const InputDecoration(
              hintText: '正文(Markdown)',
              border: InputBorder.none,
            ),
          ),
        ],
      ),
    );
  }
}
