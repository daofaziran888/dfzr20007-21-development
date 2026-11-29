<template>
  <section class="page" data-testid="wetland-detail">
    <header class="page-head">
      <div>
        <h2>湿地档案详情 · {{ detail?.wetland['湿地名称'] ?? '加载中' }}</h2>
        <p class="page-desc">
          湿地编号 {{ detail?.wetland_code ?? '—' }}，当前有效分区版本
          <strong>{{ detail?.active_version ?? '—' }}</strong>
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="back-workbench" type="button" @click="goBack">
          返回湿地保护
        </button>
        <button class="btn primary" data-testid="open-import" type="button" @click="openImport">
          导入分区表
        </button>
      </div>
    </header>

    <div v-if="errorMessage" class="error-banner" data-testid="detail-error">{{ errorMessage }}</div>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">有效区片数</span>
        <strong class="stat-value">{{ detail?.active_zones.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">历史版本数</span>
        <strong class="stat-value">{{ detail?.versions.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">分区变动回执</span>
        <strong class="stat-value">{{ detail?.receipts.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">在途开工申请</span>
        <strong class="stat-value">{{ detail?.in_flight_permits.length ?? 0 }}</strong>
      </article>
    </div>

    <h3 class="section-title">有效区片（当前申报口径）</h3>
    <table class="data-table" data-testid="active-zones">
      <thead>
        <tr>
          <th>分区名称</th>
          <th>面积（公顷）</th>
          <th>保护等级</th>
          <th>所属版本</th>
          <th>状态</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="zone in detail?.active_zones ?? []" :key="String(zone.id)">
          <td>{{ zone['分区名称'] }}</td>
          <td>{{ zone['面积公顷'] }}</td>
          <td>
            <span :class="['level-tag', zone['保护等级'] === '核心区' ? 'level-core' : 'level-normal']">
              {{ zone['保护等级'] }}
            </span>
          </td>
          <td>{{ zone['分区版本'] }}</td>
          <td>{{ zone['生效状态'] }}</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">分区版本历史</h3>
    <div class="version-list" data-testid="version-history">
      <article v-for="group in detail?.versions ?? []" :key="group.version" class="version-card">
        <header>
          <strong>{{ group.version }}</strong>
          <span v-if="group.is_active" class="badge badge-active">有效</span>
          <span v-else class="badge badge-history">历史留存</span>
        </header>
        <ul class="zone-summary">
          <li v-for="zone in group.zones" :key="String(zone.id)">
            {{ zone['分区名称'] }} · {{ zone['面积公顷'] }}公顷 · {{ zone['保护等级'] }}
          </li>
        </ul>
      </article>
    </div>

    <h3 class="section-title">分区变动回执</h3>
    <div v-if="!detail?.receipts.length" class="empty-block" data-testid="no-receipt">
      暂无回执，导入新版分区表后在此查看区片变动与受影响的开工申请。
    </div>
    <article
      v-for="receipt in detail?.receipts ?? []"
      :key="receipt.id"
      class="receipt-card"
      :data-testid="`receipt-${receipt.id}`"
    >
      <header class="receipt-head">
        <div>
          <strong>{{ receipt['回执编号'] }}</strong>
          <span class="muted">{{ receipt['旧分区版本'] }} → {{ receipt['新分区版本'] }}</span>
        </div>
        <span class="muted">{{ receipt['生成时间'] }}</span>
      </header>
      <table class="data-table inner-table">
        <thead>
          <tr>
            <th>区片</th>
            <th>变动类型</th>
            <th>旧面积 / 新面积（公顷）</th>
            <th>旧等级 / 新等级</th>
            <th>变动说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="change in receipt['变动明细']" :key="change['分区名称']">
            <td>{{ change['分区名称'] }}</td>
            <td>
              <span :class="['change-tag', `change-${change['变动类型']}`]">{{ change['变动类型'] }}</span>
            </td>
            <td>{{ change['旧面积公顷'] ?? '—' }} / {{ change['新面积公顷'] ?? '—' }}</td>
            <td>{{ change['旧保护等级'] ?? '—' }} / {{ change['新保护等级'] ?? '—' }}</td>
            <td>{{ change['变动说明'].join('；') || '无变化' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="receipt['受影响开工申请']?.length" class="impact-block" data-testid="receipt-impact">
        <strong>受影响的在途开工申请（需补件）：</strong>
        <ul>
          <li v-for="item in receipt['受影响开工申请']" :key="item.permit_id">
            {{ item['登记编号'] }} · {{ item['工程名称'] }} · {{ item['分区名称'] }}
            （{{ item['原依据版本'] }} → {{ item['现有效版本'] }}）
          </li>
        </ul>
      </div>
    </article>

    <div v-if="showImport" class="modal-backdrop" data-testid="import-modal">
      <form class="modal" @submit.prevent="submitImport">
        <h3>导入新版分区表</h3>
        <p class="page-desc">
          分区名称、面积、保护等级、湿地编号须与本次申报一致；未知区片会被整批拒绝，不会静默并入已有区。
        </p>
        <label class="create-field">
          <span>湿地编号</span>
          <input v-model="importForm.wetlandCode" data-testid="import-code" required />
        </label>
        <label class="create-field">
          <span>新版分区版本</span>
          <input v-model="importForm.version" data-testid="import-version" placeholder="如 v202611" required />
        </label>
        <label class="create-field">
          <span>分区表文件（JSON / CSV）</span>
          <input type="file" accept=".json,.csv" data-testid="import-file" @change="onFileChange" />
        </label>
        <label class="create-field">
          <span>或直接粘贴 JSON 区片数组</span>
          <textarea
            v-model="importForm.rawText"
            class="import-textarea"
            data-testid="import-raw"
            rows="6"
            placeholder='[{"湿地编号":"BT-001","分区名称":"Z2","面积公顷":2,"保护等级":"核心区","分区版本":"v202611"}]'
          ></textarea>
        </label>
        <div v-if="parsedRows.length" class="parse-preview" data-testid="import-preview">
          已解析 {{ parsedRows.length }} 个区片：
          {{ parsedRows.map((r) => `${r['分区名称']}(${r['保护等级']}/${r['面积公顷']}公顷)`).join('，') }}
        </div>
        <div v-if="importError" class="error-text" data-testid="import-error">{{ importError }}</div>
        <div class="page-actions">
          <button class="btn" type="button" @click="showImport = false">取消</button>
          <button class="btn primary" data-testid="submit-import" type="submit" :disabled="importing">
            {{ importing ? '导入中…' : '确认导入' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  fetchWetlandDetail,
  importZoneTable,
  parseZoneFile,
  type WetlandDetail,
  type ZoneRow,
} from '@/api/wetland-service'

const route = useRoute()
const router = useRouter()
const wetlandId = Number(route.params.wetlandId)

const detail = ref<WetlandDetail | null>(null)
const errorMessage = ref('')
const showImport = ref(false)
const importing = ref(false)
const importError = ref('')
const parsedRows = ref<ZoneRow[]>([])
const importForm = reactive({ wetlandCode: '', version: '', rawText: '' })

async function load() {
  errorMessage.value = ''
  try {
    detail.value = await fetchWetlandDetail(wetlandId)
    importForm.wetlandCode = detail.value.wetland_code ?? ''
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '湿地详情读取失败'
  }
}

function openImport() {
  importError.value = ''
  parsedRows.value = []
  importForm.rawText = ''
  importForm.version = ''
  showImport.value = true
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => {
    try {
      parsedRows.value = parseZoneFile(String(reader.result ?? ''), file.name)
      importError.value = ''
      if (parsedRows.value[0]?.分区版本 && !importForm.version) {
        importForm.version = String(parsedRows.value[0].分区版本)
      }
    } catch (error) {
      parsedRows.value = []
      importError.value = error instanceof Error ? error.message : '文件解析失败'
    }
  }
  reader.readAsText(file)
}

async function submitImport() {
  importing.value = true
  importError.value = ''
  try {
    let rows = parsedRows.value
    if (!rows.length && importForm.rawText.trim()) {
      rows = parseZoneFile(importForm.rawText, 'pasted.json')
    }
    if (!rows.length) throw new Error('请先选择分区表文件或粘贴区片 JSON')
    await importZoneTable(importForm.wetlandCode, importForm.version, rows)
    showImport.value = false
    await load()
  } catch (error) {
    importError.value = error instanceof Error ? error.message : '分区表导入失败'
  } finally {
    importing.value = false
  }
}

function goBack() {
  void router.push('/wetland')
}

onMounted(load)
</script>

<style scoped>
.section-title { margin: 20px 0 8px; font-size: 15px; }
.muted { color: var(--muted); font-size: 12px; font-weight: normal; margin-left: 8px; }
.error-banner { background: #fef3f2; border: 1px solid #fda29b; color: #b42318; padding: 8px 12px; border-radius: 6px; }
.level-tag, .change-tag, .badge { padding: 2px 8px; border-radius: 10px; font-size: 12px; }
.level-core { background: #fee4e2; color: #b42318; }
.level-normal { background: #e2e8f0; color: #475569; }
.badge-active { background: #dcfae6; color: #067647; }
.badge-history { background: #f1f5f9; color: #64748b; }
.change-调整 { background: #fef0c7; color: #b54708; }
.change-新增 { background: #dcfae6; color: #067647; }
.change-失效 { background: #fee4e2; color: #b42318; }
.change-不变 { background: #f1f5f9; color: #64748b; }
.version-list { display: flex; gap: 12px; flex-wrap: wrap; }
.version-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px; min-width: 240px; }
.version-card header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.zone-summary { margin: 0; padding-left: 18px; font-size: 13px; color: #334155; }
.zone-summary li { margin: 4px 0; }
.receipt-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 12px; }
.receipt-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.inner-table { margin-bottom: 8px; }
.impact-block { background: #fffaeb; border: 1px solid #fedf89; border-radius: 6px; padding: 8px 12px; font-size: 13px; }
.impact-block ul { margin: 6px 0 0; padding-left: 18px; }
.empty-block { background: #fff; border: 1px dashed var(--border); border-radius: 8px; padding: 16px; color: var(--muted); font-size: 13px; }
.import-textarea { width: 100%; border: 1px solid var(--border); border-radius: 6px; padding: 8px; font-family: monospace; font-size: 12px; }
.parse-preview { background: #f0f9ff; border: 1px solid #bae6fd; border-radius: 6px; padding: 8px; font-size: 12px; margin-bottom: 10px; }
</style>
