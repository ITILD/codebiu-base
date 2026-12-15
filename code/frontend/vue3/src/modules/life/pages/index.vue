<!-- 生活三件套: 博客 / 日程 / 记账
  设计对齐主流应用:
  - 博客: 个人作品(草稿+已发布) / 公开广场(只读), 阅读用抽屉渲染 Markdown
  - 日程: 月历 + 当日议程(纯个人)
  - 记账: 月度概览 + 分类占比 + 按日流水 + 悬浮记一笔(纯个人)
-->
<template>
  <div p-3 md:p-4 w-full flex flex-col gap-3>
    <InkPageHead title="生活三件套" sub="写点东西、安排日程、记一笔账" seal="记" />

    <!-- 紧凑顶栏: 页签 + 数据范围(个人/公开/共享)，移动端单行 -->
    <div class="life-topbar">
      <div class="life-tabbar" role="tablist">
        <button
          v-for="t in tabs" :key="t.name" type="button" role="tab"
          class="life-tab" :class="{ 'is-active': activeTab === t.name }"
          :aria-selected="activeTab === t.name"
          @click="activeTab = t.name"
        >
          {{ t.label }}
        </button>
      </div>
      <div class="life-actions">
        <!-- 桌面: 分段控件 + 群组下拉 -->
        <div class="desktop-scope">
          <div class="scope-seg">
            <template v-if="activeTab === 'blog'">
              <button
                type="button" class="scope-btn"
                :class="{ 'is-active': !isGroupView && blogScope === 'mine' }"
                @click="setScope('mine')"
              >个人</button>
              <button
                type="button" class="scope-btn"
                :class="{ 'is-active': !isGroupView && blogScope === 'public' }"
                @click="setScope('public')"
              >公开</button>
            </template>
            <button
              v-else type="button" class="scope-btn"
              :class="{ 'is-active': !isGroupView }"
              @click="setScope('mine')"
            >个人</button>
            <button
              type="button" class="scope-btn"
              :class="{ 'is-active': isGroupView }"
              @click="setScope('group')"
            >共享</button>
          </div>
          <el-select
            v-if="isGroupView" v-model="activeGroupId" size="small"
            class="group-select" @change="handleGroupChange"
          >
            <el-option v-for="g in groups" :key="g.id" :label="g.name" :value="g.id" />
          </el-select>
          <span v-if="isGroupView && activeGroup" class="group-meta">{{ activeGroup.member_count }} 人</span>
          <el-button link size="small" class="group-manage-btn" @click="groupDialogRef?.open()">
            <el-icon><UserFilled /></el-icon><span class="group-manage-label">群组</span>
          </el-button>
        </div>

        <!-- 手机: 收成一个紧凑下拉，保证顶栏单行 -->
        <el-dropdown class="mobile-scope" trigger="click" @command="handleScopeCommand">
          <button type="button" class="scope-trigger">
            <span class="scope-trigger-text">{{ mobileScopeLabel }}</span>
            <el-icon class="scope-trigger-caret"><ArrowDown /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="mine">
                个人
              </el-dropdown-item>
              <el-dropdown-item v-if="activeTab === 'blog'" command="public">公开</el-dropdown-item>
              <el-dropdown-item
                v-for="g in groups" :key="g.id" :command="`group:${g.id}`" divided
              >
                共享 · {{ g.name }}
              </el-dropdown-item>
              <el-dropdown-item v-if="!groups.length" command="manage" divided>
                创建或加入群组…
              </el-dropdown-item>
              <el-dropdown-item v-else command="manage" divided>群组管理</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <!-- 仅保留一套页签(上方自定义顶栏)，这里按状态渲染内容，避免重复表头 -->
    <div class="life-pane">
      <!-- ============================== 博客 ============================== -->
      <div v-if="activeTab === 'blog'">
        <div v-if="isGroupView && !groupModuleEnabled" class="module-off">
          <el-icon><Lock /></el-icon>
          <div>
            <span class="module-off-title">群主未开启「{{ moduleLabelOfTab }}」共享</span>
            <span class="module-off-desc">该模块的共享内容对成员不可见，数据不会删除。</span>
          </div>
        </div>
        <template v-else>
        <div class="pane-toolbar">
          <el-input
            v-model="blogKeyword" clearable class="pane-search" :prefix-icon="Search"
            :placeholder="isGroupView ? '搜索群组文章' : (blogScope === 'mine' ? '搜索个人文章' : '搜索公开文章')"
            @keyup.enter="loadBlog(1)" @clear="loadBlog(1)"
          />
          <el-button v-if="isGroupView || blogScope === 'mine'" type="primary" @click="blogDialogRef?.open()">
            <el-icon mr-1><Plus /></el-icon>写文章
          </el-button>
        </div>

        <!-- 个人作品: 卡片(草稿/已发布状态清晰区分) -->
        <template v-if="!isGroupView && blogScope === 'mine'">
          <div v-loading="blogLoading" grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3>
            <div
              v-for="post in blogPosts" :key="post.id"
              flex flex-col gap-2.5 p-4 rounded-2xl bg-note-card shadow-note
              hover:shadow-note-hover hover:-translate-y-0.5 note-transition cursor-pointer
              @click="openBlogDetail(post)"
            >
              <div flex items-center gap-2>
                <el-tag :type="post.is_public ? 'success' : 'info'" size="small" effect="plain">
                  {{ post.is_public ? '已发布' : '草稿' }}
                </el-tag>
                <el-tag v-if="post.group_id" size="small" type="warning" effect="plain">共享</el-tag>
                <el-tag v-if="post.is_private" size="small" type="info" effect="plain">隐秘</el-tag>
                <span text-xs text-note-sub>{{ formatDate(post.updated_at) }}</span>
              </div>
              <span v-ellipsis font-medium text-note text-base leading-snug>{{ post.title }}</span>
              <p v-ellipsis:2 text-sm text-note-sub leading-relaxed m-0 min-h-10>
                {{ post.summary || post.excerpt || '暂无摘要' }}
              </p>
              <div flex flex-wrap gap-1 min-h-6>
                <el-tag v-for="t in post.tags.slice(0, 3)" :key="t" size="small" effect="plain">
                  # {{ t }}
                </el-tag>
                <el-tag v-if="post.project_name" size="small" type="info" effect="plain" :title="`所属知识库: ${post.project_name}`">
                  {{ post.project_name }}
                </el-tag>
              </div>
              <div flex items-center justify-between pt-2 border-t border-note>
                <span text-xs text-note-sub>阅读全文</span>
                <div flex items-center gap-2 @click.stop>
                  <el-button link type="primary" size="small" @click="blogDialogRef?.open(post)">
                    编辑
                  </el-button>
                  <el-button link type="primary" size="small" @click="handleMoveBlog(post)">迁移</el-button>
                  <el-button
                    link :type="post.is_public ? 'warning' : 'success'" size="small"
                    @click="togglePublish(post)"
                  >
                    {{ post.is_public ? '撤回' : '发布' }}
                  </el-button>
                  <el-button link type="danger" size="small" @click="handleDeleteBlog(post)">
                    删除
                  </el-button>
                </div>
              </div>
            </div>
          </div>
          <el-empty v-if="!blogLoading && !blogPosts.length" description="还没有文章, 写一篇吧">
            <el-button type="primary" @click="blogDialogRef?.open()">写文章</el-button>
          </el-empty>
        </template>

        <!-- 公开广场 / 群组共享: 信息流(群组可管理自己的文章) -->
        <template v-else>
          <div v-loading="blogLoading" flex flex-col gap-3 max-w-3xl>
            <div
              v-for="post in blogPosts" :key="post.id"
              flex flex-col gap-2 p-5 rounded-2xl bg-note-card shadow-note
              hover:shadow-note-hover note-transition cursor-pointer
              @click="openBlogDetail(post)"
            >
              <div flex items-center gap-2>
                <span text-base font-medium text-note>{{ post.title }}</span>
                <el-tag v-if="isGroupView" size="small" effect="plain">
                  {{ post.owner_name || '成员' }}
                </el-tag>
                <el-tag v-if="post.is_public" size="small" type="success" effect="plain">公开</el-tag>
                <el-tag v-if="post.is_private" size="small" type="info" effect="plain">隐秘</el-tag>
              </div>
              <p v-ellipsis:2 text-sm text-note-sub leading-relaxed m-0>
                {{ post.summary || post.excerpt || '暂无摘要' }}
              </p>
              <div flex flex-wrap gap-1>
                <el-tag v-for="t in post.tags.slice(0, 4)" :key="t" size="small" effect="plain">
                  # {{ t }}
                </el-tag>
              </div>
              <div flex items-center gap-2>
                <span text-xs text-note-sub>{{ formatDate(post.updated_at) }}</span>
                <div v-if="isGroupView && post.owner_user_id === currentUserId" flex-1 flex justify-end gap-2
                  @click.stop>
                  <el-button link type="primary" size="small" @click="blogDialogRef?.open(post)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="handleDeleteBlog(post)">删除</el-button>
                </div>
              </div>
            </div>
            <el-empty
              v-if="!blogLoading && !blogPosts.length"
              :description="isGroupView ? '群组里还没有共享文章' : '广场还没有公开文章'"
            />
          </div>
        </template>

        <div mt-3 flex flex-wrap justify-center sm:justify-end>
          <el-pagination v-model:current-page="blogPagination.page" v-model:page-size="blogPagination.size"
            :total="blogTotal" layout="total, prev, pager, next" @current-change="loadBlog()" />
        </div>
        </template>
      </div>

      <!-- ============================== 日程 ============================== -->
      <div v-else-if="activeTab === 'schedule'">
        <div v-if="isGroupView && !groupModuleEnabled" class="module-off">
          <el-icon><Lock /></el-icon>
          <div>
            <span class="module-off-title">群主未开启「{{ moduleLabelOfTab }}」共享</span>
            <span class="module-off-desc">该模块的共享内容对成员不可见，数据不会删除。</span>
          </div>
        </div>
        <template v-else>
        <div grid grid-cols-1 lg:grid-cols-[380px_1fr] gap-4>
          <!-- 月历: 有日程的日期显示圆点 -->
          <div rounded-2xl bg-note-card shadow-note p-3 overflow-hidden>
            <el-calendar v-model="schedCursor" class="life-calendar">
              <template #date-cell="{ data }">
                <div class="cal-cell" :class="{ 'is-selected': data.day === selectedDate }">
                  <span>{{ data.day.slice(-2) }}</span>
                  <div v-if="eventsByDate.get(data.day)?.length" class="cal-dots">
                    <span
                      v-for="ev in eventsByDate.get(data.day)!.slice(0, 3)" :key="ev.id"
                      class="cal-dot" :class="{ 'is-done': isPastEvent(ev) }"
                    />
                  </div>
                </div>
              </template>
            </el-calendar>
          </div>

          <!-- 当日议程 -->
          <div rounded-2xl bg-note-card shadow-note p-4 flex flex-col gap-3 min-h-80>
            <div flex items-center gap-2>
              <div flex flex-col>
                <span text-base font-medium text-note>{{ selectedDateLabel }}</span>
                <span text-xs text-note-sub>
                  {{ selectedDayEvents.length }} 项日程
                </span>
              </div>
              <el-tag v-if="selectedDate === todayStr" size="small" type="warning" effect="plain">
                今天
              </el-tag>
              <div flex-1 />
              <el-button type="primary" size="small" @click="schedDialogRef?.open(undefined, selectedDate)">
                <el-icon mr-1><Plus /></el-icon>新建日程
              </el-button>
            </div>

            <!-- 群组: 当天时间冲突提示 -->
            <el-alert
              v-if="isGroupView && conflicts.length" type="warning" :closable="false" show-icon
            >
              <template #title>
                <span>{{ selectedDateLabel }}有 {{ conflicts.length }} 处时间冲突</span>
              </template>
              <div flex flex-col gap-1 mt-1>
                <span v-for="(c, i) in conflicts.slice(0, 4)" :key="i" text-xs leading-relaxed>
                  {{ c.a.owner_name }}「{{ c.a.title }}」{{ c.a.start_time }}-{{ c.a.end_time }}
                  ×
                  {{ c.b.owner_name }}「{{ c.b.title }}」{{ c.b.start_time }}-{{ c.b.end_time }}
                  <span text-note-sub>（重叠 {{ c.overlap_start }}-{{ c.overlap_end }}）</span>
                </span>
              </div>
            </el-alert>

            <div v-loading="schedLoading" flex flex-col gap-2 flex-1>
              <div
                v-for="ev in selectedDayEvents" :key="ev.id"
                flex items-start gap-3 p-3 rounded-xl bg-note-tint
                hover:shadow-note-hover note-transition
              >
                <div w-16 shrink-0 text-xs text-note-sub text-center pt-0.5 leading-5>
                  <template v-if="ev.start_time">
                    {{ ev.start_time }}
                    <br v-if="ev.end_time">
                    <span v-if="ev.end_time">{{ ev.end_time }}</span>
                  </template>
                  <span v-else>全天</span>
                </div>
                <div min-w-0 flex-1 flex flex-col gap-0.5>
                  <div flex items-center gap-2>
                    <span font-medium text-note :class="{ 'line-through opacity-60': isPastEvent(ev) }">
                      {{ ev.title }}
                    </span>
                    <el-tag v-if="isGroupView" size="small" effect="plain">
                      {{ ev.owner_name || '成员' }}
                    </el-tag>
                    <el-tag v-if="ev.is_private" size="small" type="info" effect="plain">隐秘</el-tag>
                  </div>
                  <p v-if="ev.note" v-ellipsis:2 text-xs text-note-sub m-0>{{ ev.note }}</p>
                </div>
                <div flex items-center gap-1 shrink-0>
                  <el-button link type="primary" size="small" @click="schedDialogRef?.open(ev)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="handleDeleteSchedule(ev)">删除</el-button>
                </div>
              </div>
              <el-empty
                v-if="!schedLoading && !selectedDayEvents.length"
                description="这天没有安排" :image-size="72"
              />
            </div>
          </div>
        </div>
        </template>
      </div>

      <!-- ============================== 记账 ============================== -->
      <div v-else>
        <div v-if="isGroupView && !groupModuleEnabled" class="module-off">
          <el-icon><Lock /></el-icon>
          <div>
            <span class="module-off-title">群主未开启「{{ moduleLabelOfTab }}」共享</span>
            <span class="module-off-desc">该模块的共享内容对成员不可见，数据不会删除。</span>
          </div>
        </div>
        <template v-else>
        <!-- 月度概览 -->
        <div
          v-loading="summaryLoading"
          rounded-2xl bg-note-card shadow-note p-5 mb-4
          flex flex-wrap items-center gap-6
        >
          <div flex items-center gap-3>
            <el-date-picker
              v-model="acctMonth" type="month" value-format="YYYY-MM"
              placeholder="月份" :clearable="false" class="w-32"
              @change="loadAcctAll(1)"
            />
          </div>
          <div flex flex-col>
            <span text-xs text-note-sub>{{ isGroupView ? '群组本月结余' : '本月结余' }}</span>
            <span text-3xl font-semibold text-note-green tabular-nums>
              ¥{{ (summary?.balance ?? 0).toFixed(2) }}
            </span>
          </div>
          <div flex-1 />
          <div flex items-center gap-8>
            <div flex flex-col items-end>
              <span text-xs text-note-sub>收入</span>
              <span text-lg font-medium text-note-green tabular-nums>
                +{{ (summary?.income ?? 0).toFixed(2) }}
              </span>
            </div>
            <div flex flex-col items-end>
              <span text-xs text-note-sub>支出</span>
              <span text-lg font-medium class="text-[var(--el-color-danger)] tabular-nums">
                -{{ (summary?.expense ?? 0).toFixed(2) }}
              </span>
            </div>
          </div>
        </div>

        <!-- 群组: 成员分摊(合并统计但仍看得出谁花了多少) -->
        <div v-if="isGroupView && summary?.by_member?.length" class="member-split">
          <span class="member-split-label">成员分摊</span>
          <div flex flex-wrap gap-2>
            <div v-for="m in summary.by_member" :key="m.user_id" class="member-chip">
              <span class="member-avatar-sm">{{ m.name.slice(0, 1) }}</span>
              <span text-sm>{{ m.name }}</span>
              <span text-xs text-note-sub>支出 ¥{{ m.expense.toFixed(2) }}</span>
            </div>
          </div>
        </div>

        <div grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-4>
          <!-- 按日流水 -->
          <div flex flex-col gap-4>
            <div v-for="group in ledgerGroups" :key="group.date" flex flex-col gap-1.5>
              <div flex items-center justify-between px-1>
                <span text-sm font-medium text-note>{{ group.label }}</span>
                <span v-if="group.dayExpense" text-xs text-note-sub>
                    支出 ¥{{ group.dayExpense.toFixed(2) }}
                  </span>
              </div>
              <div
                v-for="row in group.items" :key="row.id"
                flex items-center gap-3 px-3.5 py-3 rounded-xl bg-note-card shadow-note
                hover:shadow-note-hover note-transition cursor-pointer
                @click="acctDialogRef?.open(row)"
              >
                <span class="ledger-dot" :style="{ background: categoryColor(row.category) }" />
                <div min-w-0 flex-1 flex flex-col>
                  <span text-sm text-note truncate>
                    {{ row.note || row.category }}
                    <el-tag v-if="isGroupView" size="small" effect="plain" ml-1>
                      {{ row.owner_name || '成员' }}
                    </el-tag>
                    <el-tag v-if="row.is_private" size="small" type="info" effect="plain" ml-1>隐秘</el-tag>
                  </span>
                  <span text-xs text-note-sub>{{ row.category }}</span>
                </div>
                <span
                  text-sm font-medium tabular-nums
                  :class="row.kind === 'income' ? 'text-note-green' : 'text-[var(--el-color-danger)]'"
                >
                  {{ row.kind === 'income' ? '+' : '-' }}{{ row.amount.toFixed(2) }}
                </span>
                <el-button
                  link type="danger" size="small" class="ledger-del"
                  @click.stop="handleDeleteAcct(row)"
                >
                  删除
                </el-button>
              </div>
            </div>
            <el-empty
              v-if="!acctLoading && !accountRecords.length"
              description="这个月还没有记录, 记第一笔吧"
            />
          </div>

          <!-- 分类占比 -->
          <div flex flex-col gap-4>
            <div rounded-2xl bg-note-card shadow-note p-4>
              <div text-sm font-medium text-note mb-3>支出分类</div>
              <div v-if="expenseCategories.length" flex flex-col gap-3>
                <div v-for="c in expenseCategories" :key="c.category" flex flex-col gap-1.5>
                  <div flex items-center justify-between text-xs>
                    <span text-note>{{ c.category }}</span>
                    <span text-note-sub tabular-nums>¥{{ c.amount.toFixed(2) }}</span>
                  </div>
                  <div class="cat-track">
                    <div
                      class="cat-fill"
                      :style="{
                        width: `${pct(c.amount, summary?.expense ?? 0)}%`,
                        background: categoryColor(c.category),
                      }"
                    />
                  </div>
                </div>
              </div>
              <span v-else text-xs text-note-sub>本月暂无支出</span>
            </div>

            <div v-if="incomeCategories.length" rounded-2xl bg-note-card shadow-note p-4>
              <div text-sm font-medium text-note mb-3>收入分类</div>
              <div flex flex-col gap-2>
                <div
                  v-for="c in incomeCategories" :key="c.category"
                  flex items-center justify-between text-xs
                >
                  <span flex items-center gap-2 text-note>
                    <span class="ledger-dot" :style="{ background: categoryColor(c.category) }" />
                    {{ c.category }}
                  </span>
                  <span text-note-sub tabular-nums>¥{{ c.amount.toFixed(2) }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 记一笔悬浮按钮(主流记账应用的主操作入口) -->
        <button class="ledger-fab" type="button" @click="acctDialogRef?.open()">
          <el-icon :size="22"><Plus /></el-icon>
          <span>记一笔</span>
        </button>

        <div mt-4 flex flex-wrap justify-center sm:justify-end>
          <el-pagination
            v-model:current-page="acctPagination.page" v-model:page-size="acctPagination.size"
            :total="acctTotal" layout="total, prev, pager, next"
            @current-change="loadAccount()"
          />
        </div>
        </template>
      </div>
    </div>

    <!-- 博客阅读抽屉 -->
    <el-drawer v-model="blogReaderVisible" size="640px" :with-header="false">
      <div v-if="readingPost" flex flex-col gap-4 p-2>
        <div flex items-center justify-between>
          <el-button link @click="blogReaderVisible = false">
            <el-icon mr-1><ArrowLeft /></el-icon>返回
          </el-button>
          <el-tag v-if="readingPost.is_public" type="success" size="small" effect="plain">已发布</el-tag>
          <el-tag v-if="readingPost.is_private" type="info" size="small" effect="plain">隐秘</el-tag>
          <el-tag v-else-if="!readingPost.is_public" type="info" size="small" effect="plain">草稿</el-tag>
        </div>
        <h1 text-xl font-semibold text-note m-0 leading-snug>{{ readingPost.title }}</h1>
        <div flex flex-wrap items-center gap-2>
          <el-tag v-if="isGroupView" size="small" effect="plain">
            {{ readingPost.owner_name || '成员' }}
          </el-tag>
          <el-tag v-for="t in readingPost.tags" :key="t" size="small" effect="plain"># {{ t }}</el-tag>
          <el-tag v-if="readingPost.project_name" size="small" type="info" effect="plain">
            知识库: {{ readingPost.project_name }}
          </el-tag>
          <span text-xs text-note-sub>{{ formatDate(readingPost.updated_at) }}</span>
        </div>
        <el-divider m-0 />
        <!-- Markdown 渲染(消毒后 v-html); 博客图片为鉴权资源, 渲染后由 hydrateLifeImages 换成 blob 地址 -->
        <el-alert
          v-if="readingPost.content_missing"
          type="warning"
          :closable="false"
          show-icon
          title="正文文件已从知识库删除, 当前显示为兜底内容; 重新编辑保存可恢复"
          class="mb-2"
        />
        <div v-loading="readingLoading" ref="readingBodyRef" class="markdown-body" v-html="readingPostHtml" />
        <div
          v-if="isGroupView ? readingPost.owner_user_id === currentUserId : blogScope === 'mine'"
          flex justify-end gap-2 pt-2
        >
          <el-button
            v-if="readingPost.is_public" link type="warning"
            @click="togglePublish(readingPost); blogReaderVisible = false"
          >
            撤回发布
          </el-button>
          <el-button v-else type="primary" link @click="togglePublish(readingPost); blogReaderVisible = false">
            发布
          </el-button>
          <el-button link type="primary" @click="handleMoveBlog(readingPost)">迁移到知识库</el-button>
        </div>
      </div>
    </el-drawer>

    <!-- 编辑对话框(新建内容默认写入当前共享空间) -->
    <BlogEditDialog ref="blogDialogRef" :group-id="activeGroupId" @saved="loadBlog()" />
    <!-- 文章迁移到其他知识库(REQ-023): 复用知识库选择对话框, 迁移调用走博客接口 -->
    <LibraryMoveDialog
      ref="blogMoveDialogRef"
      :project-id="movingPost?.project_id ?? ''"
      :project-name="movingPost?.project_name ?? ''"
      :custom-move="moveBlogToProject"
      @moved="onBlogMoved"
    />
    <ScheduleEditDialog ref="schedDialogRef" :group-id="activeGroupId" @saved="loadSchedule()" />
    <AccountEditDialog ref="acctDialogRef" :group-id="activeGroupId" @saved="loadAcctAll()" />
    <GroupManageDialog ref="groupDialogRef" @changed="handleGroupChanged" />
  </div>
</template>

<script setup lang="ts">
import { Plus, Search, ArrowLeft, ArrowDown, UserFilled, Lock } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { marked } from 'marked'
import InkPageHead from '@/common/components/decor/InkPageHead.vue'
import { sanitizeHtml } from '@/common/utils/sanitize'
import { useAuthStore } from '@/common/stores/auth'
import { hydrateLifeImages, prepareLifeImageHtml } from '../utils/blogImage'
import {
  listBlog, deleteBlog, updateBlog, getBlog, moveBlog, listSchedule, deleteSchedule,
  listAccount, deleteAccount, getAccountSummary,
  listGroups, getGroupConflicts,
} from '../api/life'
import type {
  BlogPost, ScheduleEvent, AccountRecord, AccountSummary,
  LifeGroup, ScheduleConflict,
} from '../types'
import BlogEditDialog from '../components/BlogEditDialog.vue'
import LibraryMoveDialog from '@/modules/rag/components/LibraryMoveDialog.vue'
import ScheduleEditDialog from '../components/ScheduleEditDialog.vue'
import AccountEditDialog from '../components/AccountEditDialog.vue'
import GroupManageDialog from '../components/GroupManageDialog.vue'

const activeTab = ref('blog')
const todayStr = new Date().toISOString().slice(0, 10)

/** 顶栏页签 */
const tabs = [
  { name: 'blog', label: '博客' },
  { name: 'schedule', label: '日程' },
  { name: 'account', label: '记账' },
]

const authStore = useAuthStore()
const route = useRoute()
const currentUserId = computed(() => authStore.authState.user.id)

// ============================== 共享空间 ==============================
const groups = ref<LifeGroup[]>([])
const activeGroupId = ref('')
const activeGroup = computed(() => groups.value.find((g) => g.id === activeGroupId.value) || null)
const isGroupView = computed(() => !!activeGroupId.value)
/** 当前页签对应的共享模块与群组是否已开启 */
type ModuleKey = 'blog' | 'schedule' | 'account'
const moduleKey = computed<ModuleKey>(() => activeTab.value as ModuleKey)
const groupModuleEnabled = computed(() =>
  !isGroupView.value || (activeGroup.value?.modules || []).includes(moduleKey.value),
)
const moduleLabelOfTab = computed(
  () => tabs.find((t) => t.name === moduleKey.value)?.label || '',
)
const groupDialogRef = ref<InstanceType<typeof GroupManageDialog>>()
const conflicts = ref<ScheduleConflict[]>([])
/** 点了「共享」但还没有群组时, 建群完成后自动切到共享空间 */
const pendingShare = ref(false)
let conflictSeq = 0

const loadGroups = async () => {
  try {
    groups.value = await listGroups()
    if (activeGroupId.value && !groups.value.some((g) => g.id === activeGroupId.value)) {
      activeGroupId.value = ''
    }
  } catch (error) {
    console.error('加载群组失败:', error)
  }
}

const loadConflicts = async () => {
  if (!isGroupView.value || !groupModuleEnabled.value) {
    conflicts.value = []
    return
  }
  const seq = ++conflictSeq
  try {
    const res = await getGroupConflicts(activeGroupId.value, selectedDate.value)
    if (seq === conflictSeq) conflicts.value = res.conflicts
  } catch (error) {
    if (seq === conflictSeq) {
      conflicts.value = []
      console.error('加载时间冲突失败:', error)
    }
  }
}

/** 顶栏数据范围切换: 个人/公开/共享 */
const setScope = (mode: 'mine' | 'public' | 'group') => {
  if (mode === 'group') {
    if (!groups.value.length) {
      pendingShare.value = true
      groupDialogRef.value?.open()
      return
    }
    if (!activeGroupId.value) activeGroupId.value = groups.value[0].id
    handleGroupChange()
    return
  }
  activeGroupId.value = ''
  blogScope.value = mode === 'public' ? 'public' : 'mine'
  handleGroupChange()
}

/** 手机端下拉显示的当前范围 */
const mobileScopeLabel = computed(() => {
  if (isGroupView.value) return activeGroup.value?.name || '共享'
  if (activeTab.value === 'blog' && blogScope.value === 'public') return '公开'
  return '个人'
})

/** 手机端范围下拉: 个人 / 公开 / 指定群组 / 群组管理 */
const handleScopeCommand = (cmd: string) => {
  if (cmd === 'manage') {
    groupDialogRef.value?.open()
    return
  }
  if (cmd.startsWith('group:')) {
    activeGroupId.value = cmd.slice(6)
    handleGroupChange()
    return
  }
  setScope(cmd as 'mine' | 'public')
}

/** 共享空间切换: 重载当前页签数据 */
const handleGroupChange = () => {
  conflicts.value = []
  if (activeTab.value === 'blog') loadBlog(1)
  else if (activeTab.value === 'schedule') loadSchedule()
  else loadAcctAll(1)
}

/** 群组管理弹窗内变更后(建群/成员变动/解散) */
const handleGroupChanged = async () => {
  await loadGroups()
  if (pendingShare.value && groups.value.length) {
    pendingShare.value = false
    if (!activeGroupId.value) activeGroupId.value = groups.value[0].id
  }
  handleGroupChange()
}

const formatDate = (iso: string) => {
  if (!iso) return '-'
  const d = new Date(iso)
  return `${d.getMonth() + 1}月${d.getDate()}日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// ============================== 博客 ==============================
const blogScope = ref<'mine' | 'public'>('mine')
const blogKeyword = ref('')
const blogLoading = ref(false)
const blogPosts = ref<BlogPost[]>([])
const blogTotal = ref(0)
const blogPagination = reactive({ page: 1, size: 12 })
const blogDialogRef = ref<InstanceType<typeof BlogEditDialog>>()

const loadBlog = async (page?: number) => {
  if (page) blogPagination.page = page
  if (isGroupView.value && !groupModuleEnabled.value) {
    blogPosts.value = []
    blogTotal.value = 0
    return
  }
  blogLoading.value = true
  try {
    const res = await listBlog({
      page: blogPagination.page,
      size: blogPagination.size,
      keyword: blogKeyword.value.trim() || undefined,
      ...(isGroupView.value
        ? { group_id: activeGroupId.value }
        : { scope: blogScope.value }),
    })
    blogPosts.value = res.items
    blogTotal.value = res.total
  } catch (error) {
    console.error('加载博客失败:', error)
  } finally {
    blogLoading.value = false
  }
}

/** 发布 / 撤回(博客的唯一公开动作, 与"公开开关"不同: 是显式的发布行为) */
const togglePublish = async (post: BlogPost) => {
  const next = !post.is_public
  try {
    await updateBlog(post.id, { is_public: next })
    ElMessage.success(next ? '已发布到公开广场' : '已撤回为草稿')
    await loadBlog()
  } catch (error) {
    console.error('更新发布状态失败:', error)
    ElMessage.error('操作失败')
  }
}

const handleDeleteBlog = async (post: BlogPost) => {
  try {
    await ElMessageBox.confirm(`确定删除文章「${post.title}」吗？知识库中的正文文件将一并删除。`, '删除文章', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteBlog(post.id)
    ElMessage.success('已删除')
    await loadBlog()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

/** 文章迁移到其他知识库(REQ-023): 复用知识库选择对话框, 迁移调用走博客接口 */
const blogMoveDialogRef = ref<InstanceType<typeof LibraryMoveDialog>>()
const movingPost = ref<BlogPost | null>(null)
const handleMoveBlog = (post: BlogPost) => {
  movingPost.value = post
  blogMoveDialogRef.value?.open([post.id], 'file')
}
const moveBlogToProject = (targetProjectId: string) => {
  if (!movingPost.value) return Promise.reject(new Error('未选择文章'))
  return moveBlog(movingPost.value.id, { project_id: targetProjectId })
}
const onBlogMoved = async () => {
  const movedId = movingPost.value?.id
  await loadBlog()
  // 抽屉打开中: 用新归属刷新详情
  const current = readingPost.value
  if (blogReaderVisible.value && current && current.id === movedId) await openBlogDetail(current)
}

// 阅读抽屉
const blogReaderVisible = ref(false)
const readingPost = ref<BlogPost | null>(null)
const readingLoading = ref(false)
const readingBodyRef = ref<HTMLElement>()
const readingPostHtml = computed(() =>
  readingPost.value
    ? prepareLifeImageHtml(sanitizeHtml(marked.parse(readingPost.value.content_md || '') as string))
    : '',
)
// 抽屉打开或正文变化后(DOM 已更新)再填充图片 blob, 否则抽屉未挂载时查不到 img
watch([readingPostHtml, blogReaderVisible], async () => {
  await nextTick()
  hydrateLifeImages(readingBodyRef.value)
})

/** 打开阅读抽屉: 正文落知识库后列表不携带正文, 需拉详情(失败时退回列表行内容) */
const openBlogDetail = async (post: BlogPost) => {
  readingPost.value = post
  blogReaderVisible.value = true
  readingLoading.value = true
  try {
    const detail = await getBlog(post.id)
    if (readingPost.value?.id === detail.id) readingPost.value = detail
  } catch (error) {
    console.error('加载文章正文失败:', error)
    ElMessage.error('加载文章正文失败')
  } finally {
    readingLoading.value = false
  }
}

// ============================== 日程 ==============================
const schedLoading = ref(false)
const scheduleEvents = ref<ScheduleEvent[]>([])
const schedCursor = ref(new Date())
const selectedDate = ref(todayStr)
const schedDialogRef = ref<InstanceType<typeof ScheduleEditDialog>>()

const loadSchedule = async () => {
  if (isGroupView.value && !groupModuleEnabled.value) {
    scheduleEvents.value = []
    conflicts.value = []
    return
  }
  schedLoading.value = true
  try {
    const res = await listSchedule({
      page: 1,
      size: 300,
      ...(isGroupView.value ? { group_id: activeGroupId.value } : {}),
    })
    scheduleEvents.value = res.items
  } catch (error) {
    console.error('加载日程失败:', error)
  } finally {
    schedLoading.value = false
  }
  if (isGroupView.value) await loadConflicts()
}

// 日历选中日期联动
watch(schedCursor, (d) => {
  if (d instanceof Date && !isNaN(d.getTime())) {
    selectedDate.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }
})

/** 日期 → 事件列表(全天在前, 其余按开始时间) */
const eventsByDate = computed(() => {
  const map = new Map<string, ScheduleEvent[]>()
  for (const ev of scheduleEvents.value) {
    const list = map.get(ev.event_date) ?? []
    list.push(ev)
    map.set(ev.event_date, list)
  }
  for (const list of map.values()) {
    list.sort((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''))
  }
  return map
})

const selectedDayEvents = computed(() => eventsByDate.value.get(selectedDate.value) ?? [])

const selectedDateLabel = computed(() => {
  const d = new Date(`${selectedDate.value}T00:00:00`)
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  return `${d.getMonth() + 1}月${d.getDate()}日 周${weekdays[d.getDay()]}`
})

/** 已过期的日程(当天已结束的时间段)淡显 */
const isPastEvent = (ev: ScheduleEvent) => {
  if (ev.event_date < todayStr) return true
  if (ev.event_date > todayStr || !ev.end_time) return false
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}` > ev.end_time
}

const handleDeleteSchedule = async (ev: ScheduleEvent) => {
  try {
    await ElMessageBox.confirm(`确定删除日程「${ev.title}」吗？`, '删除日程', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteSchedule(ev.id)
    ElMessage.success('已删除')
    await loadSchedule()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

// ============================== 记账 ==============================
const acctLoading = ref(false)
const accountRecords = ref<AccountRecord[]>([])
const acctTotal = ref(0)
const acctPagination = reactive({ page: 1, size: 100 })
const acctDialogRef = ref<InstanceType<typeof AccountEditDialog>>()
const acctMonth = ref(todayStr.slice(0, 7))

const summaryLoading = ref(false)
const summary = ref<AccountSummary | null>(null)

const loadAccount = async (page?: number) => {
  if (page) acctPagination.page = page
  if (isGroupView.value && !groupModuleEnabled.value) {
    accountRecords.value = []
    acctTotal.value = 0
    return
  }
  acctLoading.value = true
  try {
    const res = await listAccount({
      page: acctPagination.page,
      size: acctPagination.size,
      ...(isGroupView.value ? { group_id: activeGroupId.value } : {}),
    })
    accountRecords.value = res.items
    acctTotal.value = res.total
  } catch (error) {
    console.error('加载记账失败:', error)
  } finally {
    acctLoading.value = false
  }
}

const loadSummary = async () => {
  if (isGroupView.value && !groupModuleEnabled.value) {
    summary.value = null
    return
  }
  summaryLoading.value = true
  try {
    summary.value = await getAccountSummary(
      acctMonth.value,
      isGroupView.value ? activeGroupId.value : undefined,
    )
  } catch (error) {
    console.error('加载汇总失败:', error)
  } finally {
    summaryLoading.value = false
  }
}

const loadAcctAll = (page?: number) => {
  loadAccount(page)
  loadSummary()
}

/** 类别配色(与记一笔对话框一致) */
const CATEGORY_COLORS: Record<string, string> = {
  餐饮: '#e8a33d', 交通: '#4a90d9', 购物: '#d9695b', 娱乐: '#9b7bd4',
  居住: '#6faa7e', 医疗: '#5bc0c8', 学习: '#c8923a', 人情: '#d484a0',
  工资: '#3f9e6e', 理财: '#7a9e3f', 副业: '#3f8e9e', 其他: '#9aa3ad',
}
const categoryColor = (c: string) => CATEGORY_COLORS[c] ?? '#9aa3ad'

const expenseCategories = computed(() =>
  (summary.value?.categories ?? []).filter((c) => !c.category.startsWith('收 · '))
)
const incomeCategories = computed(() =>
  (summary.value?.categories ?? [])
    .filter((c) => c.category.startsWith('收 · '))
    .map((c) => ({ category: c.category.replace('收 · ', ''), amount: c.amount }))
)

const pct = (v: number, total: number) => (total > 0 ? Math.max(2, Math.round((v / total) * 100)) : 0)

/** 流水按日分组(后端已按日期倒序) */
const ledgerGroups = computed(() => {
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  const groups: { date: string; label: string; dayExpense: number; items: AccountRecord[] }[] = []
  for (const row of accountRecords.value) {
    let g = groups.find((x) => x.date === row.occurred_date)
    if (!g) {
      const d = new Date(`${row.occurred_date}T00:00:00`)
      const isToday = row.occurred_date === todayStr
      g = {
        date: row.occurred_date,
        label: isToday ? '今天' : `${d.getMonth() + 1}月${d.getDate()}日 周${weekdays[d.getDay()]}`,
        dayExpense: 0,
        items: [],
      }
      groups.push(g)
    }
    if (row.kind === 'expense') g.dayExpense += row.amount
    g.items.push(row)
  }
  return groups
})

const handleDeleteAcct = async (row: AccountRecord) => {
  try {
    await ElMessageBox.confirm('确定删除这笔记录吗？', '删除记录', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteAccount(row.id)
    ElMessage.success('已删除')
    await loadAcctAll()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

// ============================== 初始化与页签切换 ==============================
// 切换页签时按当前共享空间重新加载(群组/个人数据不同口径)
watch(activeTab, (tab) => {
  if (tab === 'blog') loadBlog()
  if (tab === 'schedule') loadSchedule()
  if (tab === 'account') loadAcctAll()
})

// 群组视图下切换日期时刷新时间冲突
watch(selectedDate, () => {
  if (isGroupView.value) loadConflicts()
})

onMounted(async () => {
  await loadGroups()
  // 从邀请链接加入后回跳 /life?group=xxx, 自动切换到该共享空间
  const queryGroup = String(route.query.group || '')
  if (queryGroup && groups.value.some((g) => g.id === queryGroup)) {
    activeGroupId.value = queryGroup
  }
  handleGroupChange()
})
</script>

<style scoped>
/* 日历: 紧凑化 + 选中日期水墨高亮 + 日程圆点 */
.life-calendar :deep(.el-calendar) {
  --el-calendar-border: var(--note-soft);
  background: transparent;
}
.life-calendar :deep(.el-calendar__header) {
  padding: 6px 8px 10px;
}
.life-calendar :deep(.el-calendar__title) {
  color: var(--note-text);
  font-weight: 600;
}
.life-calendar :deep(.el-calendar-table) {
  row-gap: 2px;
}
.life-calendar :deep(.el-calendar-table .el-calendar-day) {
  padding: 2px;
  height: 52px;
}
.life-calendar :deep(.el-calendar-table .el-calendar-day:hover) {
  background: transparent;
}
.cal-cell {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border-radius: 10px;
  font-size: 13px;
  color: var(--note-text);
  cursor: pointer;
  transition: background 0.15s ease;
}
.cal-cell:hover {
  background: var(--note-soft);
}
.cal-cell.is-selected {
  background: var(--note-green);
  color: #fff;
  font-weight: 600;
}
.cal-dots {
  display: flex;
  gap: 2px;
}
.cal-dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--note-green);
}
.cal-cell.is-selected .cal-dot {
  background: #fff;
}
.cal-dot.is-done {
  opacity: 0.35;
}

/* 分类占比条 */
.cat-track {
  height: 6px;
  border-radius: 999px;
  background: var(--note-soft);
  overflow: hidden;
}
.cat-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.3s ease;
}

/* 流水类别圆点 */
.ledger-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

/* 流水行删除按钮: 默认淡显, 悬停行时清晰 */
.ledger-del {
  opacity: 0;
  transition: opacity 0.15s ease;
}
@media (hover: none) {
  .ledger-del {
    opacity: 0.7;
  }
}
div:hover > .ledger-del {
  opacity: 1;
}

/* 记一笔悬浮按钮 */
.ledger-fab {
  position: fixed;
  right: 28px;
  bottom: 36px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 12px 22px;
  border: none;
  border-radius: 999px;
  background: var(--note-green);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 6px 18px rgb(0 0 0 / 0.18);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  z-index: 10;
}
.ledger-fab:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgb(0 0 0 / 0.22);
}

/* 紧凑顶栏: 页签 + 数据范围(个人/公开/共享) */
.life-topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.life-tabbar,
.scope-seg {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: 12px;
  background: var(--note-tint);
  max-width: 100%;
  overflow-x: auto;
  scrollbar-width: none;
}
.life-tabbar::-webkit-scrollbar,
.scope-seg::-webkit-scrollbar {
  display: none;
}
.life-tab,
.scope-btn {
  border: 0;
  background: transparent;
  color: var(--note-sub);
  font-family: inherit;
  font-size: 13px;
  line-height: 1;
  padding: 8px 14px;
  border-radius: 9px;
  cursor: pointer;
  white-space: nowrap;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
  transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}
.life-tab.is-active,
.scope-btn.is-active {
  background: var(--note-card);
  color: var(--note-green);
  font-weight: 600;
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.1);
}
.life-tab:not(.is-active):hover,
.scope-btn:not(.is-active):hover {
  color: var(--note-text);
}
.life-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  min-width: 0;
}
.desktop-scope {
  display: flex;
  align-items: center;
  gap: 8px;
}
.mobile-scope {
  display: none;
}
.scope-trigger {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 96px;
  padding: 8px 10px;
  border: 0;
  border-radius: 11px;
  background: var(--note-tint);
  color: var(--note-text);
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
}
.scope-trigger-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.scope-trigger-caret {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--note-sub);
}
.group-select {
  width: 132px;
}
.group-meta {
  font-size: 12px;
  color: var(--note-sub);
  white-space: nowrap;
}
.group-manage-btn {
  flex-shrink: 0;
}
.group-manage-label {
  margin-left: 2px;
}

/* 页签内工具栏(搜索 + 写文章) */
.pane-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}
.pane-search {
  flex: 1 1 180px;
  min-width: 0;
  max-width: 16rem;
}
.life-pane {
  min-width: 0;
}
.module-off {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 16px 18px;
  border-radius: 16px;
  background: var(--note-tint);
  color: var(--note-sub);
}
.module-off :deep(.el-icon) {
  font-size: 18px;
  color: var(--note-green);
  flex-shrink: 0;
  margin-top: 1px;
}
.module-off-title {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--note-text);
}
.module-off-desc {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
}
@media (max-width: 640px) {
  /* 手机端强制单行: 页签 + 当前范围下拉 */
  .life-topbar {
    flex-wrap: nowrap;
    gap: 6px;
  }
  .life-actions {
    margin-left: auto;
    flex: 0 0 auto;
  }
  .desktop-scope {
    display: none;
  }
  .mobile-scope {
    display: inline-flex;
  }
  .life-tabbar {
    flex: 1 1 auto;
    min-width: 0;
  }
  .life-tab {
    padding: 8px 9px;
    font-size: 12px;
  }
  .pane-search {
    max-width: none;
  }
  /* 搜索 + 写文章也保持单行 */
  .pane-toolbar {
    flex-wrap: nowrap;
  }
  .pane-search {
    flex: 1 1 auto;
  }
}

/* 群组成员分摊 */
.member-split {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin: -6px 0 12px;
  padding: 0 4px;
}
.member-split-label {
  font-size: 12px;
  color: var(--note-sub);
}
.member-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  background: var(--note-tint);
}
.member-avatar-sm {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--note-green);
  color: #fff;
  font-size: 11px;
  font-weight: 600;
}

/* 博客正文渲染(阅读抽屉) */
.markdown-body {
  font-size: 14.5px;
  line-height: 1.8;
  color: var(--note-text);
  word-break: break-word;
}
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3) {
  margin: 1.2em 0 0.6em;
  font-weight: 600;
  line-height: 1.4;
}
.markdown-body :deep(p) {
  margin: 0.7em 0;
}
.markdown-body :deep(pre) {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--note-tint);
  overflow-x: auto;
  font-size: 13px;
}
.markdown-body :deep(code) {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 0.92em;
}
.markdown-body :deep(blockquote) {
  margin: 0.8em 0;
  padding: 2px 14px;
  border-left: 3px solid var(--note-soft);
  color: var(--note-sub);
}
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 1.4em;
}
</style>
