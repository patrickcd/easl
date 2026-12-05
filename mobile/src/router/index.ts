import { createRouter, createWebHistory } from 'vue-router';
import HomeView from '@/views/HomeView.vue';
import TasksView from '@/views/TasksView.vue';
import TaskFormView from '@/views/TaskFormView.vue';

const router = createRouter({
  history: createWebHistory('/field/'),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/tasks',
      name: 'tasks',
      component: TasksView,
    },
    {
      path: '/tasks/new',
      name: 'task-new',
      component: TaskFormView,
    },
    {
      path: '/tasks/:id',
      name: 'task-edit',
      component: TaskFormView,
    },
    {
      path: '/notes',
      name: 'notes',
      component: () => import('@/views/NotesView.vue'),
    },
    {
      path: '/notes/new',
      name: 'note-new',
      component: () => import('@/views/NoteFormView.vue'),
    },
  ],
});

export default router;
