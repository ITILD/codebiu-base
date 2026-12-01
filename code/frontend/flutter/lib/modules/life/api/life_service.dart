import 'package:dio/dio.dart';

import '../types/life.dart';

/// 生活三件套服务（前缀 /life，全部需 Bearer）
///
/// - 博客：/life/blog（scope=mine|public）
/// - 日程：/life/schedule（纯个人）
/// - 记账：/life/account + /life/account/summary（纯个人）
class LifeService {
  LifeService(this._dio);

  final Dio _dio;

  // ============================== 博客 ==============================

  Future<List<BlogPost>> blogPosts(
      {String scope = 'mine', String? keyword, int page = 1, int size = 100}) async {
    final resp = await _dio.get('/life/blog', queryParameters: {
      'page': page,
      'size': size,
      'scope': scope,
      if (keyword != null && keyword.isNotEmpty) 'keyword': keyword,
    });
    return _unwrap(resp.data).map(BlogPost.fromJson).toList();
  }

  Future<String> createPost({
    required String title,
    String summary = '',
    String contentMd = '',
    List<String> tags = const [],
    bool isPublic = false,
  }) async {
    final resp = await _dio.post('/life/blog', data: {
      'title': title,
      'summary': summary,
      'content_md': contentMd,
      'tags': tags,
      'is_public': isPublic,
    });
    return resp.data?['id']?.toString() ?? '';
  }

  Future<void> updatePost(String id, Map<String, dynamic> data) async {
    await _dio.put('/life/blog/$id', data: data);
  }

  Future<void> deletePost(String id) async {
    await _dio.delete('/life/blog/$id');
  }

  // ============================== 日程 ==============================

  Future<List<ScheduleEvent>> scheduleEvents({int page = 1, int size = 300}) async {
    final resp = await _dio.get('/life/schedule', queryParameters: {
      'page': page,
      'size': size,
    });
    return _unwrap(resp.data).map(ScheduleEvent.fromJson).toList();
  }

  Future<String> createEvent({
    required String title,
    required String eventDate,
    String? startTime,
    String? endTime,
    String note = '',
  }) async {
    final resp = await _dio.post('/life/schedule', data: {
      'title': title,
      'event_date': eventDate,
      'start_time': startTime,
      'end_time': endTime,
      'note': note,
    });
    return resp.data?['id']?.toString() ?? '';
  }

  Future<void> updateEvent(String id, Map<String, dynamic> data) async {
    await _dio.put('/life/schedule/$id', data: data);
  }

  Future<void> deleteEvent(String id) async {
    await _dio.delete('/life/schedule/$id');
  }

  // ============================== 记账 ==============================

  Future<List<AccountRecord>> accountRecords({int page = 1, int size = 200}) async {
    final resp = await _dio.get('/life/account', queryParameters: {
      'page': page,
      'size': size,
    });
    return _unwrap(resp.data).map(AccountRecord.fromJson).toList();
  }

  Future<AccountSummary> accountSummary(String month) async {
    final resp =
        await _dio.get('/life/account/summary', queryParameters: {'month': month});
    final data = resp.data;
    if (data is Map) return AccountSummary.fromJson(data.cast<String, dynamic>());
    return AccountSummary(
        month: month, income: 0, expense: 0, balance: 0, categories: const []);
  }

  Future<String> createRecord({
    required String kind,
    required String category,
    required double amount,
    required String occurredDate,
    String note = '',
  }) async {
    final resp = await _dio.post('/life/account', data: {
      'kind': kind,
      'category': category,
      'amount': amount,
      'occurred_date': occurredDate,
      'note': note,
    });
    return resp.data?['id']?.toString() ?? '';
  }

  Future<void> updateRecord(String id, Map<String, dynamic> data) async {
    await _dio.put('/life/account/$id', data: data);
  }

  Future<void> deleteRecord(String id) async {
    await _dio.delete('/life/account/$id');
  }

  // ============================== 工具 ==============================

  /// 分页响应 → items 列表
  List<Map<String, dynamic>> _unwrap(dynamic data) {
    final items = data is Map ? data['items'] : null;
    if (items is! List) return const [];
    return items
        .whereType<Map>()
        .map((e) => e.cast<String, dynamic>())
        .toList();
  }
}
