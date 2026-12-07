import 'package:dio/dio.dart';

import '../types/life.dart';

/// 生活三件套服务（前缀 /life，全部需 Bearer）
///
/// - 博客：/life/blog（scope=mine|public|shared；隐秘 is_private 仅本人可见）
/// - 日程：/life/schedule（个人 / 群组共享）
/// - 记账：/life/account + /life/account/summary（个人 / 群组共享）
/// - 群组：/life/group（共享群组、邀请链接、成员管理）
/// - 起名：/life/baby-name（参考体系目录 / 严格程序推算）
class LifeService {
  LifeService(this._dio);

  final Dio _dio;

  // ============================== 群组 ==============================

  /// 我的共享群组列表
  Future<List<LifeGroup>> groups() async {
    final resp = await _dio.get('/life/group');
    final data = resp.data;
    if (data is! List) return const [];
    return data
        .whereType<Map>()
        .map((e) => LifeGroup.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  Future<LifeGroup> createGroup({
    required String name,
    List<String> modules = const ['blog'],
  }) async {
    final resp = await _dio.post('/life/group', data: {
      'name': name,
      'modules': modules,
    });
    return LifeGroup.fromJson(_map(resp.data));
  }

  Future<LifeGroup> renameGroup(String id, String name) async {
    final resp = await _dio.put('/life/group/$id', data: {'name': name});
    return LifeGroup.fromJson(_map(resp.data));
  }

  /// 共享模块开关（modules 为开启的模块列表）
  Future<LifeGroup> updateGroupSharing(String id, List<String> modules) async {
    final resp = await _dio.put('/life/group/$id/sharing', data: {
      'modules': modules,
    });
    return LifeGroup.fromJson(_map(resp.data));
  }

  /// 解散群组（仅群主）
  Future<void> dissolveGroup(String id) async {
    await _dio.delete('/life/group/$id');
  }

  /// 成员列表
  Future<List<LifeGroupMember>> members(String groupId) async {
    final resp = await _dio.get('/life/group/$groupId/members');
    final data = resp.data;
    if (data is! List) return const [];
    return data
        .whereType<Map>()
        .map((e) => LifeGroupMember.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  /// 移除成员（仅群主；不可移除自己）
  Future<void> removeMember(String groupId, String userId) async {
    await _dio.delete('/life/group/$groupId/members/$userId');
  }

  /// 搜索可邀请用户（排除已是成员的用户）
  Future<List<GroupUserOption>> searchUsers({
    required String keyword,
    required String groupId,
  }) async {
    final resp = await _dio.get('/life/group/user-search', queryParameters: {
      'keyword': keyword,
      'group_id': groupId,
    });
    final data = resp.data;
    if (data is! List) return const [];
    return data
        .whereType<Map>()
        .map((e) => GroupUserOption.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  /// 生成定向邀请（返回邀请链接 join_path，有效期默认 7 天）
  Future<GroupInvite> createInvite(String groupId,
      {required String userId, int expiresInDays = 7}) async {
    final resp = await _dio.post('/life/group/$groupId/invites', data: {
      'user_id': userId,
      'expires_in_days': expiresInDays,
    });
    return GroupInvite.fromJson(_map(resp.data));
  }

  /// 邀请预览
  Future<InvitePreview> previewInvite(String token) async {
    final resp = await _dio.get('/life/group/invite/$token');
    return InvitePreview.fromJson(_map(resp.data));
  }

  /// 接受邀请 → 群组
  Future<LifeGroup> acceptInvite(String token) async {
    final resp = await _dio.post('/life/group/invite/$token/accept');
    return LifeGroup.fromJson(_map(resp.data));
  }

  /// 拒绝邀请
  Future<void> declineInvite(String token) async {
    await _dio.post('/life/group/invite/$token/decline');
  }

  /// 合并个人数据到群组（隐秘内容不合并）
  Future<Map<String, dynamic>> importPersonal(String groupId) async {
    final resp = await _dio.post('/life/group/$groupId/import-personal');
    final data = resp.data;
    if (data is Map) return data.cast<String, dynamic>();
    return const {};
  }

  /// 指定日期的日程冲突（群组共享日程）
  Future<List<Map<String, dynamic>>> scheduleConflicts(String groupId,
      {required String date}) async {
    final resp = await _dio.get('/life/group/$groupId/conflicts',
        queryParameters: {'date': date});
    final data = resp.data;
    final list = data is Map ? data['conflicts'] : null;
    if (list is! List) return const [];
    return list
        .whereType<Map>()
        .map((e) => e.cast<String, dynamic>())
        .toList();
  }

  // ============================== 博客 ==============================

  /// scope: mine=个人 / public=公开广场 / shared=共享（需 groupId）
  Future<List<BlogPost>> blogPosts({
    String scope = 'mine',
    String? keyword,
    String? groupId,
    int page = 1,
    int size = 100,
  }) async {
    final resp = await _dio.get('/life/blog', queryParameters: {
      'page': page,
      'size': size,
      'scope': scope,
      if (keyword != null && keyword.isNotEmpty) 'keyword': keyword,
      if (groupId != null && groupId.isNotEmpty) 'group_id': groupId,
    });
    return _unwrap(resp.data).map(BlogPost.fromJson).toList();
  }

  Future<String> createPost({
    required String title,
    String summary = '',
    String contentMd = '',
    List<String> tags = const [],
    bool isPublic = false,
    bool isPrivate = false,
    String? groupId,
  }) async {
    final resp = await _dio.post('/life/blog', data: {
      'title': title,
      'summary': summary,
      'content_md': contentMd,
      'tags': tags,
      'is_public': isPublic,
      'is_private': isPrivate,
      'group_id': groupId,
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

  Future<List<ScheduleEvent>> scheduleEvents({
    String? groupId,
    int page = 1,
    int size = 300,
  }) async {
    final resp = await _dio.get('/life/schedule', queryParameters: {
      'page': page,
      'size': size,
      if (groupId != null && groupId.isNotEmpty) 'group_id': groupId,
    });
    return _unwrap(resp.data).map(ScheduleEvent.fromJson).toList();
  }

  Future<String> createEvent({
    required String title,
    required String eventDate,
    String? startTime,
    String? endTime,
    String note = '',
    bool isPrivate = false,
    String? groupId,
  }) async {
    final resp = await _dio.post('/life/schedule', data: {
      'title': title,
      'event_date': eventDate,
      'start_time': startTime,
      'end_time': endTime,
      'note': note,
      'is_private': isPrivate,
      'group_id': groupId,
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

  Future<List<AccountRecord>> accountRecords({
    String? groupId,
    int page = 1,
    int size = 200,
  }) async {
    final resp = await _dio.get('/life/account', queryParameters: {
      'page': page,
      'size': size,
      if (groupId != null && groupId.isNotEmpty) 'group_id': groupId,
    });
    return _unwrap(resp.data).map(AccountRecord.fromJson).toList();
  }

  Future<AccountSummary> accountSummary(String month, {String? groupId}) async {
    final resp = await _dio.get('/life/account/summary', queryParameters: {
      'month': month,
      if (groupId != null && groupId.isNotEmpty) 'group_id': groupId,
    });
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
    bool isPrivate = false,
    String? groupId,
  }) async {
    final resp = await _dio.post('/life/account', data: {
      'kind': kind,
      'category': category,
      'amount': amount,
      'occurred_date': occurredDate,
      'note': note,
      'is_private': isPrivate,
      'group_id': groupId,
    });
    return resp.data?['id']?.toString() ?? '';
  }

  Future<void> updateRecord(String id, Map<String, dynamic> data) async {
    await _dio.put('/life/account/$id', data: data);
  }

  Future<void> deleteRecord(String id) async {
    await _dio.delete('/life/account/$id');
  }

  // ============================== 宝宝起名 ==============================

  /// 起名参考体系目录（八种民俗参考，供向导多选）
  Future<List<BabyNameReference>> babyNameReferenceCatalog() async {
    final resp = await _dio.get('/life/baby-name/reference-catalog');
    final data = resp.data;
    if (data is! List) return const [];
    return data
        .whereType<Map>()
        .map((e) => BabyNameReference.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  /// 起名基础推算（后端规则引擎严格计算，不经过大模型）
  Future<String> computeBabyNameChart({
    required String surname,
    required String gender,
    required String birthDate,
    String birthTime = '',
    List<String> references = const [],
  }) async {
    final resp = await _dio.post('/life/baby-name/chart', data: {
      'surname': surname,
      'gender': gender,
      'birth_date': birthDate,
      'birth_time': birthTime,
      'references': references,
    });
    final data = resp.data;
    if (data is Map) return data['text']?.toString() ?? '';
    return '';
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

  Map<String, dynamic> _map(dynamic data) =>
      data is Map ? data.cast<String, dynamic>() : const <String, dynamic>{};
}
