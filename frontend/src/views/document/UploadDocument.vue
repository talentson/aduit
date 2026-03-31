<template>
  <div class="upload-document">
    <el-card class="upload-card">
      <template #header>
        <div class="card-header">
          <span class="title">上传审计材料</span>
          <el-tag type="warning">智能分析</el-tag>
        </div>
      </template>

      <el-form
        ref="uploadForm"
        :model="formData"
        :rules="rules"
        label-width="120px"
        class="upload-form"
      >
        <!-- 选择项目 -->
        <el-form-item label="审计项目" prop="project_id">
          <el-select
            v-model="formData.project_id"
            placeholder="请选择审计项目"
            style="width: 100%"
            filterable
          >
            <el-option
              v-for="project in projects"
              :key="project.project_id"
              :label="project.name"
              :value="project.project_id"
            />
          </el-select>
        </el-form-item>

        <!-- 文件上传 -->
        <el-form-item label="上传文件" prop="files">
          <el-upload
            ref="upload"
            :action="uploadUrl"
            :headers="uploadHeaders"
            :data="{ project_id: formData.project_id }"
            :multiple="true"
            :file-list="fileList"
            :before-upload="beforeUpload"
            :on-success="handleSuccess"
            :on-error="handleError"
            :on-progress="handleProgress"
            :auto-upload="false"
            drag
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">
              拖拽文件到此处或<em>点击上传</em>
            </div>
            <template #tip>
              <div class="el-upload__tip">
                支持格式: doc, docx, xls, xlsx, pdf, png, jpg, txt<br>
                单个文件大小不超过 50MB
              </div>
            </template>
          </el-upload>
        </el-form-item>

        <!-- 操作按钮 -->
        <el-form-item>
          <el-button
            type="primary"
            :loading="uploading"
            @click="handleUpload"
          >
            开始上传
          </el-button>
          <el-button @click="handleClear">
            清空文件
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 上传进度 -->
    <el-card v-if="uploadingFiles.length > 0" class="progress-card">
      <template #header>
        <span>上传进度</span>
      </template>

      <div
        v-for="file in uploadingFiles"
        :key="file.uid"
        class="file-progress"
      >
        <div class="file-info">
          <span class="file-name">{{ file.name }}</span>
          <el-tag :type="getFileStatusType(file.status)" size="small">
            {{ getFileStatusText(file.status) }}
          </el-tag>
        </div>
        <el-progress
          :percentage="file.percentage"
          :status="file.status === 'success' ? 'success' : file.status === 'error' ? 'exception' : ''"
        />
      </div>
    </el-card>

    <!-- 分析结果 -->
    <el-card v-if="analysisResults.length > 0" class="result-card">
      <template #header>
        <div class="card-header">
          <span>分析结果</span>
          <el-button type="primary" size="small" @click="handleGenerateEvidence">
            生成证据表单
          </el-button>
        </div>
      </template>

      <el-collapse v-model="activeResult">
        <el-collapse-item
          v-for="result in analysisResults"
          :key="result.document_id"
          :name="result.document_id"
        >
          <template #title>
            <div class="result-title">
              <span>{{ result.filename }}</span>
              <el-tag type="success" size="small">分析完成</el-tag>
            </div>
          </template>

          <el-tabs>
            <el-tab-pane label="关键内容">
              <ul class="content-list">
                <li v-for="(content, index) in result.key_content" :key="index">
                  {{ content }}
                </li>
              </ul>
            </el-tab-pane>

            <el-tab-pane label="潜在问题">
              <el-table :data="result.issues" border>
                <el-table-column prop="title" label="问题标题" />
                <el-table-column prop="severity" label="严重程度" width="100">
                  <template #default="{ row }">
                    <el-tag :type="getSeverityType(row.severity)">
                      {{ row.severity }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="category" label="类别" width="100" />
              </el-table>
            </el-tab-pane>

            <el-tab-pane label="风险评估">
              <el-table :data="result.risks" border>
                <el-table-column prop="title" label="风险标题" />
                <el-table-column prop="level" label="风险等级" width="100">
                  <template #default="{ row }">
                    <el-tag :type="getRiskLevelType(row.level)">
                      {{ row.level }}
                    </el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>

            <el-tab-pane label="建议">
              <ul class="suggestion-list">
                <li v-for="(suggestion, index) in result.suggestions" :key="index">
                  {{ suggestion }}
                </li>
              </ul>
            </el-tab-pane>
          </el-tabs>
        </el-collapse-item>
      </el-collapse>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { getProjectList } from '@/api/project'
import { uploadDocument, getAnalysisResult } from '@/api/document'

// 表单数据
const formData = reactive({
  project_id: ''
})

// 验证规则
const rules = {
  project_id: [
    { required: true, message: '请选择审计项目', trigger: 'change' }
  ]
}

// 项目列表
const projects = ref([])

// 文件列表
const fileList = ref([])
const uploadingFiles = ref([])

// 上传状态
const uploading = ref(false)

// 分析结果
const analysisResults = ref([])
const activeResult = ref([])

// 表单引用
const uploadForm = ref(null)
const upload = ref(null)

// 上传URL和Headers
const uploadUrl = computed(() => `${import.meta.env.VITE_API_URL}/api/v1/documents/upload`)
const uploadHeaders = computed(() => ({
  Authorization: `Bearer ${localStorage.getItem('token')}`
}))

// 获取项目列表
const fetchProjects = async () => {
  try {
    const response = await getProjectList()
    projects.value = response.data.items
  } catch (error) {
    ElMessage.error('获取项目列表失败')
  }
}

// 上传前验证
const beforeUpload = (file) => {
  const isValidSize = file.size / 1024 / 1024 < 50
  
  if (!isValidSize) {
    ElMessage.error('文件大小不能超过 50MB')
    return false
  }
  
  // 添加到上传列表
  uploadingFiles.value.push({
    uid: file.uid,
    name: file.name,
    percentage: 0,
    status: 'uploading'
  })
  
  return true
}

// 上传进度
const handleProgress = (event, file) => {
  const uploadingFile = uploadingFiles.value.find(f => f.uid === file.uid)
  if (uploadingFile) {
    uploadingFile.percentage = Math.floor(event.percent)
  }
}

// 上传成功
const handleSuccess = async (response, file) => {
  const uploadingFile = uploadingFiles.value.find(f => f.uid === file.uid)
  if (uploadingFile) {
    uploadingFile.status = 'success'
    uploadingFile.percentage = 100
  }
  
  ElMessage.success(`文件 ${file.name} 上传成功`)
  
  // 获取分析结果
  try {
    const analysisResponse = await getAnalysisResult(response.document_id)
    analysisResults.value.push({
      document_id: response.document_id,
      filename: file.name,
      ...analysisResponse.data
    })
  } catch (error) {
    ElMessage.warning('获取分析结果失败')
  }
}

// 上传失败
const handleError = (error, file) => {
  const uploadingFile = uploadingFiles.value.find(f => f.uid === file.uid)
  if (uploadingFile) {
    uploadingFile.status = 'error'
  }
  
  ElMessage.error(`文件 ${file.name} 上传失败`)
}

// 开始上传
const handleUpload = async () => {
  try {
    await uploadForm.value.validate()
    
    if (fileList.value.length === 0) {
      ElMessage.warning('请选择要上传的文件')
      return
    }
    
    uploading.value = true
    upload.value.submit()
    
  } catch (error) {
    ElMessage.error('请选择审计项目')
  } finally {
    uploading.value = false
  }
}

// 清空文件
const handleClear = () => {
  fileList.value = []
  uploadingFiles.value = []
  analysisResults.value = []
}

// 生成证据表单
const handleGenerateEvidence = () => {
  ElMessage.info('证据表单生成功能开发中')
}

// 文件状态文本
const getFileStatusText = (status) => {
  const statusMap = {
    uploading: '上传中',
    success: '成功',
    error: '失败'
  }
  return statusMap[status] || status
}

// 文件状态类型
const getFileStatusType = (status) => {
  const typeMap = {
    uploading: 'warning',
    success: 'success',
    error: 'danger'
  }
  return typeMap[status] || ''
}

// 严重程度类型
const getSeverityType = (severity) => {
  const typeMap = {
    critical: 'danger',
    high: 'warning',
    medium: 'info',
    low: 'success'
  }
  return typeMap[severity] || ''
}

// 风险等级类型
const getRiskLevelType = (level) => {
  const typeMap = {
    high: 'danger',
    medium: 'warning',
    low: 'success'
  }
  return typeMap[level] || ''
}

// 初始化
onMounted(() => {
  fetchProjects()
})
</script>

<style scoped>
.upload-document {
  padding: 20px;
}

.upload-card,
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

.upload-form {
  margin-top: 20px;
}

.file-progress {
  margin-bottom: 15px;
}

.file-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 5px;
}

.file-name {
  font-weight: 500;
}

.result-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  padding-right: 20px;
}

.content-list,
.suggestion-list {
  padding-left: 20px;
}

.content-list li,
.suggestion-list li {
  margin-bottom: 10px;
  line-height: 1.6;
}
</style>
