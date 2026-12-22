<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '~/stores/user'
import { appOutdated, startVersionPolling } from '~/version'

const route = useRoute()
const router = useRouter()

// SPA upgrade trigger (issue #15): poll for a newer deployed build and, once
// detected, hard-load the target route on the next in-app navigation so the
// new build takes over (losing nothing — the user was leaving anyway).
startVersionPolling()
router.beforeEach((to) => {
  if (appOutdated.value) {
    window.location.assign(to.fullPath)
    return false
  }
})

// Cached profile of the signed-in user; pages can reuse the same fetch for
// author-only actions (see stores/user.ts).
const userStore = useUserStore()
const { user } = storeToRefs(userStore)
void userStore.fetchUser()

/** Routes handled inside this SPA — everything else is Django-served. */
const internalRoutes = new Set(['/', '/timeline', '/contracts', '/dashboard'])

function onSelect(index: string) {
  if (index === '/logout/') {
    void logout()
    return
  }
  if (internalRoutes.has(index)) {
    router.push(index)
    return
  }
  // External (Django-served) item: hard-navigate so the whole menu item is
  // clickable, not just its inner <a> link. Clicking the <a> itself navigates
  // via the default action; assigning the same URL here is a no-op.
  if (index.startsWith('/'))
    window.location.assign(index)
}

async function logout() {
  await fetch('/logout/', {
    method: 'POST',
    headers: { 'X-CSRFToken': getCsrfToken() },
  })
  window.location.href = '/'
}

function getCsrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}
</script>

<template>
  <el-config-provider namespace="ep">
    <header class="app-header">
      <el-menu
        mode="horizontal"
        :ellipsis="false"
        :default-active="route.path"
        class="app-menu"
        @select="onSelect"
      >
        <el-menu-item index="/" class="logo">
          EASL
        </el-menu-item>
        <div class="flex-grow" />
        <template v-if="user">
          <el-menu-item index="/">
            Home
          </el-menu-item>
          <el-menu-item index="/timeline">
            Timeline
          </el-menu-item>
          <el-menu-item index="/contracts">
            Contracts
          </el-menu-item>
          <!-- Management-only views: the monitoring dashboard and the
               Django admin. The API enforces this server-side too. -->
          <template v-if="user.user_type === 'MANAGEMENT'">
            <el-menu-item index="/dashboard">
              Dashboard
            </el-menu-item>
            <el-menu-item index="/easldb/">
              <a href="/easldb/">Admin</a>
            </el-menu-item>
          </template>
          <el-menu-item index="/logout/">
            Log out
          </el-menu-item>
        </template>
        <el-menu-item v-else index="/login/">
          <a href="/login/">Log in</a>
        </el-menu-item>
      </el-menu>
    </header>

    <AppUpdateBanner />

    <main class="app-main" :class="{ 'app-main--full': route.path === '/dashboard' }">
      <RouterView />
    </main>

    <footer class="app-footer">
      <p>EASL Case Management Portal</p>
    </footer>
  </el-config-provider>
</template>

<style scoped>
.app-menu {
  width: 100%;
  max-width: 75rem;
  margin: 0 auto;
}

.logo {
  font-size: 1.25rem;
  font-weight: 600;
}

/* The logo duplicates the Home item — never highlight it. */
.app-menu .logo.is-active {
  color: var(--ep-text-color-primary);
  border-bottom: none;
}

.flex-grow {
  flex-grow: 1;
}

/* Make external links fill the menu item, with inherited colours. */
.app-menu a {
  display: inline-block;
  color: inherit;
  text-decoration: none;
}

.app-main {
  max-width: 60rem;
  margin: 0 auto;
  padding: 1.5rem 1rem 2rem;
}

/* Small screens: reclaim horizontal space for the field forms. */
@media (max-width: 767px) {
  .app-main {
    padding-left: 0.5rem;
    padding-right: 0.5rem;
  }
}

/* The monitoring dashboard uses the full viewport width. */
.app-main--full {
  max-width: none;
}

.app-footer {
  padding: 1rem;
  text-align: center;
  font-size: 0.85rem;
  color: var(--ep-text-color-secondary);
}
</style>
