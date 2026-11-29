<template>
  <section class="page" data-testid="permit-workbench">
    <header class="page-head">
      <div>
        <h2>生态修复 · 开工核验台</h2>
        <p class="page-desc">
          一次开工核验只使用同一版本、同一块地的面积与保护等级；受分区变动影响的在途申请可从原工程补件，
          已办结工程按原保护区与实际许可面积查证。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-permit-create" type="button" @click="openCreate">
          提交在途开工请求
        </button>
      </div>
    </header>

    <div v-if="errorMessage" class="error-banner" data-testid="permit-error">{{ errorMessage }}</div>

    <table class="data-table" data-testid="permit-table">
      <thead>
        <tr>
          <th>登记编号</th>
          <th>工程名称</th>
          <th>分区</th>
          <th>申报面积（公顷）</th>
          <th>申报等级</th>
          <th>依据版本</th>
          <th>当前状态</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="permit in permits" :key="permit.id" :data-testid="`permit-row-${permit.id}`">
          <td>{{ permit['登记编号'] }}</td>
          <td>{{ permit['工程名称'] }}</td>
          <td>{{ permit['分区名称'] }}</td>
          <td>{{ permit['申报面积公顷'] }}</td>
          <td>
            <span :class="['level-tag', permit['申报保护等级'] === '核心区' ? 'level-core' : 'level-normal']">
              {{ permit['申报保护等级'] }}
            </span>
          </td>
          <td>{{ permit['依据分区版本'] }}</td>
          <td>
            <span :class="['status-tag', `status-${permit.status}`]">{{ permit.status }}</span>
            <div v-if="permit['影响说明']" class="impact-note">{{ permit['影响说明'] }}</div>
          </td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`verify-${permit.id}`" @click="onVerify(permit.id)">
              开工核验
            </button>
            <button
              v-if="permit.status === '需补件'"
              class="link"
              type="button"
              :data-testid="`supplement-${permit.id}`"
              @click="onSupplement(permit.id)"
            >
              原工程补件
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <article v-if="lastResult" class="result-card" :data-testid="verifyPassed()">
      <header class="result-head">
        <strong :class="lastResult.eligible ? 'pass' : 'fail'">{{ lastResult['核验结论'] }}</strong>
      </header>
      <dl class="result-grid">
        <dt>查证范围</dt>
        <dd>{{ lastResult['查证范围'] }}</dd>
        <dt>依据分区版本</dt>
        <dd>{{ lastResult['依据分区版本'] ?? '—' }}</dd>
        <dt v-if="lastResult['核验面积公顷'] !== undefined">核验面积（公顷）</dt>
        <dd v-if="lastResult['核验面积公顷'] !== undefined">{{ lastResult['核验面积公顷'] }}</dd>
        <dt v-if="lastResult['核验保护等级']">核验保护等级</dt>
        <dd v-if="lastResult['核验保护等级']">{{ lastResult['核验保护等级'] }}</dd>
        <dt>新旧数据混用</dt>
        <dd>{{ lastResult['混用新旧数据'] ? '是（禁止通过）' : '否' }}</dd>
      </dl>
      <ul class="detail-list">
        <li v-for="(line, index) in lastResult['明细']" :key="index">{{ line }}</li>
      </ul>
    </article>

    <div v-if="showCreate" class="modal-backdrop" data-testid="permit-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>提交在途开工请求</h3>
        <p class="page-desc">申报面积与保护等级须与当前有效分区一致，否则后端将拒绝受理。</p>
        <label class="create-field">
          <span>工程名称</span>
          <input v-model="createForm.工程名称" data-testid="create-工程名称" required />
        </label>
        <label class="create-field">
          <span>湿地编号</span>
          <input v-model="createForm.湿地编号" data-testid="create-湿地编号" required />
        </label>
        <label class="create-field">
          <span>分区名称</span>
          <input v-model="createForm.分区名称" data-testid="create-分区名称" placeholder="如 Z2" required />
        </label>
        <label class="create-field">
          <span>申报面积（公顷）</span>
          <input v-model.number="createForm.申报面积公顷" data-testid="create-申报面积公顷" type="number" step="0.1" required />
        </label>
        <label class="create-field">
          <span>申报保护等级</span>
          <select v-model="createForm.申报保护等级" data-testid="create-申报保护等级" required>
            <option value="一般区">一般区</option>
            <option value="核心区">核心区</option>
          </select>
        </label>
        <div v-if="createError" class="error-text" data-testid="permit-create-error">{{ createError }}</div>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-permit" type="submit">提交请求</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  fetchPermits,
  supplementPermit,
  verifyPermit,
  type VerifyResult,
  type WorkPermit,
} from '@/api/wetland-service'
import { request } from '@/api/client'

const permits = ref<WorkPermit[]>([])
const errorMessage = ref('')
const lastResult = ref<VerifyResult | null>(null)
const showCreate = ref(false)
const createError = ref('')
const createForm = reactive({
  工程名称: '',
  湿地编号: 'BT-001',
  分区名称: '',
  申报面积公顷: 0,
  申报保护等级: '一般区',
})

async function load() {
  errorMessage.value = ''
  try {
    permits.value = await fetchPermits()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '开工申请读取失败'
  }
}

async function onVerify(permitId: number) {
  errorMessage.value = ''
  try {
    lastResult.value = await verifyPermit(permitId)
    await load()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '开工核验失败'
  }
}

async function onSupplement(permitId: number) {
  errorMessage.value = ''
  const note = window.prompt('请填写补件说明（将按当前有效分区自动补齐面积与保护等级）', '按最新有效分区补齐申报')
  if (note === null) return
  try {
    await supplementPermit(permitId, note)
    await load()
    await onVerify(permitId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补件失败'
  }
}

function openCreate() {
  createError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  createError.value = ''
  try {
    const response = await request('/api/wetland-mgmt/permits', {
      method: 'POST',
      body: JSON.stringify({ values: { ...createForm } }),
    })
    if (!response.ok) {
      const body = await response.json()
      const detail = body.detail
      throw new Error(typeof detail === 'object' ? detail.message : detail)
    }
    showCreate.value = false
    await load()
  } catch (error) {
    createError.value = error instanceof Error ? error.message : '开工请求提交失败'
  }
}

function verifyPassed() {
  return lastResult.value?.eligible ? 'verify-result-pass' : 'verify-result-fail'
}

onMounted(load)
</script>

<style scoped>
.error-banner { background: #fef3f2; border: 1px solid #fda29b; color: #b42318; padding: 8px 12px; border-radius: 6px; }
.level-tag, .status-tag { padding: 2px 8px; border-radius: 10px; font-size: 12px; }
.level-core { background: #fee4e2; color: #b42318; }
.level-normal { background: #e2e8f0; color: #475569; }
.status-待核验 { background: #e0f2fe; color: #0369a1; }
.status-需补件 { background: #fef0c7; color: #b54708; }
.status-核验通过 { background: #dcfae6; color: #067647; }
.status-已办结 { background: #f1f5f9; color: #64748b; }
.impact-note { font-size: 11px; color: #b54708; margin-top: 4px; max-width: 260px; }
.result-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 14px; margin-top: 16px; }
.result-head { margin-bottom: 10px; }
.pass { color: #067647; }
.fail { color: #b42318; }
.result-grid { display: grid; grid-template-columns: 140px 1fr; gap: 6px 12px; margin: 0 0 10px; font-size: 13px; }
.result-grid dt { color: var(--muted); }
.result-grid dd { margin: 0; }
.detail-list { margin: 0; padding-left: 18px; font-size: 12px; color: #475569; }
.create-field select { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 6px; padding: 8px; }
</style>
