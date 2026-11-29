/**
 * 湿地分区导入、变动回执与生态修复开工核验的接口封装。
 * 对应后端 /api/wetland-mgmt 专用路由，与通用资源接口分开。
 */
import { request } from './client'

const BASE = '/api/wetland-mgmt'

export type ZoneRow = {
  湿地编号: string
  分区名称: string
  面积公顷: number
  保护等级: string
  分区版本: string
  备注说明?: string
  [key: string]: string | number | boolean | undefined
}

export type ZoneVersionGroup = {
  version: string
  is_active: boolean
  zones: ZoneRow[]
}

export type ReceiptChange = {
  分区名称: string
  变动类型: string
  旧面积公顷: number | null
  新面积公顷: number | null
  旧保护等级: string | null
  新保护等级: string | null
  变动说明: string[]
}

export type ZoneReceipt = {
  id: number
  湿地编号: string
  回执编号: string
  旧分区版本: string | null
  新分区版本: string
  变动明细: ReceiptChange[]
  变动统计: Record<string, number>
  生成时间: string
  受影响开工申请?: ImpactedPermit[]
}

export type ImpactedPermit = {
  permit_id: number
  登记编号: string
  工程名称: string
  分区名称: string
  原依据版本: string
  现有效版本: string
}

export type WorkPermit = {
  id: number
  status: string
  登记编号: string
  工程名称: string
  湿地编号: string
  分区名称: string
  申报面积公顷: number
  申报保护等级: string
  依据分区版本: string
  许可面积公顷?: number
  许可保护等级?: string
  关联回执编号?: string
  补件次数?: number
  影响说明?: string
  备注说明?: string
  [key: string]: unknown
}

export type WetlandDetail = {
  wetland: Record<string, string | number | boolean | undefined>
  wetland_code: string | null
  active_version: string | null
  active_zones: ZoneRow[]
  versions: ZoneVersionGroup[]
  receipts: ZoneReceipt[]
  in_flight_permits: WorkPermit[]
}

export type VerifyResult = {
  permit_id: number
  登记编号: string
  工程名称: string
  核验结论: string
  eligible: boolean
  查证范围: string
  依据分区版本: string | null
  核验面积公顷?: number
  核验保护等级?: string
  混用新旧数据: boolean
  关联回执编号?: string
  明细: string[]
}

async function unwrap<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T
  let message = `接口返回 ${response.status}`
  try {
    const body = await response.json()
    const detail = body.detail
    if (typeof detail === 'object' && detail !== null) {
      const errors = (detail as { errors?: { 问题?: string; 分区名称?: string }[] }).errors
      message = (detail as { message?: string }).message ?? message
      if (errors?.length) {
        message += `：${errors.map((e) => `${e.分区名称 ?? ''}${e.问题 ?? ''}`).join('；')}`
      }
    } else if (typeof detail === 'string') {
      message = detail
    }
  } catch {
    // 保留默认提示
  }
  throw new Error(message)
}

export async function fetchWetlandDetail(wetlandId: number): Promise<WetlandDetail> {
  const response = await request(`${BASE}/wetlands/${wetlandId}/detail`)
  return unwrap<WetlandDetail>(response)
}

export async function importZoneTable(
  wetlandCode: string,
  version: string,
  rows: ZoneRow[],
  operator = '',
): Promise<{ ok: boolean; receipt: ZoneReceipt; impacted_permits: ImpactedPermit[] }> {
  const response = await request(`${BASE}/zones/import`, {
    method: 'POST',
    body: JSON.stringify({ 湿地编号: wetlandCode, 分区版本: version, rows, 负责人: operator }),
  })
  return unwrap(response)
}

export async function fetchPermits(wetlandCode?: string): Promise<WorkPermit[]> {
  const query = wetlandCode ? `?湿地编号=${encodeURIComponent(wetlandCode)}` : ''
  const response = await request(`${BASE}/permits${query}`)
  const body = await unwrap<{ items: WorkPermit[] }>(response)
  return body.items
}

export async function verifyPermit(permitId: number): Promise<VerifyResult> {
  const response = await request(`${BASE}/permits/${permitId}/verify`, { method: 'POST' })
  return unwrap<VerifyResult>(response)
}

export async function supplementPermit(
  permitId: number,
  note: string,
): Promise<{ ok: boolean; entry: WorkPermit }> {
  const response = await request(`${BASE}/permits/${permitId}/supplement`, {
    method: 'POST',
    body: JSON.stringify({ 补件说明: note }),
  })
  return unwrap(response)
}

/**
 * 解析上传的分区表文件。
 * JSON：直接解析为区片行数组；CSV：首行表头需含分区名称/面积公顷/保护等级等列。
 * 解析在前端完成，后端只接收结构化行并做业务校验。
 */
export function parseZoneFile(text: string, fileName: string): ZoneRow[] {
  const trimmed = text.trim()
  if (fileName.toLowerCase().endsWith('.json') || trimmed.startsWith('[')) {
    const data = JSON.parse(trimmed)
    if (!Array.isArray(data)) throw new Error('JSON 分区表必须是区片对象数组')
    return data as ZoneRow[]
  }
  return parseCsv(trimmed)
}

function parseCsv(text: string): ZoneRow[] {
  const lines = text.split(/\r?\n/).filter((line) => line.trim() !== '')
  if (lines.length < 2) throw new Error('CSV 至少需要表头和一行数据')
  const headers = splitCsvLine(lines[0]).map((h) => h.trim())
  return lines.slice(1).map((line) => {
    const cells = splitCsvLine(line)
    const row: Record<string, string> = {}
    headers.forEach((header, index) => {
      row[header] = (cells[index] ?? '').trim()
    })
    return {
      湿地编号: row['湿地编号'] ?? '',
      分区名称: row['分区名称'] ?? '',
      面积公顷: Number(row['面积公顷']),
      保护等级: row['保护等级'] ?? '',
      分区版本: row['分区版本'] ?? '',
      备注说明: row['备注说明'] ?? '',
    }
  })
}

function splitCsvLine(line: string): string[] {
  const result: string[] = []
  let current = ''
  let inQuotes = false
  for (const char of line) {
    if (char === '"') {
      inQuotes = !inQuotes
    } else if (char === ',' && !inQuotes) {
      result.push(current)
      current = ''
    } else {
      current += char
    }
  }
  result.push(current)
  return result
}
