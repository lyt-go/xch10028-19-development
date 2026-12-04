<template>
  <section class="positioning" data-testid="stratum-positioning">
    <header class="pos-head">
      <h3>层位关系定位与壁面复核</h3>
      <p class="pos-sub">
        把遗迹打破关系结构化为层位先后关系边，按探方与壁面生成层位关系定位单，
        并据此关联本次有效壁面办理地层复核。同层号先区分探方和壁面，邻方同层号不参与本张定位单。
      </p>
    </header>

    <!-- ① 层位关系筛选 -->
    <article class="pos-card" data-testid="filter-card">
      <h4>① 层位关系筛选</h4>
      <form class="pos-form" @submit.prevent="onFilter">
        <label><span>所属探方</span>
          <input v-model.trim="filterForm.trench" data-testid="filter-trench" placeholder="如 TREN-0100" required />
        </label>
        <label><span>所属壁面</span>
          <input v-model.trim="filterForm.wall" data-testid="filter-wall" placeholder="如 东壁" required />
        </label>
        <label><span>层位号（可选）</span>
          <input v-model.trim="filterForm.layer" data-testid="filter-layer" placeholder="如 第3层" />
        </label>
        <label><span>遗迹编号（可选）</span>
          <input v-model.trim="filterForm.feature_code" data-testid="filter-feature" placeholder="如 FEAT-934" />
        </label>
        <button class="btn primary" data-testid="filter-submit" type="submit">查询先后关系</button>
      </form>
      <div v-if="lastSearch" class="last-search" data-testid="last-search">
        上次搜索引用编号：<strong>{{ lastSearch['引用编号'] }}</strong>
        （{{ lastSearch['所属探方'] }} · {{ lastSearch['所属壁面'] }}
        <template v-if="lastSearch['层位号']"> · {{ lastSearch['层位号'] }}</template>）
      </div>
      <p v-if="posError" class="error-text" data-testid="filter-error">{{ posError }}</p>
    </article>

    <!-- ② 筛选结果：先后关系 + 回环/邻方排除 -->
    <article v-if="filterResult" class="pos-card" data-testid="result-card">
      <h4>② 查到的先后关系（引用编号 {{ filterResult['引用编号'] }}）</h4>
      <div class="badge-row">
        <span class="badge ok">可确认 {{ filterResult.confirmed_relations.length }}</span>
        <span class="badge warn">争议/回环 {{ filterResult.disputed_relations.length }}</span>
        <span class="badge" v-if="filterResult.excluded_neighbor_layers.length">
          邻方排除：{{ filterResult.excluded_neighbor_layers.join('、') }}
        </span>
      </div>
      <table class="data-table compact">
        <thead>
          <tr><th>关系编号</th><th>上层位号</th><th>下层位号</th><th>关系类型</th><th>来源/证据</th><th>结论</th></tr>
        </thead>
        <tbody>
          <tr v-for="rel in filterResult.relations" :key="rel.id" :class="{ cyclic: rel['回环'] }">
            <td>{{ rel['关系编号'] }}</td>
            <td>{{ rel['上层位号'] }}</td>
            <td>{{ rel['下层位号'] }}</td>
            <td>{{ rel['关系类型'] }}</td>
            <td>{{ rel['来源'] }}<span class="muted">（{{ rel['证据引用'] }}）</span></td>
            <td>
              <span v-if="rel['可确认先后']" class="tag ok">可确认先后</span>
              <span v-else class="tag warn">回环·不能确认（反向边 #{{ rel['反向边id'] }}）</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="hint" v-if="filterResult.disputed_relations.length">
        有回环的两条相反关系不能作为已确认的先后顺序，仅作为争议证据并列保留。
      </p>
      <div class="card-actions">
        <button class="btn primary" data-testid="create-sheet" type="button" @click="onCreateSheet">
          生成层位关系定位单
        </button>
      </div>
    </article>

    <!-- ③ 定位单列表 -->
    <article class="pos-card" data-testid="sheet-card">
      <h4>③ 层位关系定位单</h4>
      <table v-if="sheets.length" class="data-table compact">
        <thead>
          <tr><th>定位单编号</th><th>名称</th><th>探方·壁面</th><th>定位层</th><th>排除邻方层</th><th>状态</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="sheet in sheets" :key="sheet.id">
            <td>{{ sheet['定位单编号'] }}</td>
            <td>{{ sheet['定位单名称'] }}</td>
            <td>{{ sheet['所属探方'] }} · {{ sheet['所属壁面'] }}</td>
            <td>{{ (sheet['定位层位号'] || []).join('、') }}</td>
            <td>{{ (sheet['排除邻方层'] || []).join('、') || '—' }}</td>
            <td>{{ sheet.status }}</td>
            <td>
              <button class="link" type="button" @click="onOpenReview(sheet.id)">打开/发起壁面复核</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="empty-state">暂无定位单，先在上方筛选并生成。</p>
    </article>

    <!-- ④ 补报关系边（反向边）+ 变更影响 -->
    <article class="pos-card" data-testid="add-relation-card">
      <h4>④ 现场补报关系边（如反向边）</h4>
      <form class="pos-form" @submit.prevent="onAddRelation">
        <label><span>所属探方</span><input v-model.trim="relationForm['所属探方']" required /></label>
        <label><span>所属壁面</span><input v-model.trim="relationForm['所属壁面']" required /></label>
        <label><span>上层位号</span><input v-model.trim="relationForm['上层位号']" placeholder="如 第3层" required /></label>
        <label><span>下层位号</span><input v-model.trim="relationForm['下层位号']" placeholder="如 第2层" required /></label>
        <label><span>关系类型</span><input v-model.trim="relationForm['关系类型']" placeholder="如 疑似叠压" required /></label>
        <label><span>来源</span><input v-model.trim="relationForm['来源']" placeholder="如 现场补报反向边" required /></label>
        <button class="btn" data-testid="add-relation-submit" type="submit">补报关系边</button>
      </form>
      <div v-if="impact" class="impact" data-testid="impact">
        <h5>变更影响</h5>
        <ul>
          <li>影响层位：<strong>{{ impact['影响层位'].join('、') }}</strong></li>
          <li>是否形成回环：
            <span :class="impact['是否形成回环'] ? 'tag warn' : 'tag ok'">
              {{ impact['是否形成回环'] ? '是（闭成一圈）' : '否' }}
            </span>
          </li>
          <li>当前回环边：#{{ impact['当前回环边id'].join('、#') || '无' }}</li>
          <li>影响定位单：{{ impact['影响定位单'].map((x: any) => x['定位单编号']).join('、') || '无' }}</li>
          <li>影响壁面申请：{{ impact['影响壁面申请'].map((x: any) => x['申请编号']).join('、') || '无' }}</li>
        </ul>
      </div>
    </article>

    <!-- ⑤ 壁面复核工作台 -->
    <article v-if="review" class="pos-card" data-testid="review-card">
      <h4>⑤ 壁面复核 {{ review.review['申请编号'] }}（{{ review.review['所属探方'] }} · {{ review.review['所属壁面'] }}）</h4>
      <p class="hint">
        复核员：{{ review.review['复核员'] }} ｜ 本次有效壁面层：{{ review.review['有效壁面层'].join('、') }} ｜
        争议组：{{ review.review['争议组层号'].join('、') || '无' }} ｜ 状态：{{ review.review.status }}
      </p>

      <div class="badge-row">
        <span class="badge ok">可正式复核 {{ formalReviewableCount }}</span>
        <span class="badge warn">争议待办 {{ disputeCount }}</span>
      </div>

      <table class="data-table compact">
        <thead>
          <tr>
            <th>层位号</th><th>复核状态</th><th>独立壁面照片</th><th>直接实测层序</th>
            <th>回环</th><th>限定实测范围</th><th>证据</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="layer in review.review['层复核']" :key="layer['层位号']" :class="{ cyclic: layer['在回环上'] }">
            <td>{{ layer['层位号'] }}</td>
            <td><span class="tag" :class="layerStatusClass(layer['复核状态'])">{{ layer['复核状态'] }}</span></td>
            <td>{{ layer['独立壁面照片'] ? '有' : '无' }}</td>
            <td>{{ layer['直接实测层序'] ? '有' : '无' }}</td>
            <td>{{ layer['在回环上'] ? '是 #' + layer['回环边id'].join('、#') : '否' }}</td>
            <td>{{ layer['限定实测范围'] || '—' }}</td>
            <td>
              <button class="link" type="button" @click="onOpenLinks(layer['层位号'])">关联/原图</button>
            </td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`formal-${layer['层位号']}`"
                      @click="onAct(layer['层位号'], '正式复核')">正式复核</button>
              <button class="link" type="button" :disabled="!(layer['独立壁面照片'] && layer['直接实测层序'])"
                      @click="onLimitedAccept(layer['层位号'])">限定范围接受</button>
              <button class="link" type="button" @click="onAct(layer['层位号'], '标记争议')">标记争议</button>
              <button class="link" type="button" @click="onReturnRecorder(layer['层位号'])">退回原记录员核对</button>
            </td>
          </tr>
        </tbody>
      </table>

      <!-- 两条相反证据 -->
      <div v-if="review.opposite_evidence.length" class="opposite" data-testid="opposite-evidence">
        <h5>争议组两条相反证据</h5>
        <div class="opposite-grid">
          <div v-for="ev in review.opposite_evidence" :key="ev.id" class="evidence-box">
            <strong>{{ ev['关系编号'] }}：{{ ev['上层位号'] }} → {{ ev['下层位号'] }}</strong>
            <p>{{ ev['关系类型'] }}｜{{ ev['来源'] }}</p>
            <p class="muted">{{ ev['证据类型'] }}：{{ ev['证据引用'] }}（{{ ev['记录人'] }} {{ ev['记录日期'] }}）</p>
          </div>
        </div>
      </div>

      <div class="card-actions">
        <button class="btn primary" data-testid="submit-review" type="button" @click="onSubmitReview">
          由原复核员提交壁面申请
        </button>
        <span v-if="review.review.status === '已提交'" class="tag ok">已提交</span>
      </div>
    </article>

    <!-- ⑥ 某层关联与原图 -->
    <article v-if="layerLinks" class="pos-card" data-testid="links-card">
      <h4>⑥ {{ layerLinks['层位号'] }} 已记录关联与原图</h4>
      <div class="links-grid">
        <div>
          <h5>关联层位关系（{{ layerLinks.relations.length }}）</h5>
          <ul>
            <li v-for="rel in layerLinks.relations" :key="rel.id">
              {{ rel['关系编号'] }}：{{ rel['上层位号'] }} → {{ rel['下层位号'] }}
              <span :class="rel['回环'] ? 'tag warn' : 'tag ok'">
                {{ rel['回环'] ? '回环争议' : '可确认' }}
              </span>
            </li>
          </ul>
        </div>
        <div>
          <h5>壁面照片（{{ layerLinks.photos.length }}）</h5>
          <ul>
            <li v-for="p in layerLinks.photos" :key="p.id">
              {{ p['拍摄类型'] }}｜{{ p['存储位置'] }} <span class="muted">{{ p['拍摄日期'] }}</span>
            </li>
            <li v-if="!layerLinks.photos.length" class="muted">无独立壁面照片</li>
          </ul>
        </div>
        <div>
          <h5>实测/原图（{{ layerLinks.drawings.length }}）</h5>
          <ul>
            <li v-for="d in layerLinks.drawings" :key="d.id">
              {{ d['绘图编号'] }}｜{{ d['绘图类型'] }}｜{{ d['备注说明'] }}
            </li>
            <li v-if="!layerLinks.drawings.length" class="muted">无绘图</li>
          </ul>
        </div>
      </div>
    </article>

    <p v-if="actionMessage" class="action-msg" data-testid="action-message">{{ actionMessage }}</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  actLayer,
  addRelation,
  createReview,
  createSheet,
  filterRelations,
  getLastSearch,
  getLayerLinks,
  getReview,
  listSheets,
  submitReview,
  type FilterResult,
  type WallReview,
} from '@/api/stratum-positioning'

const filterForm = ref({ trench: 'TREN-0100', wall: '东壁', layer: '', feature_code: 'FEAT-934' })
const relationForm = ref({
  所属探方: 'TREN-0100', 所属壁面: '东壁', 上层位号: '第3层', 下层位号: '第2层',
  关系类型: '疑似叠压', 来源: '现场补报反向边',
})

const filterResult = ref<FilterResult | null>(null)
const sheets = ref<any[]>([])
const review = ref<WallReview | null>(null)
const layerLinks = ref<any>(null)
const impact = ref<any>(null)
const lastSearch = ref<any>(null)
const posError = ref('')
const actionMessage = ref('')
const currentReviewId = ref<number | null>(null)

const formalReviewableCount = computed(() =>
  review.value ? review.value.reviewable_layers.filter((x) => x['可正式复核']).length : 0)
const disputeCount = computed(() =>
  review.value ? review.value.review['层复核'].filter((x) => x['在回环上']).length : 0)

function flash(message: string) {
  actionMessage.value = message
  window.setTimeout(() => {
    if (actionMessage.value === message) actionMessage.value = ''
  }, 4000)
}

async function loadSheets() {
  try {
    const data = await listSheets()
    sheets.value = data.items
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '定位单读取失败'
  }
}

async function loadLastSearch() {
  try {
    const data = await getLastSearch(filterForm.value.trench, filterForm.value.wall)
    lastSearch.value = data.last_search
  } catch {
    lastSearch.value = null
  }
}

async function onFilter() {
  posError.value = ''
  try {
    filterResult.value = await filterRelations({
      trench: filterForm.value.trench,
      wall: filterForm.value.wall,
      layer: filterForm.value.layer,
      feature_code: filterForm.value.feature_code,
    })
    await loadLastSearch()
    flash(`查询完成：${filterResult.value.total} 条关系，引用编号 ${filterResult.value['引用编号']}`)
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '筛选失败'
    filterResult.value = null
  }
}

async function onCreateSheet() {
  posError.value = ''
  try {
    await createSheet({
      trench: filterForm.value.trench,
      wall: filterForm.value.wall,
      layer: filterForm.value.layer,
      feature_code: filterForm.value.feature_code,
    })
    await loadSheets()
    flash('层位关系定位单已生成')
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '生成定位单失败'
  }
}

async function onOpenReview(sheetId: number) {
  posError.value = ''
  try {
    // 该定位单若已关联壁面申请则直接打开，否则发起新申请
    const sheetDetail = sheets.value.find((s) => s.id === sheetId)
    let reviewId = sheetDetail?.['关联壁面申请id']
    if (!reviewId) {
      const created = await createReview(sheetId, '复核员甲')
      if (!created.ok || !created.review) throw new Error(created.message ?? '发起壁面复核失败')
      reviewId = created.review.id
      await loadSheets()
    }
    currentReviewId.value = reviewId
    review.value = await getReview(reviewId)
    layerLinks.value = null
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '打开壁面复核失败'
  }
}

async function refreshReview() {
  if (currentReviewId.value == null) return
  review.value = await getReview(currentReviewId.value)
}

async function onAct(layer: string, action: string) {
  if (currentReviewId.value == null) return
  posError.value = ''
  try {
    const result = await actLayer(currentReviewId.value, layer, action)
    if (!result.ok) throw new Error(result.message)
    await refreshReview()
    flash(`${layer} 已执行「${action}」`)
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function onLimitedAccept(layer: string) {
  if (currentReviewId.value == null) return
  const scope = window.prompt(`请输入 ${layer} 限定的实测范围（须有独立壁面照片和直接实测层序）：`)
  if (!scope) return
  posError.value = ''
  try {
    const result = await actLayer(currentReviewId.value, layer, '限定范围接受', { limited_scope: scope })
    if (!result.ok) throw new Error(result.message)
    await refreshReview()
    flash(`${layer} 已在限定实测范围内接受复核`)
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '限定范围接受失败'
  }
}

async function onReturnRecorder(layer: string) {
  if (currentReviewId.value == null) return
  const remark = window.prompt(`请填写退回 ${layer} 给原记录员重新核对的说明：`)
  if (!remark) return
  posError.value = ''
  try {
    const result = await actLayer(currentReviewId.value, layer, '退回原记录员核对', { remark })
    if (!result.ok) throw new Error(result.message)
    await refreshReview()
    flash(`${layer} 说明已退回原记录员核对，处理完前壁面申请暂不能提交`)
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '退回核对失败'
  }
}

async function onSubmitReview() {
  if (currentReviewId.value == null) return
  posError.value = ''
  try {
    const result = await submitReview(currentReviewId.value)
    if (!result.ok) throw new Error(result.message)
    await refreshReview()
    await loadSheets()
    flash('壁面申请已由原复核员提交')
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '提交失败'
  }
}

async function onOpenLinks(layer: string) {
  if (currentReviewId.value == null) return
  posError.value = ''
  try {
    layerLinks.value = await getLayerLinks(currentReviewId.value, layer)
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '关联读取失败'
  }
}

async function onAddRelation() {
  posError.value = ''
  try {
    const result = await addRelation({ ...relationForm.value })
    if (!result.ok) throw new Error(result.message)
    impact.value = result.impact
    await loadSheets()
    if (currentReviewId.value != null) await refreshReview()
    flash('关系边已补报，已显示变更影响的层')
  } catch (error) {
    posError.value = error instanceof Error ? error.message : '补报失败'
  }
}

function layerStatusClass(status: string): string {
  if (status === '已复核' || status === '限定范围复核') return 'ok'
  if (status === '争议待办' || status === '退回核对') return 'warn'
  return ''
}

onMounted(() => {
  void loadSheets()
  void loadLastSearch()
})
</script>

<style scoped>
.positioning { display: flex; flex-direction: column; gap: 16px; }
.pos-head h3 { margin: 0 0 6px; }
.pos-sub { color: #666; font-size: 13px; margin: 0; }
.pos-card { background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 16px; }
.pos-card h4 { margin: 0 0 12px; font-size: 15px; color: #333; }
.pos-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; }
.pos-form label { display: flex; flex-direction: column; font-size: 12px; color: #555; gap: 4px; }
.pos-form input { padding: 6px 8px; border: 1px solid #ccc; border-radius: 4px; min-width: 150px; }
.badge-row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.badge { background: #eceff1; color: #455a64; border-radius: 12px; padding: 3px 10px; font-size: 12px; }
.badge.ok { background: #e8f5e9; color: #2e7d32; }
.badge.warn { background: #fff3e0; color: #ef6c00; }
.data-table.compact { width: 100%; font-size: 12px; border-collapse: collapse; }
.data-table.compact th, .data-table.compact td { border: 1px solid #eee; padding: 6px 8px; text-align: left; }
.data-table.compact tr.cyclic { background: #fff8e1; }
.tag { border-radius: 10px; padding: 2px 8px; font-size: 11px; background: #eceff1; color: #455a64; }
.tag.ok { background: #e8f5e9; color: #2e7d32; }
.tag.warn { background: #fbe9e7; color: #d84315; }
.muted { color: #888; font-size: 11px; }
.hint { color: #b26a00; font-size: 12px; }
.card-actions { margin-top: 12px; display: flex; gap: 10px; align-items: center; }
.last-search { font-size: 12px; color: #555; margin-top: 10px; background: #f5f5f5; padding: 6px 10px; border-radius: 4px; }
.impact { margin-top: 12px; background: #f8f9fa; border-radius: 6px; padding: 10px 14px; }
.impact h5 { margin: 0 0 6px; }
.impact ul { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.8; }
.opposite { margin-top: 14px; }
.opposite-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.evidence-box { border: 1px solid #ffcc80; background: #fff8e1; border-radius: 6px; padding: 10px; }
.evidence-box p { margin: 4px 0; font-size: 12px; }
.links-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; }
.links-grid h5 { margin: 0 0 6px; font-size: 13px; }
.links-grid ul { margin: 0; padding-left: 18px; font-size: 12px; line-height: 1.8; }
.row-actions { display: flex; flex-wrap: wrap; gap: 6px; }
.link { background: none; border: none; color: #1565c0; cursor: pointer; padding: 0; font-size: 12px; }
.link:disabled { color: #b0bec5; cursor: not-allowed; }
.error-text { color: #c62828; font-size: 13px; }
.action-msg { background: #e3f2fd; color: #1565c0; padding: 8px 12px; border-radius: 6px; font-size: 13px; }
.btn { padding: 7px 14px; border: 1px solid #1565c0; background: #fff; color: #1565c0; border-radius: 4px; cursor: pointer; font-size: 13px; }
.btn.primary { background: #1565c0; color: #fff; }
.empty-state { color: #888; font-size: 13px; }
</style>
