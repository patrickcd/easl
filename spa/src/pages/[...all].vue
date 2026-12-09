<script setup lang="ts">
import { useRouter } from 'vue-router'

// Django owns these prefixes (see ../website urls.py) but only their
// trailing-slash forms: the site's root catch-all serves the SPA shell for
// every unmatched URL, so Django's APPEND_SLASH never fires and a slash-less
// Django URL (typed, stale bookmark, hand-built link) lands here. Bounce it
// to the slashed form; Django then serves the real page. A path that already
// ends in "/" reached the catch-all because Django doesn't claim it — that
// (and anything not matching a prefix) is a genuine 404.
const DJANGO_PREFIXES = ['/api', '/attachments', '/easldb', '/login', '/logout']

const path = window.location.pathname
if (!path.endsWith('/') && DJANGO_PREFIXES.some(p => path === p || path.startsWith(`${p}/`)))
  window.location.assign(`${path}/${window.location.search}`)

const router = useRouter()
</script>

<template>
  <el-result
    icon="warning"
    title="Page not found"
    sub-title="The page you were looking for doesn't exist or has moved."
  >
    <template #extra>
      <el-button @click="router.back()">
        Go back
      </el-button>
      <el-button type="primary" @click="router.push('/')">
        Home
      </el-button>
    </template>
  </el-result>
</template>
