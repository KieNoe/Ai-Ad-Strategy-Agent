import axios, { AxiosError, type AxiosRequestConfig } from 'axios'
import type { ApiResponse } from './types'

const rawClient = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

// 请求拦截：从 localStorage 附加 JWT
rawClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

/** 按统一响应格式解包 data；code 非 0 时抛出业务错误 */
function unwrap<T>(body: ApiResponse<T>): T {
  if (body.code === 0) {
    return body.data
  }
  throw new Error(body.msg || '请求失败')
}

/** 按 HTTP 错误提取后端 msg；401 时清除本地登录态（交给 RequireAuth 重定向） */
function toError(error: AxiosError<ApiResponse<unknown>>): Error {
  if (error.response?.status === 401) {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
  }
  return new Error(error.response?.data?.msg ?? error.message)
}

/**
 * axios 门面：统一 baseURL、JWT 头与 { code, data, msg } 解包。
 * 泛型 T 为接口实际返回的数据类型（见开发指南 5.1）。
 */
const client = {
  get: <T>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    rawClient
      .get<ApiResponse<T>>(url, config)
      .then((res) => unwrap(res.data))
      .catch((error: AxiosError<ApiResponse<unknown>>) => Promise.reject(toError(error))),

  post: <T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    rawClient
      .post<ApiResponse<T>>(url, data, config)
      .then((res) => unwrap(res.data))
      .catch((error: AxiosError<ApiResponse<unknown>>) => Promise.reject(toError(error))),
}

export default client
