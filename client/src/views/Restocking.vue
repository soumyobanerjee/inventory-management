<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div v-if="orderError" class="error">{{ orderError }}</div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }} &amp; {{ t('restocking.leadTime') }}</h3>
        </div>
        <div class="controls-grid">
          <div class="control-group">
            <div class="control-label-row">
              <label for="budget-slider">{{ t('restocking.budget') }}</label>
              <span class="control-value">{{ currencySymbol }}{{ budgetAmount.toLocaleString() }}</span>
            </div>
            <input
              id="budget-slider"
              v-model.number="budgetAmount"
              type="range"
              min="0"
              max="100000"
              step="1000"
              class="slider"
            />
            <div class="slider-range">
              <span>{{ currencySymbol }}0</span>
              <span>{{ currencySymbol }}100,000</span>
            </div>
          </div>

          <div class="control-group">
            <div class="control-label-row">
              <label for="lead-time-slider">{{ t('restocking.leadTime') }}</label>
              <span class="control-value">{{ leadTimeDays }} {{ t('restocking.days') }}</span>
            </div>
            <input
              id="lead-time-slider"
              v-model.number="leadTimeDays"
              type="range"
              min="5"
              max="30"
              step="1"
              class="slider"
            />
            <div class="slider-range">
              <span>5 {{ t('restocking.days') }}</span>
              <span>30 {{ t('restocking.days') }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.totalItems') }}</div>
          <div class="stat-value">{{ totalItems }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ totalCost.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</div>
        </div>
        <div class="stat-card" :class="budgetRemaining >= 0 ? 'success' : 'danger'">
          <div class="stat-label">{{ t('restocking.budgetRemaining') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ budgetRemaining.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ recommendations.length }})</h3>
        </div>
        <div v-if="recommendations.length === 0" class="empty-state">
          {{ t('restocking.noRecommendations') }}
        </div>
        <div v-else class="table-container">
          <table class="restocking-table">
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.name') }}</th>
                <th>{{ t('restocking.table.currentDemand') }}</th>
                <th>{{ t('restocking.table.forecastedDemand') }}</th>
                <th>{{ t('restocking.table.qtyToRestock') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.totalCost') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in recommendations" :key="item.sku">
                <td><strong>{{ item.sku }}</strong></td>
                <td>{{ item.name }}</td>
                <td>{{ item.current_demand }}</td>
                <td>{{ item.forecasted_demand }}</td>
                <td>{{ item.quantity }}</td>
                <td>{{ currencySymbol }}{{ item.unit_cost.toFixed(2) }}</td>
                <td><strong>{{ currencySymbol }}{{ item.total_cost.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="place-order-row">
        <button
          class="btn-primary place-order-btn"
          :disabled="recommendations.length === 0 || placingOrder"
          @click="showConfirmDialog = true"
        >
          {{ t('restocking.placeOrder') }}
        </button>
      </div>
    </div>

    <ConfirmationDialog
      :is-open="showConfirmDialog"
      :title="t('restocking.confirmTitle')"
      :message="confirmMessage"
      :sub-message="confirmSubMessage"
      :confirm-text="t('restocking.confirm')"
      :cancel-text="t('restocking.cancel')"
      @confirm="submitOrder"
      @cancel="showConfirmDialog = false"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import ConfirmationDialog from '../components/ConfirmationDialog.vue'

const router = useRouter()
const { t, currentCurrency } = useI18n()

const currencySymbol = computed(() => {
  return currentCurrency.value === 'JPY' ? '¥' : '$'
})

const loading = ref(true)
const error = ref(null)
const orderError = ref(null)
const placingOrder = ref(false)
const showConfirmDialog = ref(false)

const demandForecasts = ref([])
const inventoryItems = ref([])
const recommendations = ref([])

const budgetAmount = ref(50000)
const leadTimeDays = ref(15)

const inventoryBySku = computed(() => {
  const map = {}
  inventoryItems.value.forEach(item => {
    map[item.sku] = item
  })
  return map
})

const calculateRecommendations = () => {
  const sortedForecasts = [...demandForecasts.value].sort(
    (a, b) => b.forecasted_demand - a.forecasted_demand
  )

  const budget = budgetAmount.value
  let totalCost = 0
  const result = []

  for (const forecast of sortedForecasts) {
    const inventoryItem = inventoryBySku.value[forecast.item_sku]

    if (!inventoryItem || forecast.forecasted_demand <= forecast.current_demand) {
      continue
    }

    const desiredQty = forecast.forecasted_demand - forecast.current_demand
    const itemCost = desiredQty * inventoryItem.unit_cost

    if (totalCost + itemCost <= budget) {
      result.push({
        sku: forecast.item_sku,
        name: inventoryItem.name,
        current_demand: forecast.current_demand,
        forecasted_demand: forecast.forecasted_demand,
        quantity: desiredQty,
        unit_cost: inventoryItem.unit_cost,
        total_cost: itemCost
      })
      totalCost += itemCost
    } else {
      const remainingBudget = budget - totalCost
      const partialQty = Math.floor(remainingBudget / inventoryItem.unit_cost)

      if (partialQty > 0) {
        const partialCost = partialQty * inventoryItem.unit_cost
        result.push({
          sku: forecast.item_sku,
          name: inventoryItem.name,
          current_demand: forecast.current_demand,
          forecasted_demand: forecast.forecasted_demand,
          quantity: partialQty,
          unit_cost: inventoryItem.unit_cost,
          total_cost: partialCost
        })
        totalCost += partialCost
      }
      break
    }
  }

  recommendations.value = result
}

const totalItems = computed(() => recommendations.value.length)

const totalCost = computed(() =>
  recommendations.value.reduce((sum, item) => sum + item.total_cost, 0)
)

const budgetRemaining = computed(() => budgetAmount.value - totalCost.value)

const expectedDeliveryDate = computed(() => {
  const date = new Date()
  date.setDate(date.getDate() + leadTimeDays.value)
  return date
})

const formatDate = (date) => {
  if (isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric'
  })
}

const confirmMessage = computed(() => {
  const cost = `${currencySymbol.value}${totalCost.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
  return t('restocking.confirmMessage', { count: totalItems.value, cost })
})

const confirmSubMessage = computed(() => {
  return t('restocking.confirmSubMessage', { date: formatDate(expectedDeliveryDate.value) })
})

const loadData = async () => {
  try {
    loading.value = true
    error.value = null

    const [forecastsData, inventoryData] = await Promise.all([
      api.getDemandForecasts(),
      api.getInventory()
    ])

    demandForecasts.value = forecastsData
    inventoryItems.value = inventoryData
    calculateRecommendations()
  } catch (err) {
    error.value = 'Failed to load restocking data: ' + err.message
  } finally {
    loading.value = false
  }
}

watch([budgetAmount, leadTimeDays], () => {
  calculateRecommendations()
})

const submitOrder = async () => {
  try {
    placingOrder.value = true
    orderError.value = null

    const payload = {
      items: recommendations.value.map(item => ({
        sku: item.sku,
        name: item.name,
        quantity: item.quantity,
        unit_price: item.unit_cost
      })),
      budget: budgetAmount.value,
      lead_time_days: leadTimeDays.value
    }

    await api.createRestockingOrder(payload)
    showConfirmDialog.value = false
    router.push('/orders')
  } catch (err) {
    orderError.value = t('restocking.orderFailed') + ': ' + err.message
    showConfirmDialog.value = false
  } finally {
    placingOrder.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.controls-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 2rem;
}

.control-group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.control-label-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}

.control-label-row label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #475569;
}

.control-value {
  font-size: 1.125rem;
  font-weight: 700;
  color: #0f172a;
}

.slider {
  width: 100%;
  height: 6px;
  border-radius: 999px;
  background: #e2e8f0;
  appearance: none;
  outline: none;
  cursor: pointer;
}

.slider::-webkit-slider-thumb {
  appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #2563eb;
  cursor: pointer;
  border: 3px solid white;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
}

.slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #2563eb;
  cursor: pointer;
  border: 3px solid white;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
}

.slider-range {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #94a3b8;
}

.empty-state {
  text-align: center;
  padding: 2.5rem;
  color: #64748b;
  font-size: 0.938rem;
}

.place-order-row {
  display: flex;
  justify-content: flex-end;
  margin-top: 1rem;
}

.btn-primary.place-order-btn {
  padding: 0.75rem 2rem;
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 8px;
  font-weight: 600;
  font-size: 0.938rem;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-primary.place-order-btn:hover:not(:disabled) {
  background: #1d4ed8;
}

.btn-primary.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}
</style>
