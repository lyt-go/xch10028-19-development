/**
 * 层位关系定位接口：层位关系筛选、定位单、补报关系边、壁面复核。
 * 对应后端 /api/stratum-positioning 专用路由。
 */
import { request } from './client'

export type PositioningRelation = {
  id: number
  关系编号: string
  所属探方: string
  所属壁面: string
  上层位号: string
  下层位号: string
  关系类型: string
  来源: string
  证据类型: string
  证据引用: string
  记录人: string
  记录日期: string
  备注说明: string
  status: string
  回环: boolean
  可确认先后: boolean
  反向边id: number | null
}

export type FilterResult = {
  ok: boolean
  引用编号: string
  relations: PositioningRelation[]
  confirmed_relations: PositioningRelation[]
  disputed_relations: PositioningRelation[]
  cyclic_edge_ids: number[]
  layers_in_scope: string[]
  excluded_neighbor_layers: string[]
  total: number
  筛选条件: Record<string, string>
}

export type ReviewLayer = {
  层位号: string
  复核状态: string
  独立壁面照片: boolean
  直接实测层序: boolean
  在回环上: boolean
  回环边id: number[]
  限定实测范围: string
  复核备注: string
}

export type ReviewableLayer = ReviewLayer & {
  当前状态: string
  可正式复核: boolean
  可限定范围复核: boolean
  原因: string
}

export type EvidenceItem = {
  id: number
  [key: string]: unknown
}

export type WallReview = {
  ok: boolean
  review: {
    id: number
    申请编号: string
    遗迹编号: string
    定位单id: number
    定位单编号: string
    所属探方: string
    所属壁面: string
    复核员: string
    有效壁面层: string[]
    层复核: ReviewLayer[]
    争议组层号: string[]
    status: string
    pending: boolean
    abnormal: boolean
  }
  layer_evidence: Record<string, { photos: EvidenceItem[]; drawings: EvidenceItem[] }>
  opposite_evidence: PositioningRelation[]
  reviewable_layers: ReviewableLayer[]
}

async function post<T>(path: string, payload: unknown): Promise<T> {
  const response = await request(`/api/stratum-positioning${path}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return (await response.json()) as T
}

async function get<T>(path: string): Promise<T> {
  const response = await request(`/api/stratum-positioning${path}`)
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: '请求失败' }))
    throw new Error(body.detail ?? `接口返回 ${response.status}`)
  }
  return (await response.json()) as T
}

export function filterRelations(input: {
  trench: string
  wall: string
  layer?: string
  feature_code?: string
}): Promise<FilterResult> {
  return post('/filter', {
    trench: input.trench,
    wall: input.wall,
    layer: input.layer ?? '',
    feature_code: input.feature_code ?? '',
  })
}

export function createSheet(input: {
  trench: string
  wall: string
  layer?: string
  feature_code?: string
  sheet_title?: string
}) {
  return post('/sheets', input)
}

export function listSheets() {
  return get<{ ok: boolean; items: any[]; total: number }>('/sheets')
}

export function getSheet(sheetId: number) {
  return get(`/sheets/${sheetId}`)
}

export function addRelation(values: Record<string, string>) {
  return post<{ ok: boolean; edge?: PositioningRelation; impact?: any; message?: string }>(
    '/relations',
    { values },
  )
}

export function createReview(sheetId: number, reviewer: string) {
  return post<{ ok: boolean; review?: WallReview['review']; message?: string }>('/reviews', {
    sheet_id: sheetId,
    reviewer,
  })
}

export function getReview(reviewId: number): Promise<WallReview> {
  return get(`/reviews/${reviewId}`)
}

export function getReviewableLayers(reviewId: number): Promise<{ ok: boolean; layers: ReviewableLayer[] }> {
  return get(`/reviews/${reviewId}/reviewable`)
}

export function actLayer(
  reviewId: number,
  layer: string,
  action: string,
  extra: { limited_scope?: string; remark?: string } = {},
) {
  return post<{ ok: boolean; message?: string; layer?: ReviewLayer }>(
    `/reviews/${reviewId}/layers`,
    { layer, action, limited_scope: extra.limited_scope ?? '', remark: extra.remark ?? '' },
  )
}

export function submitReview(reviewId: number) {
  return post<{ ok: boolean; message?: string; review?: WallReview['review'] }>(
    `/reviews/${reviewId}/submit`,
    {},
  )
}

export function getLayerLinks(reviewId: number, layer: string) {
  const encoded = encodeURIComponent(layer)
  return get(`/reviews/${reviewId}/layers/${encoded}/links`)
}

export type LastSearchResult = {
  ok: boolean
  last_search: {
    id: number
    引用编号: string
    所属探方: string
    所属壁面: string
    层位号: string
    遗迹编号: string
    证据边id: number[]
    回环边id: number[]
  } | null
  message?: string
}

export function getLastSearch(trench = '', wall = ''): Promise<LastSearchResult> {
  const query = new URLSearchParams()
  if (trench) query.set('trench', trench)
  if (wall) query.set('wall', wall)
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return get(`/last-search${suffix}`)
}
