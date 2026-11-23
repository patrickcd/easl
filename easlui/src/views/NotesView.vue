<template>
  <div class="page">
    <van-pull-refresh v-model="refreshing" @refresh="onRefresh">
      <van-list v-model:loading="noteStore.loading" :finished="true" finished-text="">
        <van-cell-group inset>
          <van-cell
            v-for="note in noteStore.allItems"
            :key="String(note.id)"
            :title="categoryLabel(String(note.category))"
            :label="formatDate(String(note.timestamp)) + ' · ' + String(note.content).slice(0, 60)"
            clickable
            @click="openDetail(note)"
          >
            <template #right-icon>
              <div class="tag-wrap">
                <van-tag v-if="note.isDraft" type="warning">Draft</van-tag>
                <van-tag v-else-if="note.risk_level === 'CRITICAL'" type="danger">{{ note.risk_level }}</van-tag>
                <van-tag v-else-if="note.risk_level === 'HIGH'" type="warning">{{ note.risk_level }}</van-tag>
                <van-tag v-else type="primary">{{ note.risk_level }}</van-tag>
              </div>
            </template>
          </van-cell>
        </van-cell-group>

        <van-empty v-if="!noteStore.loading && noteStore.allItems.length === 0" description="No notes yet" />
      </van-list>
    </van-pull-refresh>

    <van-notice-bar
      v-if="hasDrafts"
      color="#1989fa"
      background="#ecf9ff"
      left-icon="info-o"
    >
      {{ noteStore.drafts.filter((d) => !d.synced).length }} draft(s) pending sync
    </van-notice-bar>

    <van-floating-bubble
      v-model:offset="fabOffset"
      axis="xy"
      icon="plus"
      @click="router.push({ name: 'note-new' })"
    />

    <!-- CTA for laptop power users -->
    <van-cell-group inset class="laptop-cta">
      <van-cell center>
        <template #title>
          <div class="cta-title">Longer notes &amp; files</div>
          <div class="cta-desc">Use the web app on your laptop</div>
        </template>
        <template #right-icon>
          <van-icon name="desktop-o" size="24" />
        </template>
      </van-cell>
    </van-cell-group>
  </div>

  <!-- Note detail dialog -->
  <van-dialog
    v-model:show="showDetail"
    :title="detailTitle"
    :show-confirm-button="false"
    close-on-click-overlay
  >
    <div class="detail-body">
      <div class="detail-meta">
        <van-tag :type="riskTagType(detailNote?.risk_level)">{{ detailNote?.risk_level }}</van-tag>
        <span class="detail-cat">{{ categoryLabel(String(detailNote?.category)) }}</span>
        <span v-if="detailNote?.project?.name" class="detail-cat">· {{ detailNote.project.name }}</span>
      </div>
      <p class="detail-content">{{ detailNote?.content }}</p>
      <p v-if="detailNote?.clients?.length" class="detail-footer">
        {{ detailNote.clients.map((c: any) => c.display_name).join(', ') }} · {{ formatDate(String(detailNote.timestamp)) }}
      </p>
    </div>
  </van-dialog>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue';
import { useRouter } from 'vue-router';
import { useNoteStore } from '@/stores/notes';

const router = useRouter();
const noteStore = useNoteStore();
const refreshing = ref(false);
const fabOffset = ref({ x: window.innerWidth - 64, y: window.innerHeight - 120 });

const showDetail = ref(false);
const detailNote = ref<Record<string, any> | null>(null);

const detailTitle = computed(() => {
  if (detailNote.value?.clients?.length) {
    return detailNote.value.clients.map((c: any) => c.display_name).join(', ');
  }
  return detailNote.value?.project?.name || 'Note';
});

const hasDrafts = computed(() => noteStore.drafts.some((d) => !d.synced));

function onRefresh() {
  noteStore.fetchNotes().finally(() => {
    refreshing.value = false;
  });
}

function openDetail(note: Record<string, any>) {
  detailNote.value = note;
  showDetail.value = true;
}

function riskTagType(level?: string) {
  if (level === 'CRITICAL') return 'danger';
  if (level === 'HIGH') return 'warning';
  return 'primary';
}

function formatDate(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

function categoryLabel(cat: string) {
  const map: Record<string, string> = {
    CLINICAL: 'Clinical',
    HOUSING: 'Housing',
    GENERAL: 'General',
  };
  return map[cat] || cat;
}

onMounted(() => {
  noteStore.fetchNotes();
  noteStore.retryDrafts().catch(() => {});
});
</script>

<style scoped>
.page {
  padding-bottom: 1rem;
}
.tag-wrap {
  margin-left: 0.5rem;
  flex-shrink: 0;
  display: flex;
  align-items: center;
}
.laptop-cta {
  margin-top: 1rem;
}
.cta-title {
  font-weight: 600;
  font-size: 0.875rem;
}
.cta-desc {
  font-size: 0.75rem;
  color: #969799;
  margin-top: 0.125rem;
}
.detail-body {
  padding: 1rem 1.25rem 1.25rem;
  max-height: 60vh;
  overflow-y: auto;
}
.detail-meta {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.75rem;
}
.detail-cat {
  font-size: 0.8rem;
  color: #969799;
}
.detail-content {
  white-space: pre-wrap;
  line-height: 1.5;
  margin: 0;
}
.detail-footer {
  margin-top: 1rem;
  font-size: 0.75rem;
  color: #969799;
}
</style>
