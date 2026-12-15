<template>
  <div p-3 md:p-4 w-full>
    <!-- 统一搜索栏: 多字段筛选(名称/分类/私有状态) + 视图切换 + 新建(与内容区融合) -->
    <TableSearchBar
      v-model="queryParams"
      :fields="searchFields"
      @search="handleSearch"
      @reset="handleSearch"
    >
      <template #actions>
        <ViewToggle v-model="projectLayout" />
        <el-button type="primary" @click="handleCreate">
          新建知识库
        </el-button>
      </template>
    </TableSearchBar>

    <!-- 知识库项目(卡片/列表双布局; 文档与成员在项目设置抽屉内管理) -->
    <!-- 项目卡片网格(便签风: 柔和阴影/圆角/绿色点缀, 点击卡片进入设置) -->
    <div v-if="projectLayout === 'card'" v-loading="loading" grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3>
        <div
          v-for="row in projects" :key="row.id"
          flex flex-col gap-3 p-4 rounded-2xl bg-note-card shadow-note cursor-pointer
          hover:shadow-note-hover hover:-translate-y-0.5 note-transition
          role="button" tabindex="0"
          @keydown.enter="handleOpenEdit(row)"
          @keydown.space.prevent="handleOpenEdit(row)"
          @click="handleOpenEdit(row)"
        >
          <!-- 头部: 图标 + 名称 + 创建时间 -->
          <div flex items-center gap-2.5>
            <div w-10 h-10 rounded-xl bg-note-tint flex-center shrink-0>
              <el-icon :size="20" text-note-green><Collection /></el-icon>
            </div>
            <div min-w-0 flex-1>
              <div v-ellipsis font-medium text-note truncate>{{ row.name }}</div>
              <div text-xs text-note-sub mt-0.5>{{ formatDate(row.created_at) }} 创建</div>
            </div>
          </div>
          <!-- 描述 -->
          <p v-ellipsis:2 text-sm text-note-sub leading-relaxed line-clamp-2 min-h-10 m-0>
            {{ row.description || '暂无描述' }}
          </p>
          <!-- 底部: 分类/可见性标签 + 操作 -->
          <div flex items-center justify-between pt-2.5 border-t border-note>
            <div flex items-center gap-1.5 min-w-0>
              <el-tag size="small" effect="plain" :type="categoryTagType(row.kb_category)">
                {{ categoryLabel(row.kb_category) }}
              </el-tag>
              <el-tag size="small" effect="plain" type="info">
                <el-icon :size="11" mr-0.5><Lock v-if="row.is_private" /><Unlock v-else /></el-icon>
                {{ row.is_private ? '私有' : '公开' }}
              </el-tag>
            </div>
            <div flex items-center gap-1 @click.stop>
              <el-button size="small" text bg type="primary" @click="handleOpenEdit(row)">设置</el-button>
              <!-- 删除需项目管理员档位(my_perms.delete, v4 5.3) -->
              <el-button v-if="row.my_perms?.delete" size="small" text bg type="danger"
                @click="handleDelete(row)">删除</el-button>
            </div>
          </div>
        </div>
      </div>

      <!-- 项目列表(表格视图) -->
      <div v-else rounded-2xl bg-note-card shadow-note overflow-hidden>
        <el-table :data="projects" v-loading="loading" stripe w-full>
          <el-table-column prop="name" label="名称" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">
              <span flex items-center gap-1.5>
                <el-icon text-note-green><Collection /></el-icon>
                {{ row.name }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="分类" min-width="90" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" :type="categoryTagType(row.kb_category)">
                {{ categoryLabel(row.kb_category) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="可见性" min-width="90" align="center">
            <template #default="{ row }">
              <span text-xs>{{ row.is_private ? '私有' : '公开' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || '暂无描述' }}</template>
          </el-table-column>
          <el-table-column label="创建时间" min-width="110" align="center">
            <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" min-width="130" align="center">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="handleOpenEdit(row)">设置</el-button>
              <el-button v-if="row.my_perms?.delete" link type="danger" size="small"
                @click="handleDelete(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 空状态(仅项目视图且无数据) -->
      <div v-if="!loading && projects.length === 0" py-16 flex flex-col items-center text-note-sub>
        <el-icon text-5xl mb-3 class="opacity-40"><FolderOpened /></el-icon>
        <p m-0>暂无知识库，点击右上角"新建知识库"开始</p>
      </div>

      <!-- 分页(手机居中, 桌面靠右) -->
      <div mt-4 flex flex-wrap justify-center sm:justify-end>
        <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.size"
          :total="total" layout="total, prev, pager, next"
          @size-change="fetchData" @current-change="fetchData" />
      </div>

    <!-- 新建知识库对话框(内部自持状态, open 打开; 保存成功后刷新列表) -->
    <ProjectCreateDialog ref="createDialogRef" @saved="fetchData" />

    <!-- 知识库设置抽屉: 基本信息(含成员与授权) / 文档管理(内嵌面板, 免独立子页)
         基本信息与成员采用双栏设置布局: 左栏基础信息常驻, 右栏成员列表, 宽屏(xl)并排/窄屏堆叠 -->
    <el-drawer v-model="drawerVisible" :title="drawerTitle" size="70%" destroy-on-close class="kb-setting-drawer">
      <el-tabs v-model="drawerTab">
        <el-tab-pane label="基本信息与成员" name="basic">
          <!-- 管理员: 基础信息(左栏) + 成员与授权(右栏) 并排; 非管理员: 仅基础信息, 限宽避免字段被拉长 -->
          <div v-if="currentPerms.manage_member"
            class="grid grid-cols-1 gap-4 items-start xl:grid-cols-[300px_minmax(0,1fr)]">
            <!-- 基本信息编辑表单(权限位控制/保存逻辑在子组件内) -->
            <ProjectInfoForm :project="currentProject" :perms="currentPerms" @saved="handleBasicSaved" />
            <!-- 成员管理需项目管理员档位(my_perms.manage_member, v4 5.3): 与基本信息同页, 避免多次切换 -->
            <MemberManage :project-id="currentProject!.id" />
          </div>
          <div v-else class="max-w-[420px]">
            <ProjectInfoForm :project="currentProject" :perms="currentPerms" @saved="handleBasicSaved" />
          </div>
        </el-tab-pane>
        <!-- 文档管理: 只读成员(档位>=1)可浏览, 写操作按钮由 DocumentManage 按权限位隐藏 -->
        <el-tab-pane v-if="currentPerms.read" label="文档管理" name="docs" lazy>
          <DocumentManage :project-id="currentProject!.id" :perms="currentPerms" />
        </el-tab-pane>
      </el-tabs>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { Collection, Lock, Unlock, FolderOpened } from '@element-plus/icons-vue'
import {
  deleteRagProject,
  listRagProjects,
} from '../api/project'
import {
  KbCategory,
  kbCategoryOptions,
  type Project,
  type ProjectMyPerms,
} from '../types'
import TableSearchBar, { type SearchField } from '@/common/components/TableSearchBar.vue'
import ViewToggle from '@/common/components/ViewToggle.vue'
import DocumentManage from '../components/DocumentManage.vue'
import MemberManage from '../components/MemberManage.vue'
import ProjectCreateDialog from '../components/ProjectCreateDialog.vue'
import ProjectInfoForm from '../components/ProjectInfoForm.vue'
import { useTableQuery } from '@/common/composables/useTableQuery'
import { formatDate } from '@/common/utils/datetime'
import { ElMessage, ElMessageBox } from 'element-plus'

// ==================== 项目列表视图 ====================

// 只读权限位兜底(my_perms 缺失时按只读处理, 防止越权按钮渲染)
const READ_ONLY_PERMS: ProjectMyPerms = {
  read: true, upload_doc: false, update: false, download: false, delete: false, manage_member: false,
}

// 项目列表布局(卡片/列表), 记住上次选择
const PROJECT_VIEW_KEY = 'rag:project-layout'
const projectLayout = ref<'card' | 'list'>(
  localStorage.getItem(PROJECT_VIEW_KEY) === 'list' ? 'list' : 'card'
)
watch(projectLayout, (v) => localStorage.setItem(PROJECT_VIEW_KEY, v))

// 项目列表: 分页/查询/拉取统一收口(统一使用 useTableQuery, 内置末页空页回退)
const {
  pagination, queryParams, tableData: projects, total, loading,
  fetchData, handleSearch, refreshAfterRemove,
} = useTableQuery<Project>(async (params) => {
  const { name, kb_category, is_private } = params
  // 空值不传递, 由后端进行模糊/精确过滤
  return listRagProjects({
    ...params,
    name: (name as string) || undefined,
    kb_category: (kb_category as string) || undefined,
    is_private: (is_private as boolean | undefined) ?? undefined,
  })
}, {
  defaultQuery: { name: '', kb_category: undefined, is_private: undefined },
  errorMsg: '获取知识库列表失败',
})
// 卡片网格默认每页 12 个(与原实现一致)
pagination.value.size = 12

// 搜索字段配置(名称/分类/私有状态多字段筛选)
const searchFields: SearchField[] = [
  { prop: 'name', label: '名称', placeholder: '知识库名称' },
  {
    prop: 'kb_category', label: '分类', type: 'select',
    options: kbCategoryOptions.map(o => ({ label: o.label, value: o.value as string })),
  },
  {
    prop: 'is_private', label: '可见性', type: 'select', options: [
      { label: '私有', value: true },
      { label: '公开', value: false },
    ],
  },
]
// 新建知识库对话框(内部自持状态, open 时重置; 编辑在抽屉中完成)
const createDialogRef = ref<InstanceType<typeof ProjectCreateDialog>>()
/** 打开新建知识库对话框 */
const handleCreate = () => createDialogRef.value?.open()

// 分类标签配置
const categoryLabel = (value: string) =>
  kbCategoryOptions.find((o) => o.value === value)?.label || value
const categoryTagType = (value: string) => {
  switch (value) {
    case KbCategory.PERSONAL:
      return 'success'
    case KbCategory.COMPANY:
      return 'warning'
    case KbCategory.TEMP:
    case KbCategory.BLOG:
      return 'info'
    default:
      return 'primary'
  }
}

// 日期格式化: 统一使用 @/common/utils/datetime (formatDate)

// 删除项目
const handleDelete = async (row: Project) => {
  try {
    await ElMessageBox.confirm(
      `确定删除知识库"${row.name}"吗？文档、成员及向量数据将一并清理。`,
      '警告',
      { type: 'warning', confirmButtonText: '确定', cancelButtonText: '取消' }
    )
    await deleteRagProject(row.id)
    ElMessage.success('删除成功')
    // 删除后刷新(末行删除时自动回退翻页)
    refreshAfterRemove()
  } catch (error) {
    console.log('取消删除或删除失败:', error)
  }
}

// ==================== 知识库设置抽屉(基本信息/文档/成员) ====================

const drawerVisible = ref(false)
const drawerTab = ref('basic')
const currentProject = ref<Project | null>(null)
const drawerTitle = computed(() =>
  currentProject.value ? `知识库设置 - ${currentProject.value.name}` : '知识库设置'
)
// 当前项目的权限位(v4 5.3: 按位渲染编辑/发布/文档/成员能力)
const currentPerms = computed<ProjectMyPerms>(
  () => currentProject.value?.my_perms ?? READ_ONLY_PERMS
)

// 基本信息编辑表单已拆至 ProjectInfoForm(表单状态/权限位控制/保存逻辑内聚于子组件)

// 打开编辑抽屉
const handleOpenEdit = (row: Project) => {
  currentProject.value = row
  drawerTab.value = 'basic'
  drawerVisible.value = true
}

/** 基本信息保存成功: 同步抽屉标题并刷新列表(编辑逻辑在 ProjectInfoForm 内) */
const handleBasicSaved = (
  form: { name: string; description: string; is_private: boolean; kb_category: string },
) => {
  if (currentProject.value) {
    currentProject.value = { ...currentProject.value, ...form }
  }
  fetchData()
}

</script>
