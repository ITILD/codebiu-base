import 'package:flutter/material.dart';

import 'blog_tab.dart';
import 'ledger_tab.dart';
import 'schedule_tab.dart';

/// 生活三件套主页：博客 / 日程 / 记账 三个子页（Material 3 顶部页签）
///
/// LifeProvider 在应用根部注册（app.dart），子页直接 context.watch/read。
class LifeHomePage extends StatelessWidget {
  const LifeHomePage({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('生活三件套'),
          bottom: const TabBar(
            tabs: [
              Tab(text: '博客'),
              Tab(text: '日程'),
              Tab(text: '记账'),
            ],
          ),
        ),
        body: const TabBarView(
          children: [
            BlogTab(),
            ScheduleTab(),
            LedgerTab(),
          ],
        ),
      ),
    );
  }
}
