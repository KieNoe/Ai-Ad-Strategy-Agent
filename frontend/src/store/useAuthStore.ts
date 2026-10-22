import { create } from 'zustand'
import type { UserRead } from '../api/types'

/** localStorage 键名（client.ts 拦截器读取同一 key） */
const TOKEN_KEY = 'token'
const USER_KEY = 'user'

/** 认证状态（见开发指南 5.1：JWT 存 Zustand + localStorage） */
export interface AuthState {
  token: string | null
  user: UserRead | null
  setAuth: (token: string, user: UserRead) => void
  logout: () => void
}

/** 从 localStorage 恢复登录态（刷新页面不丢失） */
function loadUser(): UserRead | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as UserRead) : null
  } catch {
    return null
  }
}

/** Zustand store：token / user + 登录登出 */
export const useAuthStore = create<AuthState>((set) => ({
  token: localStorage.getItem(TOKEN_KEY),
  user: loadUser(),
  setAuth: (token, user) => {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, JSON.stringify(user))
    set({ token, user })
  },
  logout: () => {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    set({ token: null, user: null })
  },
}))
