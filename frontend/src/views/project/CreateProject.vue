<template>
  <div class="create-project">
    <el-card class="form-card">
      <template #header>
        <div class="card-header">
          <span class="title">创建审计项目</span>
          <el-tag type="info">工作流重构</el-tag>
        </div>
      </template>

      <el-form
        ref="projectForm"
        :model="formData"
        :rules="rules"
        label-width="120px"
        class="project-form"
      >
        <!-- 项目名称 -->
        <el-form-item label="项目名称" prop="project_name">
          <el-input
            v-model="formData.project_name"
            placeholder="请输入项目名称"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>

        <!-- 财政年度 -->
        <el-form-item label="财政年度" prop="fiscal_year">
          <el-date-picker
            v-model="formData.fiscal_year"
            type="year"
            placeholder="选择财政年度"
            format="YYYY"
            value-format="YYYY"
            style="width: 100%"
          />
        </el-form-item>

        <!-- 主审人员 -->
        <el-form-item label="主审人员" prop="lead_auditor_id">
          <el-select
            v-model="formData.lead_auditor_id"
            placeholder="请选择主审人员"
            style="width: 100%"
            filterable
          >
            <el-option
              v-for="user in users"
              :key="user.id"
              :label="user.name"
              :value="user.id"
            />
          </el-select>
        </el-form-item>

        <!-- 团队成员 -->
        <el-form-item label="团队成员" prop="team_member_ids">
          <el-select
            v-model="formData.team_member_ids"
            multiple
            placeholder="请选择团队成员"
            style="width: 100%"
            filterable
          >
            <el-option
              v-for="user in users"
              :key="user.id"
              :label="user.name"
              :value="user.id"
              :disabled="user.id === formData.lead_auditor_id"
            />
          </el-select>
          <div class="form-tip">
            <el-icon><InfoFilled /></el-icon>
            主审人员将自动添加到团队成员中
          </div>
        </el-form-item>

        <!-- 项目描述 -->
        <el-form-item label="项目描述" prop="description">
          <el-input
            v-model="formData.description"
            type="textarea"
            placeholder="请输入项目描述(可选)"
            :rows="4"
            maxlength="1000"
            show-word-limit
          />
        </el-form-item>

        <!-- 操作按钮 -->
        <el-form-item>
          <el-button
            type="primary"
            :loading="loading"
            @click="handleSubmit"
          >
            创建项目
          </el-button>
          <el-button @click="handleReset">重置</el-button>
          <el-button @click="handleCancel">取消</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 创建成功对话框 -->
    <el-dialog
      v-model="successDialogVisible"
      title="项目创建成功"
      width="600px"
    >
      <el-result
        icon="success"
        title="审计项目创建成功"
        :sub-title="`项目ID: ${createdProjectId}`"
      >
        <template #extra>
          <el-button type="primary" @click="handleViewProject">
            查看项目详情
          </el-button>
          <el-button @click="handleViewNotification">
            查看审计通知书
          </el-button>
        </template>
      </el-result>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { InfoFilled } from '@element-plus/icons-vue'
import { createProject } from '@/api/project'
import { getUserList } from '@/api/user'

const router = useRouter()

// 表单数据
const formData = reactive({
  project_name: '',
  fiscal_year: '',
  lead_auditor_id: null,
  team_member_ids: [],
  description: ''
})

// 表单验证规则
const rules = {
  project_name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
    { min: 1, max: 200, message: '长度在 1 到 200 个字符', trigger: 'blur' }
  ],
  fiscal_year: [
    { required: true, message: '请选择财政年度', trigger: 'change' }
  ],
  lead_auditor_id: [
    { required: true, message: '请选择主审人员', trigger: 'change' }
  ],
  team_member_ids: [
    { required: true, message: '请选择团队成员', trigger: 'change' },
    { type: 'array', min: 1, message: '至少选择一名团队成员', trigger: 'change' }
  ]
}

// 用户列表
const users = ref([])

// 加载状态
const loading = ref(false)

// 表单引用
const projectForm = ref(null)

// 成功对话框
const successDialogVisible = ref(false)
const createdProjectId = ref('')

// 获取用户列表
const fetchUsers = async () => {
  try {
    const response = await getUserList()
    users.value = response.data.items
  } catch (error) {
    ElMessage.error('获取用户列表失败')
  }
}

// 提交表单
const handleSubmit = async () => {
  try {
    await projectForm.value.validate()
    
    // 确保主审人员在团队成员中
    if (!formData.team_member_ids.includes(formData.lead_auditor_id)) {
      formData.team_member_ids.push(formData.lead_auditor_id)
    }
    
    loading.value = true
    
    const response = await createProject(formData)
    
    ElMessage.success('项目创建成功')
    createdProjectId.value = response.data.project_id
    successDialogVisible.value = true
    
  } catch (error) {
    if (error.response) {
      ElMessage.error(error.response.data.detail || '创建失败')
    } else {
      ElMessage.error('创建失败,请检查网络连接')
    }
  } finally {
    loading.value = false
  }
}

// 重置表单
const handleReset = () => {
  projectForm.value.resetFields()
}

// 取消
const handleCancel = () => {
  router.push('/projects')
}

// 查看项目详情
const handleViewProject = () => {
  successDialogVisible.value = false
  router.push(`/projects/${createdProjectId.value}`)
}

// 查看审计通知书
const handleViewNotification = () => {
  successDialogVisible.value = false
  router.push(`/projects/${createdProjectId.value}/notification`)
}

// 初始化
onMounted(() => {
  fetchUsers()
})
</script>

<style scoped>
.create-project {
  padding: 20px;
}

.form-card {
  max-width: 800px;
  margin: 0 auto;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.title {
  font-size: 18px;
  font-weight: bold;
}

.project-form {
  margin-top: 20px;
}

.form-tip {
  margin-top: 5px;
  font-size: 12px;
  color: #909399;
  display: flex;
  align-items: center;
  gap: 5px;
}
</style>
