<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import {
  AlertOctagon,
  AlertTriangle,
  Check,
  CheckCircle2,
  Filter,
  Info,
  Layers,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  XCircle,
} from 'lucide-vue-next';
import { apiService, type Alert } from '../api';
import { ALERT_RECEIVED_EVENT, removeCachedAlertsByIds } from '../services/alertVoice';
import { ensureMinDelay } from '../services/demoPacing';
import AnatomyPig3D, { PIG_ANATOMY_PARTS, type PigPartId } from '../components/AnatomyPig3D.vue';
import { cn } from '../utils';

const ALL_OPTION = '全部';

// 仅管理员可执行删除与清空（服务端同样以 RBAC 拦截，此处只负责不展示无效操作）
const canManageAlerts = (() => {
  try {
    const raw = localStorage.getItem('user_info');
    const role = raw ? String(JSON.parse(raw)?.role || '').toUpperCase() : '';
    return role === 'ADMIN';
  } catch {
    return false;
  }
})();

const filters = reactive({
  search: '',
  risk: ALL_OPTION as string,
  area: ALL_OPTION,
});

const searchInputText = ref('');
let searchTimeout: ReturnType<typeof setTimeout> | null = null;

watch(searchInputText, (val) => {
  if (searchTimeout) clearTimeout(searchTimeout);
  searchTimeout = setTimeout(() => {
    filters.search = val;
  }, 300);
});

const allAlerts = ref<Alert[]>([]);
const loading = ref(false);
const selectedIds = ref<(number | string)[]>([]);
const focusedAlert = ref<Alert | null>(null);
const inspectorExploded = ref(true);
const actionFeedback = ref<{ type: 'success' | 'error'; text: string } | null>(null);
let feedbackTimer: ReturnType<typeof setTimeout> | null = null;

function showActionFeedback(type: 'success' | 'error', text: string) {
  actionFeedback.value = { type, text };
  if (feedbackTimer) clearTimeout(feedbackTimer);
  feedbackTimer = setTimeout(() => {
    actionFeedback.value = null;
    feedbackTimer = null;
  }, 4200);
}

function resolveDeleteErrorMessage(error: any, fallback = '操作失败，请稍后重试'): string {
  if (error?.userMessage) return String(error.userMessage);
  const status = error?.response?.status;
  const serverMsg = error?.response?.data?.message;
  if (status === 403) {
    return serverMsg || '当前账号无权执行该操作（需管理员权限）';
  }
  return serverMsg || error?.message || fallback;
}

/**
 * 将告警异常类型自动映射到 3D 两头乌解剖部位标红！
 */
function mapAlertToPigPart(alert: Alert | null): PigPartId {
  if (!alert) return 'head';
  const text = `${alert.type} ${alert.message || ''}`;
  if (text.includes('跛') || text.includes('伤') || text.includes('步态') || text.includes('腿') || text.includes('蹄')) {
    return 'limbs';
  }
  if (text.includes('攻击') || text.includes('咬') || text.includes('尾')) {
    return 'caudal';
  }
  if (text.includes('进食') || text.includes('采食') || text.includes('饮水') || text.includes('腹')) {
    return 'abdomen';
  }
  if (text.includes('活跃') || text.includes('氨') || text.includes('呼吸') || text.includes('环境')) {
    return 'thorax';
  }
  return 'head';
}

const activeMappedPart = computed<PigPartId>(() => {
  const target = focusedAlert.value || filteredAlerts.value[0] || null;
  return mapAlertToPigPart(target);
});

const activeMappedAlert = computed<Alert | null>(() => {
  return focusedAlert.value || filteredAlerts.value[0] || null;
});

const mappedPartMeta = computed(() => {
  return PIG_ANATOMY_PARTS.find((p) => p.id === activeMappedPart.value) || PIG_ANATOMY_PARTS[0];
});

const availableAreas = computed(() => {
  const uniqueAreas = Array.from(new Set(allAlerts.value.map((alert) => alert.area).filter(Boolean)));
  return [ALL_OPTION, ...uniqueAreas];
});

const filteredAlerts = computed(() => {
  const keyword = filters.search.trim().toLowerCase();
  const compactKw = keyword.replace(/-/g, '');
  return allAlerts.value.filter((alert) => {
    const lowerPigId = alert.pigId.toLowerCase();
    const matchSearch =
      !keyword ||
      lowerPigId.includes(keyword) ||
      lowerPigId.replace(/-/g, '').includes(compactKw) ||
      alert.type.toLowerCase().includes(keyword) ||
      alert.area.toLowerCase().includes(keyword) ||
      (alert.message || '').toLowerCase().includes(keyword);
    const matchRisk = filters.risk === ALL_OPTION || alert.risk === filters.risk;
    const matchArea = filters.area === ALL_OPTION || alert.area === filters.area;
    return matchSearch && matchRisk && matchArea;
  });
});

watch(filteredAlerts, (visibleList) => {
  if (selectedIds.value.length === 0) return;
  const visibleSet = new Set(visibleList.map((a) => a.id));
  selectedIds.value = selectedIds.value.filter((id) => visibleSet.has(id));
});

const isAllSelected = computed(() => {
  return (
    filteredAlerts.value.length > 0 &&
    filteredAlerts.value.every((a) => selectedIds.value.includes(a.id))
  );
});

function toggleSelectAll() {
  if (isAllSelected.value) {
    selectedIds.value = [];
  } else {
    selectedIds.value = filteredAlerts.value.map((a) => a.id);
  }
}

function toggleSelect(id: number | string) {
  const index = selectedIds.value.indexOf(id);
  if (index > -1) {
    selectedIds.value.splice(index, 1);
  } else {
    selectedIds.value.push(id);
  }
}

const summaryStats = computed(() => ({
  total: allAlerts.value.length,
  critical: allAlerts.value.filter((alert) => alert.risk === 'Critical').length,
  high: allAlerts.value.filter((alert) => alert.risk === 'High').length,
  medium: allAlerts.value.filter((alert) => alert.risk === 'Medium').length,
  low: allAlerts.value.filter((alert) => alert.risk === 'Low').length,
}));

// 风险卡片：遵循定稿克制色谱（数量为 0 时收敛为次级灰，仅紧急 > 0 时点亮警示深红）
const riskCards = computed(() => [
  { key: ALL_OPTION, label: '全部告警', count: summaryStats.value.total, color: '#0B0E14', dot: '#0B0E14' },
  {
    key: 'Critical',
    label: '紧急',
    count: summaryStats.value.critical,
    color: summaryStats.value.critical > 0 ? '#DC2626' : '#7B8494',
    dot: summaryStats.value.critical > 0 ? '#DC2626' : '#CBD5E1',
  },
  {
    key: 'High',
    label: '高风险',
    count: summaryStats.value.high,
    color: summaryStats.value.high > 0 ? '#0B0E14' : '#7B8494',
    dot: summaryStats.value.high > 0 ? '#334155' : '#CBD5E1',
  },
  {
    key: 'Medium',
    label: '中风险',
    count: summaryStats.value.medium,
    color: summaryStats.value.medium > 0 ? '#2563EB' : '#7B8494',
    dot: summaryStats.value.medium > 0 ? '#2563EB' : '#CBD5E1',
  },
  {
    key: 'Low',
    label: '低风险',
    count: summaryStats.value.low,
    color: summaryStats.value.low > 0 ? '#525B6A' : '#7B8494',
    dot: '#94A3B8',
  },
]);

async function loadAlerts() {
  loading.value = true;
  const startedAt = Date.now();
  try {
    const response = await apiService.getAlerts();
    await ensureMinDelay(startedAt, 550, 880);
    const payload = Array.isArray(response?.data) ? response.data : [];

    const rawCache = window.sessionStorage.getItem('liangtouwu-pigbot-alert-cache');
    const cachedSimulatedAlerts: Alert[] = [];
    if (rawCache) {
      try {
        const parsed = JSON.parse(rawCache);
        if (Array.isArray(parsed)) {
          parsed.forEach((item: any) => {
            if (item && item.alert) {
              cachedSimulatedAlerts.push(item.alert);
            }
          });
        }
      } catch (e) {
        console.error('解析本地告警缓存失败', e);
      }
    }

    const mergedMap = new Map<number | string, Alert>();
    payload.forEach((a) => mergedMap.set(a.id, a));
    cachedSimulatedAlerts.forEach((a) => {
      if (!mergedMap.has(a.id)) {
        mergedMap.set(a.id, a);
      }
    });

    allAlerts.value = Array.from(mergedMap.values()).sort(
      (left, right) => Number(right.id) - Number(left.id),
    );
    if (allAlerts.value.length > 0 && !focusedAlert.value) {
      focusedAlert.value = allAlerts.value[0];
    }
  } catch (error) {
    await ensureMinDelay(startedAt, 450, 700);
    console.error('Failed to load alerts:', error);
  } finally {
    loading.value = false;
  }
}

function handleRealtimeAlert(event: Event) {
  const incoming = (event as CustomEvent<Alert>).detail;
  if (!incoming) return;

  const nextAlerts = allAlerts.value.filter((alert) => alert.id !== incoming.id);
  nextAlerts.unshift(incoming);
  allAlerts.value = nextAlerts.sort((left, right) => Number(right.id) - Number(left.id));
  focusedAlert.value = incoming;
}

function getRiskLabel(risk: string) {
  switch (risk) {
    case 'Critical':
      return '紧急';
    case 'High':
      return '高风险';
    case 'Medium':
      return '中风险';
    case 'Low':
      return '低风险';
    default:
      return risk;
  }
}

async function onDeleteAlert(id: number | string) {
  if (!window.confirm('确定要删除这条告警记录吗？此操作不可撤销。')) {
    return;
  }

  const isNumericId = /^\d+$/.test(String(id));
  try {
    if (isNumericId) {
      const res = await apiService.deleteAlert(Number(id));
      if (res.code !== 200) {
        showActionFeedback('error', res.message || '删除失败');
        return;
      }
    }
    removeCachedAlertsByIds([id]);
    allAlerts.value = allAlerts.value.filter((a) => a.id !== id);
    selectedIds.value = selectedIds.value.filter((sid) => sid !== id);
    if (focusedAlert.value?.id === id) {
      focusedAlert.value = allAlerts.value[0] || null;
    }
    showActionFeedback('success', '已删除该条告警记录');
  } catch (error: any) {
    console.error('Delete alert failed:', error);
    showActionFeedback('error', resolveDeleteErrorMessage(error, '删除告警失败'));
  }
}

async function onBatchDelete() {
  if (selectedIds.value.length === 0) return;
  const targetIds = [...selectedIds.value];
  if (!window.confirm(`确定要删除选中的 ${targetIds.length} 条告警记录吗？`)) {
    return;
  }

  const numericIds = targetIds.filter((id) => /^\d+$/.test(String(id))).map((id) => Number(id));
  try {
    if (numericIds.length > 0) {
      const res = await apiService.deleteAlertsBatch(numericIds);
      if (res.code !== 200) {
        showActionFeedback('error', res.message || '批量删除失败');
        return;
      }
    }
    removeCachedAlertsByIds(targetIds);
    const idsToRemove = new Set(targetIds);
    allAlerts.value = allAlerts.value.filter((a) => !idsToRemove.has(a.id));
    selectedIds.value = [];
    focusedAlert.value = allAlerts.value[0] || null;
    showActionFeedback('success', `已批量清理 ${targetIds.length} 条告警记录`);
  } catch (error: any) {
    console.error('Batch delete failed:', error);
    showActionFeedback('error', resolveDeleteErrorMessage(error, '批量删除失败'));
  }
}

async function onClearAll() {
  if (!window.confirm('警告：确定要清空所有告警记录吗？此操作将删除数据库中的所有告警数据！')) {
    return;
  }

  try {
    const res = await apiService.clearAllAlerts();
    if (res.code === 200) {
      removeCachedAlertsByIds();
      allAlerts.value = [];
      selectedIds.value = [];
      focusedAlert.value = null;
      showActionFeedback('success', '已清空全部告警记录');
    } else {
      showActionFeedback('error', res.message || '清空失败');
    }
  } catch (error: any) {
    console.error('Clear all failed:', error);
    showActionFeedback('error', resolveDeleteErrorMessage(error, '清空记录失败'));
  }
}

onMounted(() => {
  void loadAlerts();
  window.addEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
});

onBeforeUnmount(() => {
  if (searchTimeout) clearTimeout(searchTimeout);
  if (feedbackTimer) clearTimeout(feedbackTimer);
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
});
</script>

<template>
  <div class="space-y-6 pb-8">
    <!-- 顶部标题 -->
    <div class="page-header">
      <div>
        <h1 class="page-title">告警中心</h1>
        <p class="page-subtitle">按风险等级筛选告警。点击任意一行，3D 模型会标出对应病灶部位。</p>
      </div>

      <p
        v-if="actionFeedback"
        class="inline-flex items-center gap-2 text-sm font-semibold"
        :class="actionFeedback.type === 'error' ? 'text-[#DC2626]' : 'text-[#2563EB]'"
        :role="actionFeedback.type === 'error' ? 'alert' : 'status'"
      >
        <AlertTriangle v-if="actionFeedback.type === 'error'" class="w-4 h-4" />
        <CheckCircle2 v-else class="w-4 h-4" />
        <span>{{ actionFeedback.text }}</span>
      </p>
    </div>

    <!-- 风险等级筛选（同时展示数量） -->
    <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4" role="group" aria-label="按风险等级筛选">
      <button
        v-for="card in riskCards"
        :key="card.key"
        type="button"
        :aria-pressed="filters.risk === card.key"
        :class="cn(
            'apple-glass p-5 text-left transition-shadow duration-200',
            card.key === 'Low' ? 'col-span-2 sm:col-span-1' : '',
            filters.risk === card.key ? 'ring-1.5 ring-[#2563EB] bg-white' : '',
          )
        "
        @click="filters.risk = card.key"
      >
        <span class="section-note font-semibold flex items-center gap-1.5">
          <span class="w-2 h-2 rounded-full" :style="{ backgroundColor: card.dot }"></span>
          {{ card.label }}
        </span>
        <span class="font-mono block mt-2 text-[2rem] leading-none font-bold tracking-[-0.03em] tabular-nums" :style="{ color: card.color }">
          {{ card.count }}
        </span>
      </button>
    </div>

    <!-- 主体双翼：左侧告警治理舱 (8列) + 右侧 3D 两头乌病灶标红实时定位仪 (4列) -->
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
      <!-- 左侧告警表格舱 -->
      <div class="xl:col-span-8 apple-glass !rounded-[24px] flex flex-col overflow-hidden min-h-[480px]">
        <!-- 控制栏 -->
        <div class="p-4 sm:p-5 border-b border-black/[0.06] flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div class="flex flex-wrap items-center gap-2.5 flex-1">
            <div class="relative w-full sm:w-64">
              <Search class="w-4 h-4 text-[#525B6A] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                v-model="searchInputText"
                type="search"
                placeholder="搜索耳标、类型或区域"
                class="w-full pl-9 pr-3 py-2 rounded-full bg-[#F8F9FB] focus:bg-white border border-black/[0.06] focus:border-[#2563EB] text-sm text-[#0B0E14] placeholder:text-[#7B8494] outline-none transition"
              />
            </div>

            <div class="relative">
              <Filter class="w-3.5 h-3.5 text-[#525B6A] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <select
                v-model="filters.area"
                aria-label="按区域筛选"
                class="pl-8 pr-6 py-2 rounded-full bg-[#F8F9FB] border border-black/[0.06] text-xs font-semibold text-[#0B0E14] cursor-pointer outline-none"
              >
                <option v-for="area in availableAreas" :key="area" :value="area">{{ area === ALL_OPTION ? '全部区域' : area }}</option>
              </select>
            </div>
          </div>

          <div class="flex items-center gap-2 self-end lg:self-auto">
            <button
              v-if="canManageAlerts && selectedIds.length > 0"
              type="button"
              class="apple-pill-danger tabular-nums"
              @click="onBatchDelete"
            >
              <Trash2 class="w-4 h-4" />
              <span>删除所选 {{ selectedIds.length }} 条</span>
            </button>

            <button
              v-if="canManageAlerts"
              type="button"
              :disabled="allAlerts.length === 0"
              class="apple-pill disabled:opacity-40"
              @click="onClearAll"
            >
              <XCircle class="w-4 h-4" />
              <span>清空列表</span>
            </button>

            <button
              type="button"
              aria-label="刷新"
              class="w-9 h-9 rounded-full bg-white/80 hover:bg-white shadow-sm flex items-center justify-center text-[#1D1D1F]"
              @click="loadAlerts"
            >
              <RefreshCw :class="['w-4 h-4', loading && 'animate-spin']" />
            </button>
          </div>
        </div>

        <!-- 表格 -->
        <div class="flex-1 overflow-x-auto custom-scrollbar">
          <table class="w-full text-left border-collapse min-w-[700px]">
            <thead class="text-[#6E6E73] border-b border-black/[0.06] bg-white/40">
              <tr>
                <th class="px-5 py-3.5 w-12">
                  <button
                    type="button"
                    role="checkbox"
                    :aria-checked="isAllSelected"
                    aria-label="全选"
                    :class="cn(
                        'w-4 h-4 rounded-md border flex items-center justify-center transition-colors',
                        isAllSelected ? 'bg-[#1D1D1F] border-[#1D1D1F] text-white' : 'bg-white border-black/20',
                      )
                    "
                    @click="toggleSelectAll"
                  >
                    <Check v-if="isAllSelected" class="w-3 h-3" />
                  </button>
                </th>
                <th class="px-3 py-3.5 text-xs font-semibold">编号</th>
                <th class="px-3 py-3.5 text-xs font-semibold">猪只 ID</th>
                <th class="px-3 py-3.5 text-xs font-semibold">区域</th>
                <th class="px-3 py-3.5 text-xs font-semibold">异常类型</th>
                <th class="px-3 py-3.5 text-xs font-semibold">风险等级</th>
                <th class="px-3 py-3.5 text-xs font-semibold">触发时间</th>
                <th class="px-5 py-3.5 text-xs font-semibold text-right">操作</th>
              </tr>
            </thead>

            <tbody class="divide-y divide-black/[0.04]">
              <tr v-if="loading && filteredAlerts.length === 0">
                <td colspan="8" class="py-20 text-center text-xs font-semibold text-[#6E6E73]">
                  正在同步告警记录…
                </td>
              </tr>

              <tr v-else-if="filteredAlerts.length === 0">
                <td colspan="8" class="py-20 text-center">
                  <ShieldAlert class="w-9 h-9 text-[#6E6E73] mx-auto mb-2 opacity-50" />
                  <p class="text-sm font-bold text-[#1D1D1F]">当前无匹配的异常记录</p>
                </td>
              </tr>

              <template v-for="alert in filteredAlerts" :key="alert.id">
                <tr
                  :class="cn(
                      'perf-table-row transition-colors cursor-pointer group',
                      activeMappedAlert?.id === alert.id
                        ? alert.risk === 'Critical'
                          ? 'bg-[#DC2626]/[0.05]'
                          : 'bg-[#2563EB]/[0.05]'
                        : 'hover:bg-[#F8F9FB]',
                    )
                  "
                  @click="focusedAlert = alert"
                >
                  <td class="px-5 py-3.5" @click.stop="toggleSelect(alert.id)">
                    <button
                      type="button"
                      role="checkbox"
                      :aria-checked="selectedIds.includes(alert.id)"
                      :class="cn(
                          'w-4 h-4 rounded-md border flex items-center justify-center transition-colors',
                          selectedIds.includes(alert.id)
                            ? 'bg-[#1D1D1F] border-[#1D1D1F] text-white'
                            : 'bg-white border-black/20',
                        )
                      "
                    >
                      <Check v-if="selectedIds.includes(alert.id)" class="w-3 h-3" />
                    </button>
                  </td>

                  <td class="px-3 py-3.5 font-mono text-xs tabular-nums text-[#525B6A]">
                    #{{ String(alert.id).padStart(4, '0') }}
                  </td>

                  <td class="px-3 py-3.5 font-mono text-sm font-bold text-[#0B0E14] tabular-nums">
                    {{ alert.pigId }}
                  </td>

                  <td class="px-3 py-3.5 text-xs font-medium text-[#525B6A]">
                    {{ alert.area }}
                  </td>

                  <td class="px-3 py-3.5 text-xs font-bold text-[#0B0E14]">
                    {{ alert.type }}
                  </td>

                  <td class="px-3 py-3.5">
                    <span
                      :class="cn(
                          'inline-flex items-center gap-1 px-2.5 py-0.5 text-xs font-bold rounded-full whitespace-nowrap',
                          alert.risk === 'Critical'
                            ? 'bg-[#DC2626] text-white'
                            : alert.risk === 'High'
                              ? 'bg-[#0B0E14] text-white'
                              : alert.risk === 'Medium'
                                ? 'bg-[#2563EB]/10 text-[#2563EB]'
                                : 'bg-black/[0.06] text-[#525B6A]',
                        )
                      "
                    >
                      <AlertOctagon v-if="alert.risk === 'Critical'" class="w-3 h-3" />
                      <AlertTriangle v-else-if="alert.risk === 'High'" class="w-3 h-3" />
                      <span>{{ getRiskLabel(alert.risk) }}</span>
                    </span>
                  </td>

                  <td class="px-3 py-3.5 font-mono text-xs tabular-nums text-[#525B6A]">
                    {{ alert.timestamp }}
                  </td>

                  <td class="px-5 py-3.5 text-right" @click.stop>
                    <button
                      type="button"
                      aria-label="删除告警"
                      class="w-7 h-7 rounded-full hover:bg-[#FF3B30]/12 text-[#6E6E73] hover:text-[#FF3B30] inline-flex items-center justify-center transition-colors"
                      @click="onDeleteAlert(alert.id)"
                    >
                      <Trash2 class="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>

                <tr v-if="alert.message" class="bg-white/40">
                  <td colspan="8" class="px-5 py-2.5 text-xs text-[#515154]">
                    <div class="flex items-start gap-2 pl-7">
                      <Info class="w-3.5 h-3.5 text-[#6E6E73] shrink-0 mt-0.5" />
                      <span>{{ alert.message }}</span>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>

        <p class="px-5 py-3 border-t border-black/[0.06] section-note tabular-nums">
          当前显示 {{ filteredAlerts.length }} 条，共 {{ allAlerts.length }} 条
        </p>
      </div>

      <!-- 右侧：3D 病灶定位 -->
      <aside class="xl:col-span-4 apple-glass !rounded-[24px] p-5 space-y-4 xl:sticky xl:top-24">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <h2 class="section-title truncate">
              {{ activeMappedAlert ? `${activeMappedAlert.pigId} 病灶定位` : '暂无告警' }}
            </h2>
            <p class="section-note mt-0.5">
              {{ activeMappedAlert ? `${activeMappedAlert.area} · ${activeMappedAlert.type}` : '全身各部位状态正常' }}
            </p>
          </div>

          <div class="segmented shrink-0" role="group" aria-label="3D 模型显示方式">
            <button type="button" :aria-pressed="!inspectorExploded" @click="inspectorExploded = false">整体</button>
            <button type="button" :aria-pressed="inspectorExploded" @click="inspectorExploded = true">拆解</button>
          </div>
        </div>

        <div class="relative w-full h-64 rounded-2xl bg-[#050608] overflow-hidden shadow-inner">
          <AnatomyPig3D
            compact
            dark-theater
            hide-internal-tooltip
            :exploded="inspectorExploded"
            :selected-part="activeMappedAlert ? activeMappedPart : null"
            :alert-parts="activeMappedAlert ? [activeMappedPart] : []"
          />
        </div>

        <div v-if="activeMappedAlert" class="pt-1 space-y-1.5">
          <p class="text-sm font-semibold text-[#D70015] flex items-center gap-2">
            <span class="w-2 h-2 rounded-full bg-[#FF3B30]"></span>
            {{ mappedPartMeta.name }}
          </p>
          <p class="section-note">
            {{ mappedPartMeta.desc }}
          </p>
        </div>
      </aside>
    </div>
  </div>
</template>
