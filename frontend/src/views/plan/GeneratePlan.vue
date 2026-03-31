<template>
  <div class="generate-plan">
    <el-card class="form-card">
      <template #header>
        <div class="card-header">
          <span class="title">生成审计实施方案</span>
          <el-tag type="success">AI智能生成</el-tag>
        </div>
      </template>

      <el-form
        ref="planForm"
        :model="formData"
        :rules="rules"
        label-width="120px"
        class="plan-form"
      >
        <!-- 选择项目 -->
        <el-form-item label="审计项目" prop="project_id">
          <el-select
            v-model="formData.project_id"
            placeholder="请选择审计项目"
            style="width: 100%"
            filterable
            @change="handleProjectChange"
          >
            <el-option
              v-for="project in projects"
              :key="project.project_id"
              :label="project.name"
              :value="project.project_id"
            >
              <span style="float: left">{{ project.name }}</span>
              <span style="float: right; color: #8492a6; font-size: 13px">
                {{ project.fiscal_year }}
              </span>
            </el-option>
          </el-select>
        </el-form-item>

        <!-- 项目信息展示 -->
        <el-form-item v-if="selectedProject" label="项目信息">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="项目名称">
              {{ selectedProject.name }}
            </el-descriptions-item>
            <el-descriptions-item label="财政年度">
              {{ selectedProject.fiscal_year }}
            </el-descriptions-item>
            <el-descriptions-item label="项目状态">
              <el-tag :type="getStatusType(selectedProject.status)">
                {{ getStatusText(selectedProject.status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="创建时间">
              {{ formatDate(selectedProject.created_at) }}
            </el-descriptions-item>
          </el-descriptions>
        </el-form-item>

        <!-- 生成选项 -->
        <el-form-item label="生成选项">
          <el-checkbox v-model="formData.enable_knowledge_base">
            启用知识库
          </el-checkbox>
          <el-checkbox v-model="formData.enable_web_search">
            启用网络搜索
          </el-checkbox>
        </el-form-item>

        <!-- 操作按钮 -->
        <el-form-item>
          <el-button
            type="primary"
            :loading="generating"
            @click="handleGenerate"
          >
            <el-icon><MagicStick /></el-icon>
            生成审计方案
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 生成进度 -->
    <el-card v-if="generating" class="progress-card">
      <template #header>
        <span>生成进度</span>
      </template>
      
      <el-steps :active="currentStep" finish-status="success">
        <el-step title="加载项目信息" />
        <el-step title="检索知识库" />
        <el-step title="调用AI生成" />
        <el-step title="保存方案" />
      </el-steps>
      
      <el-progress
        :percentage="progress"
        :status="progressStatus"
        style="margin-top: 20px"
      />
    </el-card>

    <!-- 生成结果 -->
    <el-card v-if="generatedPlan" class="result-card">
      <template #header>
        <div class="card-header">
          <span>生成结果</span>
          <div>
            <el-button type="primary" @click="handleEdit">
              编辑方案
            </el-button>
            <el-button @click="handleExport">
              导出文档
            </el-button>
          </div>
        </div>
      </template>

      <el-descriptions :column="2" border>
        <el-descriptions-item label="方案ID">
          {{ generatedPlan.plan_id }}
        </el-descriptions-item>
        <el-descriptions-item label="版本号">
          v{{ generatedPlan.version }}
        </el-descriptions-item>
        <el-descriptions-item label="生成时间" :span="2">
          {{ formatDate(generatedPlan.created_at) }}
        </el-descriptions-item>
      </el-descriptions>

      <el-divider />

      <div class="plan-content">
        <h3>审计实施方案内容</h3>
        <pre>{{ JSON.stringify(generatedPlan.content, null, 2) }}</pre>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MagicStick } from '@element-plus/icons-vue'
import { generatePlan } from '@/api/plan'
import { getProjectList } from '@/api/project'

const router = useRouter()

// 表单数据
const formData = reactive({
  project_id: '',
  enable_knowledge_base: true,
  enable_web_search: true
})

// 验证规则
const rules = {
  project_id: [
    { required: true, message: '请选择审计项目', trigger: 'change' }
  ]
}

// 项目列表
const projects = ref([])
const selectedProject = ref(null)

// 生成状态
const generating = ref(false)
const currentStep = ref(0)
const progress = ref(0)
const progressStatus = ref('')

// 生成结果
const generatedPlan = ref(null)

// 表单引用
const planForm = ref(null)

// 获取项目列表
const fetchProjects = async () => {
  try {
    const response = await getProjectList({ status: 'draft,in_progress' })
    projects.value = response.data.items
  } catch (error) {
    ElMessage.error('获取项目列表失败')
  }
}

// 项目选择变化
const handleProjectChange = (projectId) => {
  selectedProject.value = projects.value.find(p => p.project_id === projectId)
}

// 生成审计方案
const handleGenerate = async () => {
  try {
    await planForm.value.validate()
    
    generating.value = true
    currentStep.value = 0
    progress.value = 0
    
    // 模拟进度
    const updateProgress = () => {
      if (progress.value < 90) {
        progress.value += 10
        if (progress.value >= 25) currentStep.value = 1
        if (progress.value >= 50) currentStep.value = 2
        if (progress.value >= 75) currentStep.value = 3
      }
    }
    
    const progressInterval = setInterval(updateProgress, 500)
    
    // 调用API生成
    const response = await generatePlan(formData)
    
    clearInterval(progressInterval)
    progress.value = 100
    progressStatus.value = 'success'
    currentStep.value = 4
    
    generatedPlan.value = response.data
    
    ElMessage.success('审计方案生成成功')
    
  } catch (error) {
    progressStatus.value = 'exception'
    ElMessage.error(error.response?.data?.detail || '生成失败')
  } finally {
    generating.value = false
  }
}

// 编辑方案
const handleEdit = () => {
  router.push(`/plans/${generatedPlan.value.plan_id}/edit`)
}

// 导出文档
const handleExport = () => {
  ElMessage.info('导出功能开发中')
}

// 状态文本
const getStatusText = (status) => {
  const statusMap = {
    draft: '创建中',
    in_progress: '进行中',
    completed: '已完成',
    archived: '已归档'
  }
  return statusMap[status] || status
}

// 状态类型
const getStatusType = (status) => {
  const typeMap = {
    draft: 'info',
    in_progress: 'warning',
    completed: 'success',
    archived: ''
  }
  return typeMap[status] || ''
}

// 格式化日期
const formatDate = (dateStr) => {
  return new Date(dateStr).toLocaleString('zh-CN')
}

// 初始化
onMounted(() => {
  fetchProjects()
})
</script>

<style scoped>
.generate-plan {
  padding: 20px;
}

.form-card,
.progress-card,
.result-card {
  max-width: 900px;
  margin: 0 auto 20px;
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

.plan-form {
  margin-top: 20px;
}

.plan-content {
  margin-top: 20px;
}

.plan-content h3 {
  margin-bottom: 10px;
}

.plan-content pre {
  background: #f5f5f5;
  padding: 15px;
  border-radius: 4px;
  overflow-x: auto;
}
</style>
